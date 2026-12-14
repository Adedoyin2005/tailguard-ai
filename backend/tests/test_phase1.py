"""Unit & route tests for Phase 1 backend (runs offline with mocked CoinGecko)."""

from __future__ import annotations

import httpx
import pytest
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app

VALID_POOL = "7qbRF6YsyGuLUVs6Y1q64bdVrfe4ZcUUz1JRdoVNUJnm"
VALID_TOKEN = "So11111111111111111111111111111111111111112"
VALID_WALLET = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"


@pytest.mark.asyncio
async def test_health_never_exposes_secrets() -> None:
    settings = Settings(
        coingecko_api_key=SecretStr("super-secret-cg-key"),
        gemini_api_key=SecretStr("your_gemini_api_key_here"),
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["coingecko_key_configured"] is True
    assert body["gemini_key_configured"] is False
    assert "super-secret-cg-key" not in resp.text


@pytest.mark.asyncio
async def test_dossier_rejects_invalid_solana_address() -> None:
    settings = Settings(coingecko_api_key=SecretStr("test-key-123"))
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/dossier/not-a-valid-address!")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_radar_filters_solana_and_dossier_gracefully_degrades() -> None:
    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-cg-pro-api-key") == "test-key-123"
        path = request.url.path
        assert path.startswith("/api/v3/onchain/"), f"Unexpected path: {path}"

        if path.endswith("/onchain/networks/new_pools"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": f"solana_{VALID_POOL}",
                            "type": "pool",
                            "attributes": {
                                "address": VALID_POOL,
                                "name": "TAIL / SOL",
                                "reserve_in_usd": "42000.5",
                                "base_token_price_usd": "0.0012",
                                "volume_usd": {"m5": "1500", "h1": "12000", "h24": "50000"},
                                "transactions": {"m5": {"buys": 12, "sells": 3}},
                            },
                            "relationships": {
                                "network": {"data": {"id": "solana", "type": "network"}},
                                "dex": {"data": {"id": "pumpswap", "type": "dex"}},
                                "base_token": {"data": {"id": f"solana_{VALID_TOKEN}", "type": "token"}},
                                "quote_token": {"data": {"id": "solana_SOL", "type": "token"}},
                            },
                        },
                        {
                            "id": "eth_0x1234",
                            "type": "pool",
                            "attributes": {"address": "0x1234", "name": "ETH / USDC"},
                            "relationships": {
                                "network": {"data": {"id": "eth", "type": "network"}},
                            },
                        },
                    ],
                    "included": [
                        {"id": "pumpswap", "type": "dex", "attributes": {"name": "PumpSwap"}},
                        {
                            "id": f"solana_{VALID_TOKEN}",
                            "type": "token",
                            "attributes": {
                                "address": VALID_TOKEN,
                                "symbol": "TAIL",
                                "name": "TailGuard Test",
                            },
                        },
                    ],
                },
            )

        if path.endswith(f"/tokens/{VALID_TOKEN}/info"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "id": f"solana_{VALID_TOKEN}",
                        "attributes": {
                            "address": VALID_TOKEN,
                            "name": "TailGuard Test",
                            "symbol": "TAIL",
                            "gt_score": 68.5,
                            "twitter_handle": "tailguard_test",
                        },
                    }
                },
            )

        if path.endswith(f"/pools/{VALID_POOL}/liquidity_events"):
            # Simulate unsupported DEX HTTP 400 to verify graceful degradation.
            return httpx.Response(400, json={"error": "Unsupported DEX"})

        if path.endswith(f"/tokens/{VALID_TOKEN}/top_traders"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "attributes": {
                            "traders": [
                                {
                                    "address": VALID_WALLET,
                                    "realized_pnl_usd": 1250.5,
                                    "total_buy_usd": 5000.0,
                                    "total_sell_usd": 6250.5,
                                }
                            ]
                        }
                    }
                },
            )

        if path.endswith(f"/wallets/{VALID_WALLET}/pnl"):
            return httpx.Response(
                200,
                json={
                    "data": {
                        "attributes": {
                            "summary": {
                                "realized_pnl_usd": 8400.0,
                                "unrealized_pnl_usd": 1200.0,
                                "win_rate": 64.2,
                                "total_trades": 42,
                            }
                        }
                    }
                },
            )

        return httpx.Response(404, json={"error": "Not found"})

    settings = Settings(coingecko_api_key=SecretStr("test-key-123"))
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        # Swap internal httpx client transport with MockTransport
        await app.state.coingecko_client._client.aclose()
        app.state.coingecko_client._client = httpx.AsyncClient(
            base_url=settings.coingecko_rest_base_url.rstrip("/") + "/",
            headers={"x-cg-pro-api-key": "test-key-123"},
            transport=httpx.MockTransport(mock_handler),
        )

        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            radar_resp = await client.get("/api/radar/new-pools?pages=1")
            assert radar_resp.status_code == 200
            radar_body = radar_resp.json()
            assert radar_body["count"] == 1
            assert radar_body["pools"][0]["pool_address"] == VALID_POOL
            assert radar_body["pools"][0]["base_token_symbol"] == "TAIL"

            dossier_resp = await client.get(f"/api/dossier/{VALID_POOL}")
            assert dossier_resp.status_code == 200
            dossier = dossier_resp.json()
            assert dossier["resolved_as"] == "pool"
            assert dossier["token_address"] == VALID_TOKEN
            assert dossier["token_info"]["symbol"] == "TAIL"
            assert dossier["liquidity_events"]["available"] is False
            assert len(dossier["top_traders"]) == 1
            assert len(dossier["wallet_reputations"]) == 1
            assert dossier["wallet_reputations"][0]["realized_pnl_usd"] == 8400.0
