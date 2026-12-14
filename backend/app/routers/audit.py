"""AI Due-Diligence Audit routes for TailGuard AI."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request

from app.schemas.audit import AuditResponse
from app.schemas.coingecko import is_valid_solana_address
from app.services.coingecko_client import CoinGeckoAPIError, CoinGeckoClient
from app.services.risk_agent import RiskAgent

router = APIRouter(prefix="/api", tags=["audit"])


async def _run_audit(
    request: Request,
    address: str,
    pool_address: str | None,
    token_address: str | None,
    max_wallet_pnl: int,
    refresh: bool,
) -> AuditResponse:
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

    cg_client: CoinGeckoClient = request.app.state.coingecko_client
    risk_agent: RiskAgent = request.app.state.risk_agent

    try:
        dossier = await cg_client.collect_token_dossier(
            cleaned_address,
            pool_address=cleaned_pool,
            token_address=cleaned_token,
            max_wallet_pnl=max_wallet_pnl,
            force_refresh=refresh,
        )
    except CoinGeckoAPIError as exc:
        status = exc.status_code if exc.status_code and 400 <= exc.status_code < 600 else 502
        raise HTTPException(status_code=status, detail=exc.message) from None

    return await risk_agent.analyze_dossier(dossier)


@router.post("/audit/{address}", response_model=AuditResponse)
async def post_token_audit(
    request: Request,
    address: str,
    pool_address: str | None = Query(default=None),
    token_address: str | None = Query(default=None),
    max_wallet_pnl: int = Query(default=3, ge=0, le=10),
    refresh: bool = Query(default=False),
) -> AuditResponse:
    """Run an autonomous AI rug-detection & due-diligence audit for a Solana token/pool."""
    return await _run_audit(
        request, address, pool_address, token_address, max_wallet_pnl, refresh
    )


@router.get("/audit/{address}", response_model=AuditResponse)
async def get_token_audit(
    request: Request,
    address: str,
    pool_address: str | None = Query(default=None),
    token_address: str | None = Query(default=None),
    max_wallet_pnl: int = Query(default=3, ge=0, le=10),
    refresh: bool = Query(default=False),
) -> AuditResponse:
    """GET convenience alias for running an autonomous Solana token/pool audit."""
    return await _run_audit(
        request, address, pool_address, token_address, max_wallet_pnl, refresh
    )
