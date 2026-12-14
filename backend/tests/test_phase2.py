"""Unit & integration tests for Phase 2 (AI Risk Agent + WebSocket proxy)."""

from __future__ import annotations

from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app
from app.schemas.audit import AIAuditReport
from app.services.ws_proxy import normalize_coingecko_ws_message

RUG_POOL = "9Q5ku3nEjjUZoQSapkhyTkBNHG7rJuMDXcvWyfgrQ5Ax"
RUG_TOKEN = "5UMb59Pkh5rDHGZhysHmZeiaUq91tPcKmzNept7Pnkk9"


def _rug_mock_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith(f"/pools/{RUG_POOL}"):
        return httpx.Response(
            200,
            json={
                "data": {
                    "id": f"solana_{RUG_POOL}",
                    "type": "pool",
                    "attributes": {
                        "address": RUG_POOL,
                        "name": "SHEEP / SOL",
                        "reserve_in_usd": "2.24",
                        "fdv_usd": "30000",
                    },
                    "relationships": {
                        "network": {"data": {"id": "solana", "type": "network"}},
                        "dex": {"data": {"id": "meteora-damm-v2", "type": "dex"}},
                        "base_token": {"data": {"id": f"solana_{RUG_TOKEN}", "type": "token"}},
                    },
                }
            },
        )
    if path.endswith(f"/tokens/{RUG_TOKEN}/info"):
        return httpx.Response(
            200,
            json={
                "data": {
                    "attributes": {
                        "address": RUG_TOKEN,
                        "symbol": "SHEEP",
                        "name": "Rug Sheep",
                        "gt_score": 20.8,
                        "websites": [],
                    }
                }
            },
        )
    if path.endswith(f"/pools/{RUG_POOL}/liquidity_events"):
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "attributes": {
                            "tx_hash": "2MuynvsjnEqjctLqv",
                            "kind": "remove",
                            "volume_in_usd": "1953.88",
                            "block_timestamp": "2026-12-01T21:20:18Z",
                        }
                    }
                ]
            },
        )
    if path.endswith(f"/tokens/{RUG_TOKEN}/top_traders"):
        return httpx.Response(200, json={"data": {"attributes": {"traders": []}}})
    return httpx.Response(404, json={"error": "not found"})


@pytest.mark.asyncio
async def test_audit_heuristic_detects_rug_alert() -> None:
    settings = Settings(
        coingecko_api_key=SecretStr("test-cg-key"),
        gemini_api_key=None,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        await app.state.coingecko_client._client.aclose()
        app.state.coingecko_client._client = httpx.AsyncClient(
            base_url=settings.coingecko_rest_base_url.rstrip("/") + "/",
            headers={"x-cg-pro-api-key": "test-cg-key"},
            transport=httpx.MockTransport(_rug_mock_handler),
        )
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(f"/api/audit/{RUG_POOL}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis_source"] == "heuristic_fallback"
    assert body["audit"]["verdict"] == "RUG_ALERT"
    assert body["audit"]["safety_score"] <= 24
    assert body["risk_metrics"]["liquidity_remove_count"] == 1
    assert any("liquidity pull" in flag.lower() for flag in body["audit"]["red_flags"])


@pytest.mark.asyncio
async def test_audit_uses_gemini_when_key_configured() -> None:
    settings = Settings(
        coingecko_api_key=SecretStr("test-cg-key"),
        gemini_api_key=SecretStr("fake-gemini-key-12345"),
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        await app.state.coingecko_client._client.aclose()
        app.state.coingecko_client._client = httpx.AsyncClient(
            base_url=settings.coingecko_rest_base_url.rstrip("/") + "/",
            headers={"x-cg-pro-api-key": "test-cg-key"},
            transport=httpx.MockTransport(_rug_mock_handler),
        )
        mocked_report = AIAuditReport(
            safety_score=8,
            verdict="RUG_ALERT",
            red_flags=["Liquidity pulled ($1,953.88 removed), leaving $2.24 reserve."],
            green_flags=["Telemetry verified via CoinGecko."],
            executive_summary="SHEEP exhibits an active liquidity drain and should be avoided.",
        )
        app.state.risk_agent._call_gemini = AsyncMock(return_value=mocked_report)

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(f"/api/audit/{RUG_POOL}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis_source"] == "gemini"
    assert body["audit"]["safety_score"] == 8
    assert body["audit"]["verdict"] == "RUG_ALERT"
    assert "fake-gemini-key-12345" not in resp.text


def test_normalize_coingecko_g2_and_g5_messages() -> None:
    raw_trade = {
        "bn": 476315813,
        "c": "G2",
        "n": "solana",
        "pa": RUG_POOL,
        "pu": 0.00123,
        "t": 1796160308000,
        "to": 1000.0,
        "toq": 0.5,
        "tx": "65dCXrPq",
        "txf": "5dCnoS4m",
        "ty": "b",
        "vo": 123.45,
    }
    trade = normalize_coingecko_ws_message(raw_trade)
    assert trade is not None
    assert trade["type"] == "trade"
    assert trade["side"] == "buy"
    assert trade["volume_usd"] == 123.45
    assert trade["wallet_address"] == "5dCnoS4m"

    raw_stats = {
        "c": "G5",
        "n": "solana",
        "pa": RUG_POOL,
        "t": 1796160289,
        "m5": {"b": 60, "bvo": 3000.0, "by": 40, "s": 40, "sl": 30, "svo": 1000.0},
        "m15": {"b": 100, "bvo": 5000.0, "by": 60, "s": 100, "sl": 60, "svo": 5000.0},
        "h1": {"b": 200, "bvo": 8000.0, "by": 100, "s": 300, "sl": 150, "svo": 12000.0},
    }
    stats = normalize_coingecko_ws_message(raw_stats)
    assert stats is not None
    assert stats["type"] == "pool_stats"
    assert stats["windows"]["m5"]["buy_pressure_pct"] == 75.0
    assert stats["windows"]["m15"]["buy_pressure_pct"] == 50.0
    assert stats["windows"]["h1"]["buy_pressure_pct"] == 40.0


def test_ws_rejects_invalid_solana_pool_address() -> None:
    settings = Settings(coingecko_api_key=SecretStr("test-cg-key"))
    app = create_app(settings)
    with TestClient(app) as client:
        with client.websocket_connect("/ws/pool/not-valid!") as ws:
            err = ws.receive_json()
            assert err["type"] == "error"
            assert "Invalid Solana pool address" in err["detail"]
