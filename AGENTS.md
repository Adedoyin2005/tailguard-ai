# AGENTS.md — TailGuard AI Project Context & Rules

> **Hackathon:** Long Tail: a CoinGecko API Hackathon on Solana (AI Agents Track)
> **Deadline:** December 15, 2026

## 1. Project Overview
**TailGuard AI** is an autonomous due-diligence and rug-detection AI agent for Solana's long-tail tokens. Users can click any newly launched Solana pool or paste a Solana token/pool address to receive:
- An instant **0–100 Safety Score** and **verdict badge**
- Plain-English **red flags**, **green flags**, and an **executive summary**
- **Whale & liquidity breakdown** (liquidity pull detection, top trader concentration, wallet PnL reputation)
- A **live ticking trade feed** and short-term pressure stats (`5m`/`15m`/`1h`) inside a sleek dark-mode **"Solana Security Terminal"** UI

## 2. Architecture & Tech Stack
- **Backend (`/backend`):**
  - Python 3.11+ + **FastAPI** + Uvicorn
  - Async `httpx` client (`httpx.AsyncClient`) for parallel CoinGecko Analyst REST calls (`asyncio.gather`)
  - FastAPI **WebSocket proxy** connecting upstream to CoinGecko WebSocket so API keys remain strictly server-side
  - Pydantic v2 models for request/response validation and Gemini structured outputs
- **AI Agent (`/backend`):**
  - **Gemini API** via the official `google-genai` Python SDK
  - Structured JSON output schema returning:
    - `safety_score` (`int`, 0–100)
    - `verdict` (`str` badge, e.g., `SAFE`, `CAUTION`, `HIGH_RISK`, `RUG_ALERT`)
    - `red_flags` (`list[str]`)
    - `green_flags` (`list[str]`)
    - `executive_summary` (`str`)
- **Frontend (`/frontend`):**
  - **React + Vite + Tailwind CSS**
  - Dark-mode "Solana Security Terminal" aesthetic
  - Communicates exclusively with the local/deployed FastAPI backend (REST + WebSocket); **never** calls CoinGecko or Gemini directly

## 3. CoinGecko Analyst API Integration
- **Docs Reference:** https://docs.coingecko.com/
- **REST Base URL:** `https://pro-api.coingecko.com/api/v3`
- **Auth Header:** `x-cg-pro-api-key: <COINGECKO_API_KEY>` (loaded strictly from `backend/.env`)
- **Connectivity Check:** `GET /ping`
- **Hackathon Entitlement:** Includes REST API + WebSocket (`wss://stream.coingecko.com/v1`); Webhooks are excluded.

### REST Endpoints
1. **Live Launch Radar:**
   - `GET /onchain/networks/new_pools` (filter results to Solana pools)
2. **Metadata & Socials Check:**
   - `GET /onchain/networks/solana/tokens/{address}/info`
3. **Liquidity Pull / Rug Detection:**
   - `GET /onchain/networks/solana/pools/{pool_address}/liquidity_events`
4. **Whale & Insider Concentration:**
   - `GET /onchain/networks/solana/tokens/{token_address}/top_traders`
5. **Top Trader Wallet Reputation:**
   - `GET /onchain/wallets/{address}/pnl`

### WebSocket Stream
- **Upstream URL:** `wss://stream.coingecko.com/v1`
- **Channels to Proxy (via FastAPI WebSocket endpoint):**
  - `OnchainTrade` (`G2`) — live buys/sells stream
  - `OnchainPoolStats` (`G5`) — live `5m` / `15m` / `1h` buy/sell pressure & pool stats

## 4. Strict Security & Secrets Rules
- **NEVER** hardcode `COINGECKO_API_KEY` or `GEMINI_API_KEY` anywhere in source code, tests, scripts, or docs.
- **NEVER** expose API keys in frontend code, Vite env vars (`VITE_*`), git commits, HTTP error responses, or terminal/server logs.
- Always store real secrets in `backend/.env` (gitignored).
- Always maintain `backend/.env.example` with placeholder values only (e.g., `COINGECKO_API_KEY=your_coingecko_pro_api_key_here`).
- Redact sensitive headers (`x-cg-pro-api-key`, `Authorization`, query params containing keys) from any debug logging or exception formatting.
- All CoinGecko REST/WebSocket connections and Gemini API calls MUST run server-side through the FastAPI backend.

## 5. Engineering Guidelines
- **Concurrency & Resilience:** Fetch independent CoinGecko token/pool signals concurrently via `asyncio.gather(..., return_exceptions=True)` so a single missing or rate-limited sub-endpoint (common for brand-new long-tail pools) degrades gracefully instead of crashing the audit.
- **Address Resolution:** Support both **pool addresses** and **token mint addresses** cleanly, resolving the counterpart address when needed so all 5 endpoints receive the exact identifier they expect.
- **Rate Limits & Caching:** Use short-TTL in-memory caching for `/new_pools` radar polling and repeat token audits to avoid burning CoinGecko Analyst API quota unnecessarily.
- **Input Validation:** Validate Solana Base58 addresses at the API boundary before issuing upstream requests.
- **Clean Separation:** Keep CoinGecko client logic, Gemini analysis logic, WebSocket proxy logic, and FastAPI route handlers in separate modules under `backend/app/`.
- **UI Design Standard:** Follow [UNVIBE.md](UNVIBE.md) strictly for all frontend design, colour tokens, typography, contrast, and accessibility checks.
