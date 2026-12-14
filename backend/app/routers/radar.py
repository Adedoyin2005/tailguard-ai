"""Phase 1 REST routes for Live Launch Radar and On-Chain Dossier aggregation."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.schemas.coingecko import (
    RadarResponse,
    TokenDossier,
    is_valid_solana_address,
)
from app.services.coingecko_client import CoinGeckoAPIError, CoinGeckoClient

router = APIRouter(prefix="/api", tags=["onchain"])


def _get_client(request: Request) -> CoinGeckoClient:
    return request.app.state.coingecko_client


@router.get("/radar/new-pools", response_model=RadarResponse)
async def get_new_solana_pools(
    request: Request,
    limit: int = Query(default=20, ge=1, le=50),
    pages: int = Query(default=2, ge=1, le=3),
    refresh: bool = Query(default=False, description="Bypass short-TTL cache"),
) -> RadarResponse:
    """Return newly launched Solana pools filtered from CoinGecko /new_pools."""
    client = _get_client(request)
    try:
        return await client.get_new_solana_pools(
            limit=limit,
            pages=pages,
            force_refresh=refresh,
        )
    except CoinGeckoAPIError as exc:
        status = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
        raise HTTPException(status_code=status, detail=exc.message) from None


@router.get("/dossier/{address}", response_model=TokenDossier)
async def get_token_dossier(
    request: Request,
    address: str,
    pool_address: str | None = Query(
        default=None,
        description="Optional explicit Solana pool address to avoid extra lookup",
    ),
    token_address: str | None = Query(
        default=None,
        description="Optional explicit Solana token mint address to avoid extra lookup",
    ),
    max_wallet_pnl: int = Query(
        default=3,
        ge=0,
        le=10,
        description="Number of top trader wallets to enrich with PnL reputation",
    ),
    refresh: bool = Query(default=False, description="Bypass short-TTL cache"),
) -> TokenDossier:
    """Aggregate all CoinGecko on-chain risk signals for a Solana pool or token."""
    cleaned_address = address.strip()
    if not is_valid_solana_address(cleaned_address):
        raise HTTPException(
            status_code=422,
            detail="Invalid Solana Base58 address format.",
        )

    cleaned_pool = pool_address.strip() if pool_address else None
    cleaned_token = token_address.strip() if token_address else None

    if cleaned_pool and not is_valid_solana_address(cleaned_pool):
        raise HTTPException(
            status_code=422,
            detail="Invalid pool_address Solana Base58 format.",
        )
    if cleaned_token and not is_valid_solana_address(cleaned_token):
        raise HTTPException(
            status_code=422,
            detail="Invalid token_address Solana Base58 format.",
        )

    client = _get_client(request)
    try:
        return await client.collect_token_dossier(
            cleaned_address,
            pool_address=cleaned_pool,
            token_address=cleaned_token,
            max_wallet_pnl=max_wallet_pnl,
            force_refresh=refresh,
        )
    except CoinGeckoAPIError as exc:
        status = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
        raise HTTPException(status_code=status, detail=exc.message) from None
