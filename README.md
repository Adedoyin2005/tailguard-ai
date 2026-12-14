# TailGuard AI

**Autonomous Solana long-tail token due-diligence and rug-detection agent**, built for **Long Tail: A CoinGecko API Hackathon on Solana** (AI Agents Track).

- **Live App:** https://tailguard-ai.onrender.com/
- **GitHub Repo:** https://github.com/Adedoyin2005/tailguard-ai

Click any newly launched Solana liquidity pool on the Launch Radar—or paste any Solana pool or token mint address—to receive an instant **0–100 Safety Score**, verdict badge (`Safe`, `Watch closely`, `High risk`, `Rug alert`), plain-English red and green flags, liquidity pull forensics, top-trader wallet PnL reputation, and a live ticking trade tape (`5m` / `15m` / `1h` buy/sell pressure).

---

## Architecture

```mermaid
flowchart LR
    UI["React + Vite + Tailwind UI"] -->|REST /api/*| API["FastAPI Backend"]
    UI -->|WS /ws/pool/:pool| WS["FastAPI WebSocket Proxy"]
    API -->|Parallel asyncio.gather| CG["CoinGecko Analyst REST API"]
    API -->|Structured JSON Schema| AI["Gemini 3.5 Flash-Lite (google-genai) + On-Chain Fallback"]
    WS -->|Server-Side Auth Header| CGWS["CoinGecko WebSocket (G2 + G5)"]
```

- **Server-side security:** `COINGECKO_API_KEY` and `GEMINI_API_KEY` live strictly in `backend/.env` (gitignored) and are never exposed to the browser, logs, or git history.
- **Parallel resilience:** All independent CoinGecko signals run concurrently via `asyncio.gather(..., return_exceptions=True)`, degrading gracefully on newly launched pools or DEXes not yet covered by `liquidity_events`.

---

## CoinGecko Analyst API Integration

| Capability | CoinGecko Endpoint / Channel | Purpose in TailGuard AI |
| :--- | :--- | :--- |
| Live Launch Radar | `GET /onchain/networks/new_pools` | Discovers newly created Solana pools (short-TTL cached) |
| Metadata & Socials | `GET /onchain/networks/solana/tokens/{address}/info` | Checks GeckoTerminal score, websites, socials, mint & freeze authorities |
| Rug / Liquidity Pull Detection | `GET /onchain/networks/solana/pools/{pool_address}/liquidity_events` | Tracks `add` vs `remove` events and USD drained from the pool |
| Whale & Insider Concentration | `GET /onchain/networks/solana/tokens/{token_address}/top_traders` | Identifies top traders, realized PnL, and buy/sell volume ratios |
| Wallet Reputation | `GET /onchain/wallets/{address}/pnl?networks=solana` | Enriches top traders with cross-token Solana PnL, win rate, and fresh-wallet detection |
| Live Trade Feed | `wss://stream.coingecko.com/v1` — `OnchainTrade` (`G2`) | Streams real-time swaps through FastAPI WebSocket proxy |
| Order Flow Pressure | `wss://stream.coingecko.com/v1` — `OnchainPoolStats` (`G5`) | Streams live rolling `5m`, `15m`, and `1h` buy/sell pressure |

---

## Run Locally (Judge Quickstart)

### Prerequisites
- Python **3.11+**
- Node.js **20+**
- A CoinGecko Analyst/Pro API key (`COINGECKO_API_KEY`)
- Optional: a Gemini API key (`GEMINI_API_KEY`) for Gemini 3.5 Flash-Lite narrative synthesis (TailGuard automatically uses its deterministic on-chain scoring engine when `GEMINI_API_KEY` is omitted)

### 1. Configure Secrets
```bash
cp backend/.env.example backend/.env
# Edit backend/.env and paste your COINGECKO_API_KEY (and optional GEMINI_API_KEY)
```

### 2. Start the Backend
```bash
cd backend
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 3. Start the Frontend (Development Mode)
In a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open **http://127.0.0.1:5173/**.

### Single-URL Production Run (Optional)
Build the frontend once and FastAPI serves both the UI and API/WebSockets from port `8000`:
```bash
cd frontend && npm install && npm run build
cd ../backend && ./venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Open **http://127.0.0.1:8000/**.

---

## Verification & Tests

Run the offline backend test suite (mocked CoinGecko & Gemini):
```bash
cd backend
./venv/bin/pytest -v
```

Run the live CoinGecko Analyst REST + WebSocket verification script (requires `COINGECKO_API_KEY` in `backend/.env`):
```bash
cd backend
./venv/bin/python scripts/test_coingecko_api.py
```

---

## Deployment (Render / Railway / Docker)

This repository includes a multi-stage [`Dockerfile`](Dockerfile) and [`render.yaml`](render.yaml) that build the frontend and run FastAPI as a single service:
1. Connect your public GitHub repo on Render (Blueprint or Docker Web Service) or Railway.
2. Add `COINGECKO_API_KEY` (and optional `GEMINI_API_KEY`) in the platform's Environment Variables dashboard.
3. Deploy — REST endpoints, WebSocket streaming (`/ws/pool/{pool_address}`), and the UI all run from your single live HTTPS URL.
