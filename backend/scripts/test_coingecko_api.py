"""Live verification script for CoinGecko Analyst REST + WebSocket APIs.

Usage:
    cd backend
    ./venv/bin/python scripts/test_coingecko_api.py

Reads COINGECKO_API_KEY strictly from backend/.env and NEVER prints secrets.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

# Allow running directly as `python scripts/test_coingecko_api.py`
BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import websockets  # noqa: E402

from app.config import Settings  # noqa: E402
from app.schemas.coingecko import RadarPool  # noqa: E402
from app.services.coingecko_client import CoinGeckoAPIError, CoinGeckoClient  # noqa: E402


def _pick_best_pool(pools: list[RadarPool]) -> RadarPool:
    """Prefer a PumpSwap or Meteora DAMM v2 pool so liquidity_events is supported."""
    preferred_dexes = ("pumpswap", "pump-swap", "meteora-damm-v2", "meteora_damm_v2")
    for pool in pools:
        dex = (pool.dex_id or "").lower()
        if any(tag in dex for tag in preferred_dexes) and pool.base_token_address:
            return pool
    for pool in pools:
        if pool.base_token_address:
            return pool
    return pools[0]


async def _test_websocket_smoke(settings: Settings, pool_address: str) -> tuple[bool, str]:
    """Verify wss://stream.coingecko.com/v1 handshake + G2/G5 channel subscriptions."""
    assert settings.coingecko_api_key is not None
    api_key = settings.coingecko_api_key.get_secret_value().strip()
    ws_url = settings.coingecko_ws_url

    started = time.perf_counter()
    confirmed: list[str] = []
    sample_events: list[str] = []

    try:
        async with websockets.connect(
            ws_url,
            additional_headers={"x-cg-pro-api-key": api_key},
            open_timeout=10,
            close_timeout=5,
        ) as ws:
            # Subscribe to OnchainTrade (G2) and OnchainPoolStats (G5)
            for channel in ("OnchainTrade", "OnchainPoolStats"):
                await ws.send(
                    json.dumps(
                        {
                            "command": "subscribe",
                            "identifier": json.dumps({"channel": channel}),
                        }
                    )
                )

            deadline = time.monotonic() + 8.0
            pools_bound: set[str] = set()

            while time.monotonic() < deadline:
                remaining = max(0.5, deadline - time.monotonic())
                try:
                    raw_msg = await asyncio.wait_for(ws.recv(), timeout=min(remaining, 3.0))
                except asyncio.TimeoutError:
                    break

                try:
                    msg = json.loads(raw_msg)
                except json.JSONDecodeError:
                    continue

                msg_type = msg.get("type")
                if msg_type == "confirm_subscription":
                    identifier = msg.get("identifier", "")
                    confirmed.append(identifier)
                    if identifier not in pools_bound:
                        pools_bound.add(identifier)
                        await ws.send(
                            json.dumps(
                                {
                                    "command": "message",
                                    "identifier": identifier,
                                    "data": json.dumps(
                                        {
                                            "action": "set_pools",
                                            "network_id:pool_addresses": [
                                                f"solana:{pool_address}"
                                            ],
                                        }
                                    ),
                                }
                            )
                        )
                elif msg_type not in ("ping", "welcome") and msg.get("code") != 3000:
                    keys = sorted(msg.keys())
                    sample_events.append(f"keys={keys}")
                    if len(sample_events) >= 2 and len(confirmed) >= 2:
                        break

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 1)
        if confirmed:
            return (
                True,
                f"Confirmed {len(confirmed)} channel(s) in {elapsed_ms}ms "
                f"(live messages seen: {len(sample_events)})",
            )
        return False, f"Connected in {elapsed_ms}ms but received no confirm_subscription messages"
    except Exception as exc:
        # Sanitize exception string in case anything echoed headers/urls.
        safe_msg = str(exc).replace(api_key, "[REDACTED]")
        return False, f"WebSocket error: {safe_msg}"


async def main() -> int:
    settings = Settings()
    if not settings.has_coingecko_key:
        print(
            "ERROR: COINGECKO_API_KEY is missing or still a placeholder in backend/.env.\n"
            "Copy backend/.env.example to backend/.env and add your CoinGecko Pro API key.",
            file=sys.stderr,
        )
        return 1

    print("=" * 72)
    print("TailGuard AI — Phase 1 Live CoinGecko Analyst API Verification")
    print("=" * 72)

    client = CoinGeckoClient(settings)
    summary: list[tuple[str, str, str]] = []

    try:
        # 0. Connectivity check — GET /ping
        ping_payload, _, ping_ms = await client._request_json("/ping")
        summary.append(
            (
                "0. GET /ping",
                "PASS",
                f"{ping_payload.get('gecko_says', 'ok')} ({ping_ms}ms)",
            )
        )

        # 1. Live Launch Radar
        t0 = time.perf_counter()
        radar = await client.get_new_solana_pools(limit=15, pages=2, force_refresh=True)
        radar_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        if not radar.pools:
            summary.append(("1. GET /onchain/networks/new_pools (Solana)", "FAIL", "0 Solana pools returned"))
            print("No Solana pools returned; cannot proceed with token-level checks.")
            return 1

        summary.append(
            (
                "1. GET /onchain/networks/new_pools (Solana)",
                "PASS",
                f"{radar.count} Solana pools in {radar_ms}ms",
            )
        )

        target_pool = _pick_best_pool(radar.pools)
        print(
            f"\nSelected live Solana pool:\n"
            f"  Name:       {target_pool.name}\n"
            f"  DEX:        {target_pool.dex_id} ({target_pool.dex_name})\n"
            f"  Pool Addr:  {target_pool.pool_address}\n"
            f"  Token Addr: {target_pool.base_token_address}\n"
            f"  Reserve:    ${target_pool.reserve_in_usd or 0:,.2f}\n"
        )

        # 2-5. Run full parallel dossier aggregation
        t1 = time.perf_counter()
        dossier = await client.collect_token_dossier(
            target_pool.pool_address,
            pool_address=target_pool.pool_address,
            token_address=target_pool.base_token_address,
            max_wallet_pnl=3,
            force_refresh=True,
        )
        dossier_ms = round((time.perf_counter() - t1) * 1000.0, 1)

        ti_status = dossier.signal_statuses.get("token_info")
        if ti_status and ti_status.ok and dossier.token_info:
            summary.append(
                (
                    "2. GET .../solana/tokens/{addr}/info",
                    "PASS",
                    f"symbol={dossier.token_info.symbol} gt_score={dossier.token_info.gt_score} ({ti_status.latency_ms}ms)",
                )
            )
        else:
            summary.append(
                (
                    "2. GET .../solana/tokens/{addr}/info",
                    "WARN",
                    ti_status.note if ti_status else "Missing",
                )
            )

        le_status = dossier.signal_statuses.get("liquidity_events")
        if le_status and le_status.ok:
            summary.append(
                (
                    "3. GET .../pools/{pool}/liquidity_events",
                    "PASS",
                    f"events={dossier.liquidity_events.total_events} "
                    f"(add={dossier.liquidity_events.add_count}, remove={dossier.liquidity_events.remove_count}) "
                    f"({le_status.latency_ms}ms)",
                )
            )
        else:
            summary.append(
                (
                    "3. GET .../pools/{pool}/liquidity_events",
                    "WARN",
                    le_status.note if le_status else "Unavailable",
                )
            )

        tt_status = dossier.signal_statuses.get("top_traders")
        if tt_status and tt_status.ok:
            summary.append(
                (
                    "4. GET .../tokens/{token}/top_traders",
                    "PASS",
                    f"traders={len(dossier.top_traders)} ({tt_status.latency_ms}ms)",
                )
            )
        else:
            summary.append(
                (
                    "4. GET .../tokens/{token}/top_traders",
                    "WARN",
                    tt_status.note if tt_status else "Unavailable",
                )
            )

        wp_status = dossier.signal_statuses.get("wallet_pnl")
        if wp_status and wp_status.ok:
            summary.append(
                (
                    "5. GET /onchain/wallets/{wallet}/pnl",
                    "PASS",
                    f"{wp_status.note} ({wp_status.latency_ms}ms)",
                )
            )
        else:
            # Brand-new pools often have 0 top traders yet; verify endpoint #5 using an active Solana token.
            fallback_token = "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm"
            fb_traders, _ = await client.get_token_top_traders(fallback_token)
            if fb_traders:
                rep, rep_status = await client.get_wallet_pnl(fb_traders[0].wallet_address)
                summary.append(
                    (
                        "5. GET /onchain/wallets/{wallet}/pnl",
                        "PASS",
                        f"verified via fallback wallet (tokens={rep.total_tokens}, "
                        f"win_rate={rep.win_rate}%) ({rep_status.latency_ms}ms)",
                    )
                )
            else:
                summary.append(
                    (
                        "5. GET /onchain/wallets/{wallet}/pnl",
                        "WARN",
                        wp_status.note if wp_status else "Skipped",
                    )
                )

        print(f"Parallel dossier completed in {dossier_ms}ms (warnings: {len(dossier.warnings)})")
        if dossier.warnings:
            for warning in dossier.warnings:
                print(f"  [warning] {warning}")

        # 6. WebSocket smoke test (G2 & G5)
        ws_ok, ws_detail = await _test_websocket_smoke(settings, target_pool.pool_address)
        summary.append(
            (
                "6. WS wss://stream.coingecko.com/v1 (G2/G5)",
                "PASS" if ws_ok else "WARN",
                ws_detail,
            )
        )

    except CoinGeckoAPIError as exc:
        print(f"FATAL CoinGeckoAPIError (HTTP {exc.status_code}): {exc.message}", file=sys.stderr)
        return 1
    finally:
        await client.aclose()

    print("\n" + "-" * 72)
    print(f"{'CHECK':<44} | {'STATUS':<6} | DETAILS")
    print("-" * 72)
    for label, status, detail in summary:
        print(f"{label:<44} | {status:<6} | {detail}")
    print("-" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
