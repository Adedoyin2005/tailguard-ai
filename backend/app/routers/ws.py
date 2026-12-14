"""WebSocket router proxying live CoinGecko G2/G5 pool feeds to the frontend."""

from __future__ import annotations

from fastapi import APIRouter, WebSocket

from app.config import Settings
from app.schemas.coingecko import is_valid_solana_address
from app.services.ws_proxy import stream_pool_to_client

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/pool/{pool_address}")
async def pool_live_stream(websocket: WebSocket, pool_address: str) -> None:
    """Stream normalized live trades (G2) and 5m/15m/1h pool stats (G5) for a Solana pool."""
    cleaned = pool_address.strip()
    if not is_valid_solana_address(cleaned):
        await websocket.accept()
        await websocket.send_json(
            {"type": "error", "detail": "Invalid Solana pool address format."}
        )
        await websocket.close(code=1008)
        return

    await websocket.accept()
    settings: Settings = websocket.app.state.settings
    await stream_pool_to_client(websocket, cleaned, settings)
