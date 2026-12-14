"""Async CoinGecko Analyst API client for Solana on-chain intelligence."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.config import Settings
from app.schemas.coingecko import (
    LiquidityEventItem,
    LiquidityEventsSummary,
    RadarPool,
    RadarResponse,
    SignalStatus,
    TokenDossier,
    TokenMetadata,
    TopTraderItem,
    WalletReputationItem,
)

logger = logging.getLogger(__name__)


class CoinGeckoAPIError(Exception):
    """Sanitized upstream error from CoinGecko Pro API (never contains secrets)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        latency_ms: float | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.latency_ms = latency_ms


class _TTLCache:
    """Lightweight in-memory TTL cache to reduce CoinGecko quota usage."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: Any, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        self._store[key] = (time.monotonic() + ttl_seconds, value)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _strip_network_prefix(raw_id: str | None) -> str | None:
    if not raw_id:
        return None
    if "_" in raw_id:
        prefix, rest = raw_id.split("_", 1)
        if prefix.lower() == "solana":
            return rest
    return raw_id


def _index_included(included: list[dict[str, Any]] | None) -> dict[tuple[str, str], dict[str, Any]]:
    index: dict[tuple[str, str], dict[str, Any]] = {}
    if not included:
        return index
    for item in included:
        item_type = item.get("type")
        item_id = item.get("id")
        if item_type and item_id:
            index[(str(item_type), str(item_id))] = item
    return index


def _is_solana_pool(pool_obj: dict[str, Any]) -> bool:
    pool_id = str(pool_obj.get("id", ""))
    if pool_id.startswith("solana_"):
        return True
    relationships = pool_obj.get("relationships") or {}
    network_data = (relationships.get("network") or {}).get("data") or {}
    if str(network_data.get("id", "")).lower() == "solana":
        return True
    base_data = (relationships.get("base_token") or {}).get("data") or {}
    if str(base_data.get("id", "")).startswith("solana_"):
        return True
    return False


def _parse_radar_pool(
    pool_obj: dict[str, Any],
    included_index: dict[tuple[str, str], dict[str, Any]],
) -> RadarPool:
    attrs = pool_obj.get("attributes") or {}
    rels = pool_obj.get("relationships") or {}

    dex_ref = (rels.get("dex") or {}).get("data") or {}
    dex_id = dex_ref.get("id")
    dex_obj = included_index.get(("dex", str(dex_id))) if dex_id else None
    dex_name = (dex_obj.get("attributes") or {}).get("name") if dex_obj else None

    base_ref = (rels.get("base_token") or {}).get("data") or {}
    base_id = base_ref.get("id")
    base_obj = included_index.get(("token", str(base_id))) if base_id else None
    base_attrs = (base_obj.get("attributes") or {}) if base_obj else {}

    quote_ref = (rels.get("quote_token") or {}).get("data") or {}
    quote_id = quote_ref.get("id")
    quote_obj = included_index.get(("token", str(quote_id))) if quote_id else None
    quote_attrs = (quote_obj.get("attributes") or {}) if quote_obj else {}

    volume_usd = attrs.get("volume_usd") or {}
    price_change = attrs.get("price_change_percentage") or {}
    txns = attrs.get("transactions") or {}
    txns_m5 = txns.get("m5") or {}
    txns_h1 = txns.get("h1") or {}

    pool_address = str(attrs.get("address") or _strip_network_prefix(pool_obj.get("id")) or "")
    base_token_address = base_attrs.get("address") or _strip_network_prefix(base_id)
    quote_token_address = quote_attrs.get("address") or _strip_network_prefix(quote_id)

    return RadarPool(
        pool_address=pool_address,
        name=str(attrs.get("name") or pool_address),
        dex_id=str(dex_id) if dex_id else None,
        dex_name=str(dex_name) if dex_name else None,
        base_token_address=str(base_token_address) if base_token_address else None,
        base_token_symbol=base_attrs.get("symbol"),
        base_token_name=base_attrs.get("name"),
        quote_token_address=str(quote_token_address) if quote_token_address else None,
        quote_token_symbol=quote_attrs.get("symbol"),
        price_usd=_to_float(attrs.get("base_token_price_usd")),
        reserve_in_usd=_to_float(attrs.get("reserve_in_usd")),
        fdv_usd=_to_float(attrs.get("fdv_usd")),
        market_cap_usd=_to_float(attrs.get("market_cap_usd")),
        volume_m5_usd=_to_float(volume_usd.get("m5")),
        volume_h1_usd=_to_float(volume_usd.get("h1")),
        volume_h24_usd=_to_float(volume_usd.get("h24")),
        price_change_m5=_to_float(price_change.get("m5")),
        price_change_h1=_to_float(price_change.get("h1")),
        price_change_h24=_to_float(price_change.get("h24")),
        buys_m5=_to_int(txns_m5.get("buys")),
        sells_m5=_to_int(txns_m5.get("sells")),
        buys_h1=_to_int(txns_h1.get("buys")),
        sells_h1=_to_int(txns_h1.get("sells")),
        pool_created_at=attrs.get("pool_created_at"),
    )


def _parse_token_info(token_address: str, payload: dict[str, Any]) -> TokenMetadata:
    data = payload.get("data") or {}
    attrs = data.get("attributes") if isinstance(data, dict) else {}
    attrs = attrs or {}

    websites_raw = attrs.get("websites") or []
    websites: list[str] = []
    for site in websites_raw:
        if isinstance(site, str):
            websites.append(site)
        elif isinstance(site, dict) and site.get("url"):
            websites.append(str(site["url"]))

    return TokenMetadata(
        address=str(attrs.get("address") or token_address),
        name=attrs.get("name"),
        symbol=attrs.get("symbol"),
        image_url=attrs.get("image_url"),
        description=attrs.get("description"),
        websites=websites,
        twitter_handle=attrs.get("twitter_handle"),
        telegram_handle=attrs.get("telegram_handle"),
        discord_url=attrs.get("discord_url"),
        gt_score=_to_float(attrs.get("gt_score")),
        gt_score_details=attrs.get("gt_score_details") or {},
        holders=attrs.get("holders") or {},
        mint_authority=attrs.get("mint_authority"),
        freeze_authority=attrs.get("freeze_authority"),
        coingecko_coin_id=attrs.get("coingecko_coin_id"),
        raw_attributes=attrs,
    )


def _parse_liquidity_events(payload: dict[str, Any]) -> LiquidityEventsSummary:
    raw_items = payload.get("data") or []
    if not isinstance(raw_items, list):
        raw_items = []

    events: list[LiquidityEventItem] = []
    add_count = 0
    remove_count = 0
    total_added_usd = 0.0
    total_removed_usd = 0.0

    for item in raw_items:
        attrs = item.get("attributes") if isinstance(item, dict) and "attributes" in item else item
        if not isinstance(attrs, dict):
            continue
        kind = str(attrs.get("kind") or attrs.get("type") or "").lower() or None
        vol_usd = _to_float(
            attrs.get("volume_in_usd")
            or attrs.get("amount_usd")
            or attrs.get("usd_value")
        )
        if kind == "add":
            add_count += 1
            if vol_usd is not None:
                total_added_usd += vol_usd
        elif kind == "remove":
            remove_count += 1
            if vol_usd is not None:
                total_removed_usd += vol_usd

        events.append(
            LiquidityEventItem(
                tx_hash=attrs.get("tx_hash"),
                kind=kind,
                block_timestamp=attrs.get("block_timestamp") or attrs.get("timestamp"),
                volume_in_usd=vol_usd,
                tx_from_address=attrs.get("tx_from_address") or attrs.get("wallet_address"),
                raw=attrs,
            )
        )

    return LiquidityEventsSummary(
        available=True,
        total_events=len(events),
        add_count=add_count,
        remove_count=remove_count,
        total_added_usd=round(total_added_usd, 2),
        total_removed_usd=round(total_removed_usd, 2),
        events=events,
    )


def _parse_top_traders(payload: dict[str, Any]) -> list[TopTraderItem]:
    data = payload.get("data")
    raw_traders: list[Any] = []
    if isinstance(data, list):
        raw_traders = data
    elif isinstance(data, dict):
        attrs = data.get("attributes") or {}
        if isinstance(attrs, dict):
            for key in ("traders", "top_traders", "results", "data"):
                if isinstance(attrs.get(key), list):
                    raw_traders = attrs[key]
                    break
        if not raw_traders:
            for key in ("traders", "top_traders", "results"):
                if isinstance(data.get(key), list):
                    raw_traders = data[key]
                    break

    parsed: list[TopTraderItem] = []
    for item in raw_traders:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else item
        wallet = (
            attrs.get("address")
            or attrs.get("wallet_address")
            or attrs.get("trader_address")
            or item.get("id")
        )
        if not wallet:
            continue
        parsed.append(
            TopTraderItem(
                wallet_address=str(wallet),
                realized_pnl_usd=_to_float(
                    attrs.get("realized_pnl_usd") or attrs.get("realized_profit_usd")
                ),
                unrealized_pnl_usd=_to_float(
                    attrs.get("unrealized_pnl_usd") or attrs.get("unrealized_profit_usd")
                ),
                token_balance=_to_float(attrs.get("token_balance")),
                total_buy_usd=_to_float(
                    attrs.get("total_buy_usd") or attrs.get("bought_usd") or attrs.get("buy_volume_usd")
                ),
                total_sell_usd=_to_float(
                    attrs.get("total_sell_usd") or attrs.get("sold_usd") or attrs.get("sell_volume_usd")
                ),
                total_buy_count=_to_int(
                    attrs.get("total_buy_count") or attrs.get("buy_tx_count") or attrs.get("buys")
                ),
                total_sell_count=_to_int(
                    attrs.get("total_sell_count") or attrs.get("sell_tx_count") or attrs.get("sells")
                ),
                holding_percentage=_to_float(
                    attrs.get("holding_percentage") or attrs.get("token_balance_percentage")
                ),
                explorer_url=attrs.get("explorer_url"),
                raw=attrs,
            )
        )
    return parsed


def _parse_wallet_pnl(wallet_address: str, payload: dict[str, Any]) -> WalletReputationItem:
    data = payload.get("data")
    attrs: dict[str, Any] = {}
    if isinstance(data, dict):
        attrs = data.get("attributes") if isinstance(data.get("attributes"), dict) else data
    elif isinstance(payload, dict):
        attrs = payload

    summary = attrs.get("summary") if isinstance(attrs.get("summary"), dict) else attrs

    realized = _to_float(
        summary.get("realized_pnl_usd")
        or summary.get("total_realized_pnl_usd")
        or attrs.get("total_realized_pnl_usd")
        or attrs.get("realized_pnl_usd")
    )
    unrealized = _to_float(
        summary.get("unrealized_pnl_usd")
        or summary.get("total_unrealized_pnl_usd")
        or attrs.get("total_unrealized_pnl_usd")
        or attrs.get("unrealized_pnl_usd")
    )
    total = _to_float(
        summary.get("total_pnl_usd")
        or summary.get("net_pnl_usd")
        or attrs.get("total_pnl_usd")
    )
    if total is None and (realized is not None or unrealized is not None):
        total = (realized or 0.0) + (unrealized or 0.0)

    total_tokens = _to_int(summary.get("total_tokens") or attrs.get("total_tokens"))
    win_rate = _to_float(
        summary.get("win_rate")
        or summary.get("win_rate_percentage")
        or attrs.get("win_rate")
    )
    total_trades = _to_int(
        summary.get("total_trades")
        or summary.get("trade_count")
        or attrs.get("total_trades")
    )

    # Derive win_rate & trade counts from token_stats when top-level summary omits them.
    token_stats = attrs.get("token_stats")
    if isinstance(token_stats, list) and token_stats:
        if win_rate is None:
            scored = [
                _to_float(ts.get("realized_pnl_usd"))
                for ts in token_stats
                if isinstance(ts, dict) and ts.get("realized_pnl_usd") is not None
            ]
            valid_scored = [val for val in scored if val is not None]
            if valid_scored:
                wins = sum(1 for val in valid_scored if val > 0)
                win_rate = round((wins / len(valid_scored)) * 100.0, 1)
        if total_trades is None:
            trade_sum = 0
            for ts in token_stats:
                if isinstance(ts, dict):
                    trade_sum += (_to_int(ts.get("total_buy_count")) or 0) + (
                        _to_int(ts.get("total_sell_count")) or 0
                    )
            if trade_sum > 0:
                total_trades = trade_sum

    return WalletReputationItem(
        wallet_address=wallet_address,
        available=True,
        realized_pnl_usd=realized,
        unrealized_pnl_usd=unrealized,
        total_pnl_usd=total,
        total_tokens=total_tokens,
        win_rate=win_rate,
        total_trades=total_trades,
        raw=attrs,
    )


class CoinGeckoClient:
    """Async client for CoinGecko Pro Onchain API with short-TTL caching & retries."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._cache = _TTLCache()
        self._radar_pool_index: dict[str, RadarPool] = {}
        self._radar_token_index: dict[str, RadarPool] = {}

        headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": "TailGuardAI/0.1",
        }
        if settings.has_coingecko_key and settings.coingecko_api_key is not None:
            headers["x-cg-pro-api-key"] = settings.coingecko_api_key.get_secret_value().strip()

        timeout = httpx.Timeout(
            connect=5.0,
            read=settings.coingecko_timeout_seconds,
            write=5.0,
            pool=5.0,
        )
        self._client = httpx.AsyncClient(
            base_url=settings.coingecko_rest_base_url.rstrip("/") + "/",
            headers=headers,
            timeout=timeout,
            follow_redirects=True,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _ensure_api_key(self) -> None:
        if not self._settings.has_coingecko_key:
            raise CoinGeckoAPIError(
                "COINGECKO_API_KEY is not configured in backend/.env",
                status_code=503,
            )

    async def _request_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        max_retries: int = 2,
    ) -> tuple[dict[str, Any], int, float]:
        """Issue an authenticated GET request with safe error handling and retry."""
        self._ensure_api_key()
        relative_path = path.lstrip("/")
        last_error: CoinGeckoAPIError | None = None

        for attempt in range(max_retries + 1):
            started = time.perf_counter()
            try:
                response = await self._client.get(relative_path, params=params)
                latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
            except httpx.TimeoutException:
                latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
                last_error = CoinGeckoAPIError(
                    f"CoinGecko request timed out for {path}",
                    status_code=504,
                    latency_ms=latency_ms,
                )
                if attempt < max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error from None
            except httpx.HTTPError:
                latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
                last_error = CoinGeckoAPIError(
                    f"Network error contacting CoinGecko for {path}",
                    status_code=502,
                    latency_ms=latency_ms,
                )
                if attempt < max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                raise last_error from None

            if response.status_code == 200:
                try:
                    return response.json(), response.status_code, latency_ms
                except ValueError:
                    raise CoinGeckoAPIError(
                        f"Invalid JSON returned by CoinGecko for {path}",
                        status_code=502,
                        latency_ms=latency_ms,
                    ) from None

            if response.status_code in (429, 502, 503, 504) and attempt < max_retries:
                retry_after = _to_float(response.headers.get("Retry-After"))
                delay = min(retry_after, 3.0) if retry_after else 0.6 * (2**attempt)
                await asyncio.sleep(delay)
                continue

            # Extract a brief, non-secret error message from upstream response body.
            detail = self._extract_error_detail(response)
            raise CoinGeckoAPIError(
                f"CoinGecko HTTP {response.status_code} on {path}: {detail}",
                status_code=response.status_code,
                latency_ms=latency_ms,
            )

        assert last_error is not None
        raise last_error

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            body = response.json()
            if isinstance(body, dict):
                if "errors" in body and isinstance(body["errors"], list) and body["errors"]:
                    first = body["errors"][0]
                    if isinstance(first, dict):
                        return str(first.get("title") or first.get("detail") or first)
                    return str(first)
                if "status" in body and isinstance(body["status"], dict):
                    return str(body["status"].get("error_message") or body["status"])
                if "error" in body:
                    return str(body["error"])
        except ValueError:
            pass
        return response.reason_phrase or "Upstream request failed"

    # ------------------------------------------------------------------
    # Endpoint 1: Live Launch Radar — GET /onchain/networks/new_pools
    # ------------------------------------------------------------------
    async def get_new_solana_pools(
        self,
        *,
        limit: int = 20,
        pages: int = 2,
        force_refresh: bool = False,
    ) -> RadarResponse:
        cache_key = f"radar:new_pools:{limit}:{pages}"
        if not force_refresh:
            cached_resp: RadarResponse | None = self._cache.get(cache_key)
            if cached_resp is not None:
                return cached_resp.model_copy(update={"cached": True})

        page_tasks = [
            self._request_json(
                "/onchain/networks/new_pools",
                params={"include": "base_token,quote_token,dex", "page": page},
            )
            for page in range(1, max(1, min(pages, 3)) + 1)
        ]
        results = await asyncio.gather(*page_tasks, return_exceptions=True)

        solana_pools: list[RadarPool] = []
        seen_addresses: set[str] = set()
        first_error: Exception | None = None

        for result in results:
            if isinstance(result, Exception):
                if first_error is None:
                    first_error = result
                continue
            payload, _, _ = result
            included_idx = _index_included(payload.get("included"))
            for pool_obj in payload.get("data") or []:
                if not isinstance(pool_obj, dict) or not _is_solana_pool(pool_obj):
                    continue
                parsed = _parse_radar_pool(pool_obj, included_idx)
                if parsed.pool_address and parsed.pool_address not in seen_addresses:
                    seen_addresses.add(parsed.pool_address)
                    solana_pools.append(parsed)
                    self._radar_pool_index[parsed.pool_address] = parsed
                    if parsed.base_token_address:
                        self._radar_token_index[parsed.base_token_address] = parsed

        if not solana_pools and first_error is not None:
            raise first_error

        response = RadarResponse(
            network="solana",
            count=len(solana_pools[:limit]),
            cached=False,
            fetched_at=_utc_now_iso(),
            pools=solana_pools[:limit],
        )
        self._cache.set(cache_key, response, self._settings.radar_cache_ttl_seconds)
        return response

    # ------------------------------------------------------------------
    # Endpoint 2: Token Metadata & Socials
    # ------------------------------------------------------------------
    async def get_token_info(
        self, token_address: str
    ) -> tuple[TokenMetadata, SignalStatus]:
        payload, status_code, latency_ms = await self._request_json(
            f"/onchain/networks/solana/tokens/{token_address}/info"
        )
        return (
            _parse_token_info(token_address, payload),
            SignalStatus(ok=True, status_code=status_code, latency_ms=latency_ms),
        )

    # ------------------------------------------------------------------
    # Endpoint 3: Pool Liquidity Events (Rug / Pull Detection)
    # ------------------------------------------------------------------
    async def get_pool_liquidity_events(
        self, pool_address: str, *, per_page: int = 25
    ) -> tuple[LiquidityEventsSummary, SignalStatus]:
        payload, status_code, latency_ms = await self._request_json(
            f"/onchain/networks/solana/pools/{pool_address}/liquidity_events",
            params={"per_page": per_page},
        )
        return (
            _parse_liquidity_events(payload),
            SignalStatus(ok=True, status_code=status_code, latency_ms=latency_ms),
        )

    # ------------------------------------------------------------------
    # Endpoint 4: Token Top Traders (Whale / Insider Concentration)
    # ------------------------------------------------------------------
    async def get_token_top_traders(
        self, token_address: str
    ) -> tuple[list[TopTraderItem], SignalStatus]:
        payload, status_code, latency_ms = await self._request_json(
            f"/onchain/networks/solana/tokens/{token_address}/top_traders"
        )
        return (
            _parse_top_traders(payload),
            SignalStatus(ok=True, status_code=status_code, latency_ms=latency_ms),
        )

    # ------------------------------------------------------------------
    # Endpoint 5: Top Trader Wallet Reputation (PnL)
    # ------------------------------------------------------------------
    async def get_wallet_pnl(
        self, wallet_address: str
    ) -> tuple[WalletReputationItem, SignalStatus]:
        payload, status_code, latency_ms = await self._request_json(
            f"/onchain/wallets/{wallet_address}/pnl",
            params={"networks": "solana"},
        )
        return (
            _parse_wallet_pnl(wallet_address, payload),
            SignalStatus(ok=True, status_code=status_code, latency_ms=latency_ms),
        )

    # ------------------------------------------------------------------
    # Address Resolution (Pool <-> Token Mint)
    # ------------------------------------------------------------------
    async def resolve_addresses(
        self,
        address: str,
        *,
        pool_address: str | None = None,
        token_address: str | None = None,
    ) -> tuple[str, str | None, str | None, RadarPool | None]:
        """Resolve an arbitrary Solana pool or token mint into a (pool, token) pair."""
        if pool_address and token_address:
            overview = self._radar_pool_index.get(pool_address)
            return "explicit_pair", pool_address, token_address, overview

        if address in self._radar_pool_index:
            cached_pool = self._radar_pool_index[address]
            return "pool", cached_pool.pool_address, cached_pool.base_token_address, cached_pool

        if address in self._radar_token_index:
            cached_pool = self._radar_token_index[address]
            return "token", cached_pool.pool_address, address, cached_pool

        pool_lookup_task = self._request_json(
            f"/onchain/networks/solana/pools/{address}",
            params={"include": "base_token,quote_token,dex"},
            max_retries=1,
        )
        token_pools_task = self._request_json(
            f"/onchain/networks/solana/tokens/{address}/pools",
            params={"include": "base_token,quote_token,dex", "page": 1},
            max_retries=1,
        )
        pool_res, token_pools_res = await asyncio.gather(
            pool_lookup_task, token_pools_task, return_exceptions=True
        )

        if not isinstance(pool_res, Exception):
            payload, _, _ = pool_res
            pool_data = payload.get("data")
            if isinstance(pool_data, dict):
                included_idx = _index_included(payload.get("included"))
                overview = _parse_radar_pool(pool_data, included_idx)
                return "pool", overview.pool_address or address, overview.base_token_address, overview

        if not isinstance(token_pools_res, Exception):
            payload, _, _ = token_pools_res
            pools_list = payload.get("data") or []
            if isinstance(pools_list, list) and pools_list:
                included_idx = _index_included(payload.get("included"))
                parsed_pools = [
                    _parse_radar_pool(p, included_idx)
                    for p in pools_list
                    if isinstance(p, dict)
                ]
                # Prefer highest-liquidity pool (first returned by CoinGecko is typically top pool).
                best_pool = max(
                    parsed_pools,
                    key=lambda p: p.reserve_in_usd if p.reserve_in_usd is not None else -1.0,
                )
                return "token", best_pool.pool_address, address, best_pool

        # Fallback: treat address as token mint if neither lookup found a pool.
        return "unresolved", pool_address, token_address or address, None

    # ------------------------------------------------------------------
    # Full Parallel Dossier Aggregation
    # ------------------------------------------------------------------
    async def collect_token_dossier(
        self,
        address: str,
        *,
        pool_address: str | None = None,
        token_address: str | None = None,
        max_wallet_pnl: int = 3,
        force_refresh: bool = False,
    ) -> TokenDossier:
        cache_key = f"dossier:{address}:{pool_address or ''}:{token_address or ''}:{max_wallet_pnl}"
        if not force_refresh:
            cached_dossier: TokenDossier | None = self._cache.get(cache_key)
            if cached_dossier is not None:
                return cached_dossier.model_copy(update={"cached": True})

        resolved_as, resolved_pool, resolved_token, pool_overview = await self.resolve_addresses(
            address,
            pool_address=pool_address,
            token_address=token_address,
        )

        warnings: list[str] = []
        signal_statuses: dict[str, SignalStatus] = {}

        if resolved_as == "unresolved":
            warnings.append(
                "Could not confirm whether address is a pool or token via pool lookup; attempting token endpoints directly."
            )

        # Stage 1: Fetch token info, pool liquidity events, and top traders in parallel.
        async def _noop(reason: str) -> None:
            raise CoinGeckoAPIError(reason, status_code=None)

        token_info_coro = (
            self.get_token_info(resolved_token)
            if resolved_token
            else _noop("Token address unavailable")
        )
        liq_events_coro = (
            self.get_pool_liquidity_events(resolved_pool)
            if resolved_pool
            else _noop("Pool address unavailable")
        )
        top_traders_coro = (
            self.get_token_top_traders(resolved_token)
            if resolved_token
            else _noop("Token address unavailable")
        )

        token_info_res, liq_events_res, top_traders_res = await asyncio.gather(
            token_info_coro,
            liq_events_coro,
            top_traders_coro,
            return_exceptions=True,
        )

        token_info: TokenMetadata | None = None
        if isinstance(token_info_res, Exception):
            err = token_info_res
            status_code = err.status_code if isinstance(err, CoinGeckoAPIError) else None
            latency_ms = err.latency_ms if isinstance(err, CoinGeckoAPIError) else None
            note = str(err)
            signal_statuses["token_info"] = SignalStatus(
                ok=False, status_code=status_code, latency_ms=latency_ms, note=note
            )
            warnings.append(f"Token metadata unavailable: {note}")
        else:
            token_info, signal_statuses["token_info"] = token_info_res

        if isinstance(liq_events_res, Exception):
            err = liq_events_res
            status_code = err.status_code if isinstance(err, CoinGeckoAPIError) else None
            latency_ms = err.latency_ms if isinstance(err, CoinGeckoAPIError) else None
            note = str(err)
            if status_code == 400:
                note = (
                    "Liquidity events endpoint returned HTTP 400 (CoinGecko currently supports "
                    "select Solana DEXes such as PumpSwap and Meteora DAMM v2)."
                )
            signal_statuses["liquidity_events"] = SignalStatus(
                ok=False, status_code=status_code, latency_ms=latency_ms, note=note
            )
            liquidity_events = LiquidityEventsSummary(available=False, note=note)
            warnings.append(note)
        else:
            liquidity_events, signal_statuses["liquidity_events"] = liq_events_res

        top_traders: list[TopTraderItem] = []
        if isinstance(top_traders_res, Exception):
            err = top_traders_res
            status_code = err.status_code if isinstance(err, CoinGeckoAPIError) else None
            latency_ms = err.latency_ms if isinstance(err, CoinGeckoAPIError) else None
            note = str(err)
            signal_statuses["top_traders"] = SignalStatus(
                ok=False, status_code=status_code, latency_ms=latency_ms, note=note
            )
            warnings.append(f"Top traders unavailable: {note}")
        else:
            top_traders, signal_statuses["top_traders"] = top_traders_res

        # Stage 2: Fetch wallet PnL reputation concurrently for top N unique traders.
        wallet_reputations: list[WalletReputationItem] = []
        unique_wallets: list[str] = []
        for trader in top_traders:
            if trader.wallet_address not in unique_wallets:
                unique_wallets.append(trader.wallet_address)
            if len(unique_wallets) >= max(0, max_wallet_pnl):
                break

        if unique_wallets:
            pnl_results = await asyncio.gather(
                *(self.get_wallet_pnl(w) for w in unique_wallets),
                return_exceptions=True,
            )
            ok_count = 0
            latencies: list[float] = []
            for wallet, pnl_res in zip(unique_wallets, pnl_results):
                if isinstance(pnl_res, Exception):
                    wallet_reputations.append(
                        WalletReputationItem(
                            wallet_address=wallet,
                            available=False,
                            error=str(pnl_res),
                        )
                    )
                else:
                    rep, status = pnl_res
                    wallet_reputations.append(rep)
                    ok_count += 1
                    if status.latency_ms is not None:
                        latencies.append(status.latency_ms)

            signal_statuses["wallet_pnl"] = SignalStatus(
                ok=ok_count > 0,
                status_code=200 if ok_count > 0 else None,
                latency_ms=round(max(latencies), 1) if latencies else None,
                note=f"Fetched {ok_count}/{len(unique_wallets)} top trader wallet PnL profiles.",
            )
        else:
            signal_statuses["wallet_pnl"] = SignalStatus(
                ok=False,
                note="Skipped wallet PnL because no top traders were returned for this token yet.",
            )

        dossier = TokenDossier(
            input_address=address,
            resolved_as=resolved_as,  # type: ignore[arg-type]
            pool_address=resolved_pool,
            token_address=resolved_token,
            pool_overview=pool_overview,
            token_info=token_info,
            liquidity_events=liquidity_events,
            top_traders=top_traders,
            wallet_reputations=wallet_reputations,
            signal_statuses=signal_statuses,
            warnings=warnings,
            fetched_at=_utc_now_iso(),
            cached=False,
        )
        self._cache.set(cache_key, dossier, self._settings.dossier_cache_ttl_seconds)
        return dossier
