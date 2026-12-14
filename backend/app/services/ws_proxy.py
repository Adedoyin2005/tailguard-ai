"""Server-side WebSocket proxy for CoinGecko OnchainTrade (G2) & OnchainPoolStats (G5)."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

import websockets
from fastapi import WebSocket, WebSocketDisconnect

from app.config import Settings

logger = logging.getLogger(__name__)

UPSTREAM_CHANNELS = ("OnchainTrade", "OnchainPoolStats")


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None


def _normalize_window_stats(raw_window: Any) -> dict[str, Any] | None:
    if not isinstance(raw_window, dict):
        return None
    buys = _to_int(raw_window.get("b")) or 0
    sells = _to_int(raw_window.get("s")) or 0
    buyers = _to_int(raw_window.get("by")) or 0
    sellers = _to_int(raw_window.get("sl")) or 0
    buy_vol = round(_to_float(raw_window.get("bvo")) or 0.0, 2)
    sell_vol = round(_to_float(raw_window.get("svo")) or 0.0, 2)

    total_vol = buy_vol + sell_vol
    total_tx = buys + sells
    if total_vol > 0:
        buy_pressure_pct = round((buy_vol / total_vol) * 100.0, 1)
    elif total_tx > 0:
        buy_pressure_pct = round((buys / total_tx) * 100.0, 1)
    else:
        buy_pressure_pct = 50.0

    return {
        "buys": buys,
        "sells": sells,
        "buyers": buyers,
        "sellers": sellers,
        "buy_volume_usd": buy_vol,
        "sell_volume_usd": sell_vol,
        "net_volume_usd": round(buy_vol - sell_vol, 2),
        "buy_pressure_pct": buy_pressure_pct,
    }


def normalize_coingecko_ws_message(raw_msg: dict[str, Any]) -> dict[str, Any] | None:
    """Transform CoinGecko G2/G5 WebSocket payloads into clean frontend envelopes."""
    channel_code = raw_msg.get("c")

    if channel_code == "G2":
        raw_side = str(raw_msg.get("ty") or "").lower()
        side = "buy" if raw_side in ("b", "buy") else "sell" if raw_side in ("s", "sell") else raw_side
        ts_ms = _to_int(raw_msg.get("t"))
        timestamp_iso = (
            datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).isoformat()
            if ts_ms is not None
            else datetime.now(timezone.utc).isoformat()
        )
        return {
            "type": "trade",
            "channel": "G2",
            "network": raw_msg.get("n", "solana"),
            "pool_address": raw_msg.get("pa"),
            "side": side,
            "price_usd": _to_float(raw_msg.get("pu")),
            "volume_usd": _to_float(raw_msg.get("vo")),
            "base_amount": _to_float(raw_msg.get("to")),
            "quote_amount": _to_float(raw_msg.get("toq")),
            "tx_hash": raw_msg.get("tx"),
            "wallet_address": raw_msg.get("txf"),
            "block_number": _to_int(raw_msg.get("bn")),
            "timestamp_ms": ts_ms,
            "timestamp": timestamp_iso,
        }

    if channel_code == "G5":
        ts_sec = _to_int(raw_msg.get("t"))
        timestamp_iso = (
            datetime.fromtimestamp(ts_sec, tz=timezone.utc).isoformat()
            if ts_sec is not None
            else datetime.now(timezone.utc).isoformat()
        )
        windows: dict[str, Any] = {}
        for key in ("m5", "m15", "m30", "h1", "h6", "h24"):
            normalized = _normalize_window_stats(raw_msg.get(key))
            if normalized is not None:
                windows[key] = normalized
        return {
            "type": "pool_stats",
            "channel": "G5",
            "network": raw_msg.get("n", "solana"),
            "pool_address": raw_msg.get("pa"),
            "timestamp": timestamp_iso,
            "windows": windows,
        }

    if raw_msg.get("code") == 2000 and raw_msg.get("message"):
        return {
            "type": "status",
            "state": "subscribed",
            "detail": str(raw_msg["message"]),
        }

    return None


async def stream_pool_to_client(
    websocket: WebSocket,
    pool_address: str,
    settings: Settings,
) -> None:
    """Proxy live G2 (trades) and G5 (pool stats) from CoinGecko to a browser client."""
    if not settings.has_coingecko_key or settings.coingecko_api_key is None:
        await websocket.send_json(
            {
                "type": "error",
                "detail": "COINGECKO_API_KEY is not configured on the backend.",
            }
        )
        await websocket.close(code=1011)
        return

    api_key = settings.coingecko_api_key.get_secret_value().strip()
    target_pool = f"solana:{pool_address}"

    await websocket.send_json(
        {
            "type": "status",
            "state": "connecting",
            "pool_address": pool_address,
            "channels": list(UPSTREAM_CHANNELS),
        }
    )

    try:
        async with websockets.connect(
            settings.coingecko_ws_url,
            additional_headers={"x-cg-pro-api-key": api_key},
            open_timeout=10,
            ping_interval=None,  # CoinGecko sends server pings; websockets replies with pong automatically
            close_timeout=5,
        ) as upstream_ws:
            for channel in UPSTREAM_CHANNELS:
                await upstream_ws.send(
                    json.dumps(
                        {
                            "command": "subscribe",
                            "identifier": json.dumps({"channel": channel}),
                        }
                    )
                )

            bound_identifiers: set[str] = set()

            async def forward_upstream() -> None:
                async for raw_frame in upstream_ws:
                    if not isinstance(raw_frame, str):
                        continue
                    try:
                        msg = json.loads(raw_frame)
                    except json.JSONDecodeError:
                        continue

                    if not isinstance(msg, dict):
                        continue

                    msg_type = msg.get("type")
                    if msg_type == "confirm_subscription":
                        identifier = str(msg.get("identifier") or "")
                        if identifier and identifier not in bound_identifiers:
                            bound_identifiers.add(identifier)
                            await upstream_ws.send(
                                json.dumps(
                                    {
                                        "command": "message",
                                        "identifier": identifier,
                                        "data": json.dumps(
                                            {
                                                "action": "set_pools",
                                                "network_id:pool_addresses": [target_pool],
                                            }
                                        ),
                                    }
                                )
                            )
                        continue

                    if msg_type in ("ping", "welcome") or msg.get("code") == 3000:
                        continue

                    normalized = normalize_coingecko_ws_message(msg)
                    if normalized is not None:
                        await websocket.send_json(normalized)

            async def watch_client_disconnect() -> None:
                try:
                    while True:
                        # Keep reading client pings / messages so disconnects are detected immediately.
                        client_msg = await websocket.receive_text()
                        if client_msg.strip().lower() == "ping":
                            await websocket.send_json({"type": "pong"})
                except WebSocketDisconnect:
                    return

            upstream_task = asyncio.create_task(forward_upstream())
            client_task = asyncio.create_task(watch_client_disconnect())

            done, pending = await asyncio.wait(
                {upstream_task, client_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            # Re-raise unexpected upstream errors for sanitized reporting below.
            for task in done:
                if task is upstream_task and not task.cancelled():
                    exc = task.exception()
                    if exc is not None:
                        raise exc

    except WebSocketDisconnect:
        return
    except Exception as exc:
        safe_msg = str(exc).replace(api_key, "[REDACTED]")
        logger.warning("Upstream CoinGecko WebSocket ended for %s: %s", pool_address, safe_msg)
        try:
            await websocket.send_json(
                {
                    "type": "error",
                    "detail": f"Live stream disconnected: {safe_msg}",
                }
            )
            await websocket.close(code=1011)
        except Exception:
            pass
