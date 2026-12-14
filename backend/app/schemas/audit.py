"""Pydantic schemas for TailGuard AI due-diligence reports and risk metrics."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.coingecko import TokenDossier

AuditVerdict = Literal["SAFE", "CAUTION", "HIGH_RISK", "RUG_ALERT"]


class AIAuditReport(BaseModel):
    """Structured AI security verdict returned by Gemini (or heuristic fallback)."""

    safety_score: int = Field(
        ...,
        ge=0,
        le=100,
        description="Overall Solana token safety score from 0 (active rug) to 100 (low risk).",
    )
    verdict: AuditVerdict = Field(
        ...,
        description="Categorical risk verdict badge: SAFE, CAUTION, HIGH_RISK, or RUG_ALERT.",
    )
    red_flags: list[str] = Field(
        default_factory=list,
        description="Plain-English concrete risk signals observed in the on-chain data.",
    )
    green_flags: list[str] = Field(
        default_factory=list,
        description="Plain-English positive trust or health signals observed in the data.",
    )
    executive_summary: str = Field(
        ...,
        description="2-4 sentence plain-English executive summary for a Solana trader.",
    )


class RiskMetrics(BaseModel):
    """Deterministic on-chain risk features extracted from the CoinGecko dossier."""

    reserve_usd: float | None = None
    fdv_usd: float | None = None
    liquidity_to_fdv_ratio: float | None = None
    gt_score: float | None = None
    has_website: bool = False
    has_twitter: bool = False
    has_telegram: bool = False
    has_discord: bool = False
    socials_count: int = 0
    mint_authority_enabled: bool | None = None
    freeze_authority_enabled: bool | None = None
    liquidity_events_available: bool = False
    liquidity_add_count: int = 0
    liquidity_remove_count: int = 0
    liquidity_added_usd: float = 0.0
    liquidity_removed_usd: float = 0.0
    net_liquidity_flow_usd: float = 0.0
    top_trader_count: int = 0
    top_trader_realized_pnl_usd: float | None = None
    top_trader_sell_to_buy_ratio: float | None = None
    analyzed_wallets_count: int = 0
    profitable_wallets_count: int = 0
    fresh_burner_wallets_count: int = 0


class AuditResponse(BaseModel):
    """Full response returned by POST /api/audit/{address}."""

    analysis_source: Literal["gemini", "heuristic_fallback"]
    model_name: str
    fallback_reason: str | None = None
    audit: AIAuditReport
    risk_metrics: RiskMetrics
    dossier: TokenDossier
    generated_at: str
