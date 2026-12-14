export type AuditVerdict = 'SAFE' | 'CAUTION' | 'HIGH_RISK' | 'RUG_ALERT'

export interface HealthResponse {
  status: string
  service: string
  coingecko_key_configured: boolean
  gemini_key_configured: boolean
}

export interface RadarPool {
  pool_address: string
  name: string
  dex_id: string | null
  dex_name: string | null
  base_token_address: string | null
  base_token_symbol: string | null
  base_token_name: string | null
  quote_token_address: string | null
  quote_token_symbol: string | null
  price_usd: number | null
  reserve_in_usd: number | null
  fdv_usd: number | null
  market_cap_usd: number | null
  volume_m5_usd: number | null
  volume_h1_usd: number | null
  volume_h24_usd: number | null
  price_change_m5: number | null
  price_change_h1: number | null
  price_change_h24: number | null
  buys_m5: number | null
  sells_m5: number | null
  buys_h1: number | null
  sells_h1: number | null
  pool_created_at: string | null
}

export interface RadarResponse {
  network: string
  count: number
  cached: boolean
  fetched_at: string
  pools: RadarPool[]
}

export interface TokenMetadata {
  address: string
  name: string | null
  symbol: string | null
  image_url: string | null
  description: string | null
  websites: string[]
  twitter_handle: string | null
  telegram_handle: string | null
  discord_url: string | null
  gt_score: number | null
  mint_authority: string | null
  freeze_authority: string | null
  coingecko_coin_id: string | null
}

export interface LiquidityEventItem {
  tx_hash: string | null
  kind: string | null
  block_timestamp: string | null
  volume_in_usd: number | null
  tx_from_address: string | null
}

export interface LiquidityEventsSummary {
  available: boolean
  note: string | null
  total_events: number
  add_count: number
  remove_count: number
  total_added_usd: number
  total_removed_usd: number
  events: LiquidityEventItem[]
}

export interface TopTraderItem {
  wallet_address: string
  realized_pnl_usd: number | null
  unrealized_pnl_usd: number | null
  token_balance: number | null
  total_buy_usd: number | null
  total_sell_usd: number | null
  total_buy_count: number | null
  total_sell_count: number | null
  holding_percentage: number | null
  explorer_url: string | null
}

export interface WalletReputationItem {
  wallet_address: string
  available: boolean
  realized_pnl_usd: number | null
  unrealized_pnl_usd: number | null
  total_pnl_usd: number | null
  total_tokens: number | null
  win_rate: number | null
  total_trades: number | null
  error: string | null
}

export interface SignalStatus {
  ok: boolean
  status_code: number | null
  latency_ms: number | null
  note: string | null
}

export interface TokenDossier {
  input_address: string
  resolved_as: 'pool' | 'token' | 'explicit_pair' | 'unresolved'
  pool_address: string | null
  token_address: string | null
  pool_overview: RadarPool | null
  token_info: TokenMetadata | null
  liquidity_events: LiquidityEventsSummary
  top_traders: TopTraderItem[]
  wallet_reputations: WalletReputationItem[]
  signal_statuses: Record<string, SignalStatus>
  warnings: string[]
  fetched_at: string
  cached: boolean
}

export interface AIAuditReport {
  safety_score: number
  verdict: AuditVerdict
  red_flags: string[]
  green_flags: string[]
  executive_summary: string
}

export interface RiskMetrics {
  reserve_usd: number | null
  fdv_usd: number | null
  liquidity_to_fdv_ratio: number | null
  gt_score: number | null
  has_website: boolean
  has_twitter: boolean
  has_telegram: boolean
  has_discord: boolean
  socials_count: number
  mint_authority_enabled: boolean | null
  freeze_authority_enabled: boolean | null
  liquidity_events_available: boolean
  liquidity_add_count: number
  liquidity_remove_count: number
  liquidity_added_usd: number
  liquidity_removed_usd: number
  net_liquidity_flow_usd: number
  top_trader_count: number
  top_trader_realized_pnl_usd: number | null
  top_trader_sell_to_buy_ratio: number | null
  analyzed_wallets_count: number
  profitable_wallets_count: number
  fresh_burner_wallets_count: number
}

export interface AuditResponse {
  analysis_source: 'gemini' | 'heuristic_fallback'
  model_name: string
  fallback_reason: string | null
  audit: AIAuditReport
  risk_metrics: RiskMetrics
  dossier: TokenDossier
  generated_at: string
}

export interface LiveTradeEvent {
  type: 'trade'
  channel: 'G2'
  network: string
  pool_address: string
  side: 'buy' | 'sell' | string
  price_usd: number | null
  volume_usd: number | null
  base_amount: number | null
  quote_amount: number | null
  tx_hash: string | null
  wallet_address: string | null
  block_number: number | null
  timestamp_ms: number | null
  timestamp: string
}

export interface WindowStats {
  buys: number
  sells: number
  buyers: number
  sellers: number
  buy_volume_usd: number
  sell_volume_usd: number
  net_volume_usd: number
  buy_pressure_pct: number
}

export interface LivePoolStatsEvent {
  type: 'pool_stats'
  channel: 'G5'
  network: string
  pool_address: string
  timestamp: string
  windows: Partial<Record<'m5' | 'm15' | 'm30' | 'h1' | 'h6' | 'h24', WindowStats>>
}

export type PoolWsEvent =
  | LiveTradeEvent
  | LivePoolStatsEvent
  | { type: 'status'; state: string; detail?: string; pool_address?: string }
  | { type: 'error'; detail: string }
  | { type: 'pong' }
