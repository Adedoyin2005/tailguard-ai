"""Pydantic v2 models for CoinGecko Analyst Onchain API data and dossiers."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

SOLANA_BASE58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


def is_valid_solana_address(address: str) -> bool:
    """Validate that an address is a syntactically valid Solana Base58 string."""
    return bool(SOLANA_BASE58_RE.match(address.strip()))


class RadarPool(BaseModel):
    """Normalized representation of a newly launched Solana liquidity pool."""

    pool_address: str
    name: str
    dex_id: str | None = None
    dex_name: str | None = None
    base_token_address: str | None = None
    base_token_symbol: str | None = None
    base_token_name: str | None = None
    quote_token_address: str | None = None
    quote_token_symbol: str | None = None
    price_usd: float | None = None
    reserve_in_usd: float | None = None
    fdv_usd: float | None = None
    market_cap_usd: float | None = None
    volume_m5_usd: float | None = None
    volume_h1_usd: float | None = None
    volume_h24_usd: float | None = None
    price_change_m5: float | None = None
    price_change_h1: float | None = None
    price_change_h24: float | None = None
    buys_m5: int | None = None
    sells_m5: int | None = None
    buys_h1: int | None = None
    sells_h1: int | None = None
    pool_created_at: str | None = None


class RadarResponse(BaseModel):
    """Response for GET /api/radar/new-pools."""

    network: str = "solana"
    count: int
    cached: bool = False
    fetched_at: str
    pools: list[RadarPool] = Field(default_factory=list)


class TokenMetadata(BaseModel):
    """Normalized metadata & socials from /tokens/{address}/info."""

    address: str
    name: str | None = None
    symbol: str | None = None
    image_url: str | None = None
    description: str | None = None
    websites: list[str] = Field(default_factory=list)
    twitter_handle: str | None = None
    telegram_handle: str | None = None
    discord_url: str | None = None
    gt_score: float | None = None
    gt_score_details: dict[str, Any] = Field(default_factory=dict)
    holders: dict[str, Any] = Field(default_factory=dict)
    mint_authority: str | None = None
    freeze_authority: str | None = None
    coingecko_coin_id: str | None = None
    raw_attributes: dict[str, Any] = Field(default_factory=dict)


class LiquidityEventItem(BaseModel):
    """Single add/remove liquidity event on a Solana pool."""

    tx_hash: str | None = None
    kind: str | None = None
    block_timestamp: str | None = None
    volume_in_usd: float | None = None
    tx_from_address: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class LiquidityEventsSummary(BaseModel):
    """Aggregated liquidity add/remove summary for rug-pull detection."""

    available: bool = True
    note: str | None = None
    total_events: int = 0
    add_count: int = 0
    remove_count: int = 0
    total_added_usd: float = 0.0
    total_removed_usd: float = 0.0
    events: list[LiquidityEventItem] = Field(default_factory=list)


class TopTraderItem(BaseModel):
    """Single top trader record from /tokens/{token_address}/top_traders."""

    wallet_address: str
    realized_pnl_usd: float | None = None
    unrealized_pnl_usd: float | None = None
    token_balance: float | None = None
    total_buy_usd: float | None = None
    total_sell_usd: float | None = None
    total_buy_count: int | None = None
    total_sell_count: int | None = None
    holding_percentage: float | None = None
    explorer_url: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)


class WalletReputationItem(BaseModel):
    """Cross-token PnL reputation for a top trader wallet from /wallets/{address}/pnl."""

    wallet_address: str
    available: bool = True
    realized_pnl_usd: float | None = None
    unrealized_pnl_usd: float | None = None
    total_pnl_usd: float | None = None
    total_tokens: int | None = None
    win_rate: float | None = None
    total_trades: int | None = None
    raw: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class SignalStatus(BaseModel):
    """Diagnostic status for an individual CoinGecko sub-endpoint call."""

    ok: bool
    status_code: int | None = None
    latency_ms: float | None = None
    note: str | None = None


class TokenDossier(BaseModel):
    """Combined on-chain intelligence dossier for a Solana token/pool."""

    input_address: str
    resolved_as: Literal["pool", "token", "explicit_pair", "unresolved"]
    pool_address: str | None = None
    token_address: str | None = None
    pool_overview: RadarPool | None = None
    token_info: TokenMetadata | None = None
    liquidity_events: LiquidityEventsSummary = Field(
        default_factory=LiquidityEventsSummary
    )
    top_traders: list[TopTraderItem] = Field(default_factory=list)
    wallet_reputations: list[WalletReputationItem] = Field(default_factory=list)
    signal_statuses: dict[str, SignalStatus] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    fetched_at: str
    cached: bool = False
