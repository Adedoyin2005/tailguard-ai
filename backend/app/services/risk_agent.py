"""Autonomous Solana rug-detection AI agent using Gemini (google-genai) + deterministic fallback."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any

from app.config import Settings
from app.schemas.audit import AIAuditReport, AuditResponse, AuditVerdict, RiskMetrics
from app.schemas.coingecko import TokenDossier

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = """You are TailGuard AI, an expert Solana DeFi security analyst and autonomous rug-pull detection agent.
You receive real-time on-chain telemetry from CoinGecko's Analyst API for a Solana token/pool:
- Pool overview (liquidity reserve USD, FDV, volume, buys/sells, DEX)
- Token metadata & socials (GeckoTerminal score, websites, Twitter/Telegram/Discord, mint/freeze authority)
- Pool liquidity events (add vs remove events and USD volume removed)
- Top traders concentration & buy/sell volume ratios
- Top trader wallet PnL reputations (realized PnL, win rate, total tokens traded)

Rules:
1. Return ONLY valid JSON matching the required schema: safety_score (0-100), verdict, red_flags, green_flags, executive_summary.
2. Map verdict consistently to safety_score:
   - 75-100 -> SAFE
   - 50-74  -> CAUTION
   - 25-49  -> HIGH_RISK
   - 0-24   -> RUG_ALERT
3. Be concrete and cite actual numbers from the telemetry (e.g. "$1,954 removed in 1 liquidity pull", "Reserve $2.24", "GT Score 20.8", "0 socials").
4. Never fabricate data that is missing; note missing/unsupported signals transparently (e.g. brand-new pool with 0 traders yet).
5. Keep red_flags (max 6) and green_flags (max 5) punchy, scannable, and plain-English.
6. Keep executive_summary crisp (2-3 sentences), actionable, and objective.
"""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _verdict_from_score(score: int) -> AuditVerdict:
    if score >= 75:
        return "SAFE"
    if score >= 50:
        return "CAUTION"
    if score >= 25:
        return "HIGH_RISK"
    return "RUG_ALERT"


def _authority_is_enabled(value: str | None) -> bool | None:
    if value is None:
        return None
    normalized = str(value).strip().lower()
    if not normalized or normalized in ("null", "none", "revoked", "disabled", "false", "no"):
        return False
    return True


def extract_risk_metrics(dossier: TokenDossier) -> RiskMetrics:
    """Compute quantitative Solana risk metrics from the aggregated CoinGecko dossier."""
    pool = dossier.pool_overview
    info = dossier.token_info
    liq = dossier.liquidity_events

    reserve_usd = pool.reserve_in_usd if pool else None
    fdv_usd = pool.fdv_usd if pool else None
    liq_to_fdv: float | None = None
    if reserve_usd is not None and fdv_usd and fdv_usd > 0:
        liq_to_fdv = round(reserve_usd / fdv_usd, 4)

    has_website = bool(info and info.websites)
    has_twitter = bool(info and info.twitter_handle)
    has_telegram = bool(info and info.telegram_handle)
    has_discord = bool(info and info.discord_url)
    socials_count = sum([has_website, has_twitter, has_telegram, has_discord])

    mint_enabled = _authority_is_enabled(info.mint_authority) if info else None
    freeze_enabled = _authority_is_enabled(info.freeze_authority) if info else None

    total_buy_usd = sum(t.total_buy_usd or 0.0 for t in dossier.top_traders)
    total_sell_usd = sum(t.total_sell_usd or 0.0 for t in dossier.top_traders)
    sell_to_buy_ratio = (
        round(total_sell_usd / total_buy_usd, 2) if total_buy_usd > 0 else None
    )
    top_realized = (
        dossier.top_traders[0].realized_pnl_usd
        if dossier.top_traders and dossier.top_traders[0].realized_pnl_usd is not None
        else None
    )

    available_reps = [w for w in dossier.wallet_reputations if w.available]
    profitable_wallets = sum(
        1 for w in available_reps if (w.realized_pnl_usd or 0.0) > 0
    )
    fresh_burners = sum(
        1
        for w in available_reps
        if w.total_tokens is not None and w.total_tokens <= 3
    )

    return RiskMetrics(
        reserve_usd=reserve_usd,
        fdv_usd=fdv_usd,
        liquidity_to_fdv_ratio=liq_to_fdv,
        gt_score=round(info.gt_score, 1) if info and info.gt_score is not None else None,
        has_website=has_website,
        has_twitter=has_twitter,
        has_telegram=has_telegram,
        has_discord=has_discord,
        socials_count=socials_count,
        mint_authority_enabled=mint_enabled,
        freeze_authority_enabled=freeze_enabled,
        liquidity_events_available=liq.available,
        liquidity_add_count=liq.add_count,
        liquidity_remove_count=liq.remove_count,
        liquidity_added_usd=liq.total_added_usd,
        liquidity_removed_usd=liq.total_removed_usd,
        net_liquidity_flow_usd=round(liq.total_added_usd - liq.total_removed_usd, 2),
        top_trader_count=len(dossier.top_traders),
        top_trader_realized_pnl_usd=round(top_realized, 2) if top_realized is not None else None,
        top_trader_sell_to_buy_ratio=sell_to_buy_ratio,
        analyzed_wallets_count=len(available_reps),
        profitable_wallets_count=profitable_wallets,
        fresh_burner_wallets_count=fresh_burners,
    )


def run_heuristic_audit(dossier: TokenDossier, metrics: RiskMetrics) -> AIAuditReport:
    """Deterministic Solana rug-risk scorer used as baseline and fallback."""
    score = 55
    red_flags: list[str] = []
    green_flags: list[str] = []

    # 1. Liquidity depth
    if metrics.reserve_usd is not None:
        if metrics.reserve_usd < 100:
            score -= 32
            red_flags.append(
                f"Critically drained pool liquidity (${metrics.reserve_usd:,.2f} USD reserve) — strong sign of a rug or dead pool."
            )
        elif metrics.reserve_usd < 2_500:
            score -= 18
            red_flags.append(
                f"Very thin pool liquidity (${metrics.reserve_usd:,.2f} USD reserve) — vulnerable to extreme slippage or instant drain."
            )
        elif metrics.reserve_usd < 15_000:
            score -= 6
            red_flags.append(
                f"Modest early-stage liquidity (${metrics.reserve_usd:,.2f} USD reserve)."
            )
        elif metrics.reserve_usd >= 50_000:
            score += 14
            green_flags.append(
                f"Deep pool liquidity (${metrics.reserve_usd:,.0f} USD reserve)."
            )
        else:
            score += 6
            green_flags.append(
                f"Healthy baseline liquidity (${metrics.reserve_usd:,.0f} USD reserve)."
            )

    # 2. Liquidity pull detection
    if metrics.liquidity_events_available:
        if metrics.liquidity_remove_count > 0:
            removed = metrics.liquidity_removed_usd
            if metrics.reserve_usd is not None and removed > max(metrics.reserve_usd, 500):
                score -= 30
                red_flags.append(
                    f"Major liquidity pull detected: ${removed:,.2f} removed across {metrics.liquidity_remove_count} removal event(s)."
                )
            else:
                score -= 14
                red_flags.append(
                    f"Liquidity removal activity detected ({metrics.liquidity_remove_count} remove event(s), ${removed:,.2f} USD)."
                )
        elif metrics.liquidity_add_count > 0:
            score += 8
            green_flags.append(
                f"No liquidity removals detected ({metrics.liquidity_add_count} add event(s), ${metrics.liquidity_added_usd:,.2f} added)."
            )
        else:
            green_flags.append("No liquidity removal events observed in pool history.")

    # 3. GeckoTerminal trust score & token metadata
    if metrics.gt_score is not None:
        if metrics.gt_score < 35:
            score -= 15
            red_flags.append(
                f"Low GeckoTerminal security/info score ({metrics.gt_score:.1f}/100)."
            )
        elif metrics.gt_score >= 70:
            score += 12
            green_flags.append(
                f"Strong GeckoTerminal trust score ({metrics.gt_score:.1f}/100)."
            )
        elif metrics.gt_score >= 50:
            score += 4

    if metrics.socials_count == 0:
        score -= 8
        red_flags.append("No verified website or social channels (X, Telegram, Discord) listed.")
    elif metrics.socials_count >= 2:
        score += 6
        green_flags.append(
            f"Multiple project links present ({metrics.socials_count} website/social channels)."
        )

    if dossier.token_info and dossier.token_info.coingecko_coin_id:
        score += 10
        green_flags.append(
            f"Listed on CoinGecko catalog ({dossier.token_info.coingecko_coin_id})."
        )

    # 4. Solana token authorities
    if metrics.mint_authority_enabled is True:
        score -= 18
        red_flags.append("Mint authority appears active — deployer may mint unlimited tokens.")
    elif metrics.mint_authority_enabled is False:
        score += 6
        green_flags.append("Mint authority revoked.")

    if metrics.freeze_authority_enabled is True:
        score -= 18
        red_flags.append("Freeze authority appears active — deployer could freeze holder accounts (honeypot risk).")
    elif metrics.freeze_authority_enabled is False:
        score += 4
        green_flags.append("Freeze authority revoked.")

    # 5. Top trader concentration & wallet PnL reputation
    if metrics.top_trader_sell_to_buy_ratio is not None:
        if metrics.top_trader_sell_to_buy_ratio >= 1.8:
            score -= 12
            red_flags.append(
                f"Heavy top-trader distribution (sell/buy volume ratio {metrics.top_trader_sell_to_buy_ratio:.2f}x)."
            )
        elif metrics.top_trader_sell_to_buy_ratio <= 0.75 and metrics.top_trader_count >= 3:
            score += 5
            green_flags.append(
                f"Top traders are net accumulating (sell/buy ratio {metrics.top_trader_sell_to_buy_ratio:.2f}x)."
            )

    if metrics.fresh_burner_wallets_count >= 2:
        score -= 10
        red_flags.append(
            f"{metrics.fresh_burner_wallets_count}/{metrics.analyzed_wallets_count} top trader wallets have minimal history (<=3 tokens traded — potential insider/sniper burners)."
        )
    elif metrics.analyzed_wallets_count >= 2 and metrics.profitable_wallets_count >= 2:
        score += 5
        green_flags.append(
            f"{metrics.profitable_wallets_count}/{metrics.analyzed_wallets_count} analyzed top traders have positive cross-token Solana realized PnL."
        )

    if not red_flags:
        is_established = bool(
            (dossier.token_info and dossier.token_info.coingecko_coin_id)
            or (metrics.reserve_usd is not None and metrics.reserve_usd >= 250_000)
        )
        if is_established:
            red_flags.append(
                "No critical on-chain rug signals detected; continue monitoring live flow for sudden whale exits."
            )
        else:
            red_flags.append(
                "Newly launched long-tail Solana pool — inherently high volatility and limited track record."
            )
    if not green_flags:
        green_flags.append("On-chain telemetry retrieved successfully via CoinGecko Analyst API.")

    clamped_score = max(0, min(100, int(round(score))))
    verdict = _verdict_from_score(clamped_score)

    token_label = (
        (dossier.token_info.symbol if dossier.token_info and dossier.token_info.symbol else None)
        or (dossier.pool_overview.base_token_symbol if dossier.pool_overview else None)
        or (dossier.pool_overview.name if dossier.pool_overview else None)
        or dossier.input_address[:8]
    )

    if verdict == "RUG_ALERT":
        summary = (
            f"{token_label} triggers a RUG_ALERT ({clamped_score}/100) based on severe liquidity or contract risk signals. "
            f"{red_flags[0]} Exercise extreme caution and avoid entering without independent verification."
        )
    elif verdict == "HIGH_RISK":
        summary = (
            f"{token_label} scores {clamped_score}/100 (HIGH_RISK) with multiple on-chain warning signs typical of fragile long-tail launches. "
            f"Primary concern: {red_flags[0]}"
        )
    elif verdict == "CAUTION":
        summary = (
            f"{token_label} scores {clamped_score}/100 (CAUTION), showing mixed early-stage Solana pool fundamentals. "
            f"Monitor live trade flow and liquidity events closely before sizing in."
        )
    else:
        summary = (
            f"{token_label} scores {clamped_score}/100 (SAFE) with strong liquidity depth and clean on-chain telemetry across CoinGecko signals. "
            f"Continue monitoring live pool stats for sudden sell pressure or whale exits."
        )

    return AIAuditReport(
        safety_score=clamped_score,
        verdict=verdict,
        red_flags=red_flags[:6],
        green_flags=green_flags[:5],
        executive_summary=summary,
    )


def _build_compact_evidence(dossier: TokenDossier, metrics: RiskMetrics) -> dict[str, Any]:
    """Create a concise, high-signal JSON payload for Gemini (excluding verbose raw dumps)."""
    pool_data = dossier.pool_overview.model_dump(exclude_none=True) if dossier.pool_overview else None
    token_data = (
        dossier.token_info.model_dump(exclude={"raw_attributes"}, exclude_none=True)
        if dossier.token_info
        else None
    )
    liq_events = [
        ev.model_dump(exclude={"raw"}, exclude_none=True)
        for ev in dossier.liquidity_events.events[:10]
    ]
    traders = [
        tr.model_dump(exclude={"raw"}, exclude_none=True)
        for tr in dossier.top_traders[:8]
    ]
    wallets = [
        w.model_dump(exclude={"raw"}, exclude_none=True)
        for w in dossier.wallet_reputations[:5]
    ]

    return {
        "pool_address": dossier.pool_address,
        "token_address": dossier.token_address,
        "computed_metrics": metrics.model_dump(exclude_none=True),
        "pool_overview": pool_data,
        "token_info": token_data,
        "liquidity_events_summary": {
            "available": dossier.liquidity_events.available,
            "note": dossier.liquidity_events.note,
            "total_events": dossier.liquidity_events.total_events,
            "add_count": dossier.liquidity_events.add_count,
            "remove_count": dossier.liquidity_events.remove_count,
            "total_added_usd": dossier.liquidity_events.total_added_usd,
            "total_removed_usd": dossier.liquidity_events.total_removed_usd,
            "recent_events": liq_events,
        },
        "top_traders": traders,
        "wallet_reputations": wallets,
        "warnings": dossier.warnings,
    }


class RiskAgent:
    """Orchestrates Gemini structured due-diligence with deterministic fallback."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def analyze_dossier(self, dossier: TokenDossier) -> AuditResponse:
        metrics = extract_risk_metrics(dossier)

        if not self._settings.has_gemini_key or self._settings.gemini_api_key is None:
            report = run_heuristic_audit(dossier, metrics)
            return AuditResponse(
                analysis_source="heuristic_fallback",
                model_name="tailguard-heuristic-v1",
                fallback_reason="GEMINI_API_KEY not configured in backend/.env; using deterministic on-chain risk engine.",
                audit=report,
                risk_metrics=metrics,
                dossier=dossier,
                generated_at=_utc_now_iso(),
            )

        api_key = self._settings.gemini_api_key.get_secret_value().strip()
        try:
            report = await self._call_gemini(dossier, metrics, api_key)
            return AuditResponse(
                analysis_source="gemini",
                model_name=self._settings.gemini_model,
                fallback_reason=None,
                audit=report,
                risk_metrics=metrics,
                dossier=dossier,
                generated_at=_utc_now_iso(),
            )
        except Exception as exc:
            safe_err = str(exc).replace(api_key, "[REDACTED]")
            logger.warning("Gemini analysis failed; falling back to heuristic scorer: %s", safe_err)
            report = run_heuristic_audit(dossier, metrics)
            return AuditResponse(
                analysis_source="heuristic_fallback",
                model_name="tailguard-heuristic-v1",
                fallback_reason=f"Gemini request unavailable ({type(exc).__name__}); served deterministic fallback.",
                audit=report,
                risk_metrics=metrics,
                dossier=dossier,
                generated_at=_utc_now_iso(),
            )

    async def _call_gemini(
        self,
        dossier: TokenDossier,
        metrics: RiskMetrics,
        api_key: str,
    ) -> AIAuditReport:
        from google import genai
        from google.genai import types

        evidence = _build_compact_evidence(dossier, metrics)
        prompt = (
            "Analyze this live Solana token/pool on-chain telemetry and return a structured "
            "due-diligence audit JSON:\n\n"
            f"{json.dumps(evidence, indent=2)}"
        )

        client = genai.Client(api_key=api_key)
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=self._settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=AIAuditReport,
                    temperature=0.2,
                ),
            ),
            timeout=self._settings.gemini_timeout_seconds,
        )

        if not response.text:
            raise ValueError("Gemini returned an empty response body.")

        parsed = AIAuditReport.model_validate_json(response.text)
        # Ensure verdict aligns strictly with score bands
        expected_verdict = _verdict_from_score(parsed.safety_score)
        if parsed.verdict != expected_verdict:
            parsed = parsed.model_copy(update={"verdict": expected_verdict})
        return parsed
