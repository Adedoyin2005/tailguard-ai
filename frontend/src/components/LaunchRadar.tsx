import { useMemo, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import type { RadarPool } from '../types/api'
import { cleanDexLabel, formatTimeAgo, formatUsd } from '../lib/format'

interface LaunchRadarProps {
  pools: RadarPool[]
  loading: boolean
  error: string | null
  selectedPoolAddress: string | null
  fetchedAt: string | null
  onSelectPool: (pool: RadarPool) => void
  onRefresh: () => void
}

export function LaunchRadar({
  pools,
  loading,
  error,
  selectedPoolAddress,
  fetchedAt,
  onSelectPool,
  onRefresh,
}: LaunchRadarProps) {
  const [filter, setFilter] = useState('')

  const filteredPools = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return pools
    return pools.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        (p.base_token_symbol || '').toLowerCase().includes(q) ||
        (p.dex_name || p.dex_id || '').toLowerCase().includes(q) ||
        p.pool_address.toLowerCase().includes(q),
    )
  }, [pools, filter])

  return (
    <aside
      aria-label="New Solana pools radar"
      className="w-full xl:w-[310px] shrink-0 bg-surface rounded-sm flex flex-col min-h-0"
    >
      {/* Section Header */}
      <div className="p-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink leading-snug">
            Launch radar
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">
            {pools.length} new Solana pools
            {fetchedAt ? `, updated ${formatTimeAgo(fetchedAt)} ago` : ''}
          </p>
        </div>

        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          aria-label="Refresh new Solana pools"
          className="min-w-[44px] min-h-[44px] rounded-sm border border-control bg-bg hover:bg-surface-raised text-ink text-xs font-medium flex items-center justify-center cursor-pointer active:translate-y-px disabled:opacity-50 shrink-0"
        >
          <RefreshCw className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
        </button>
      </div>

      {/* Filter Field */}
      <div className="px-4 pb-3">
        <label htmlFor="radar-filter-input" className="sr-only">
          Filter pools by ticker or DEX
        </label>
        <input
          id="radar-filter-input"
          type="search"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter ticker or DEX"
          className="w-full min-h-[44px] bg-bg border border-control rounded-sm px-3 text-sm text-ink placeholder:text-ink-muted"
        />
      </div>

      {/* Pool List separated by space & surface tone (no stray horizontal dividers) */}
      <div className="flex-1 overflow-y-auto px-2 pb-3 space-y-1">
        {error && (
          <div className="mx-2 p-3 rounded-sm bg-danger-tint text-sm text-ink">
            <p className="font-semibold text-danger">Radar feed unavailable</p>
            <p className="text-xs text-ink-muted mt-1">{error}</p>
          </div>
        )}

        {loading && pools.length === 0 && (
          <div className="space-y-1.5 px-2" aria-busy="true">
            {Array.from({ length: 7 }).map((_, i) => (
              <div key={i} className="p-3 rounded-sm bg-bg">
                <div className="h-4 w-28 bg-surface-raised rounded-sm" />
                <div className="h-3 w-36 bg-surface-raised rounded-sm mt-2 opacity-60" />
              </div>
            ))}
          </div>
        )}

        {!loading && !error && filteredPools.length === 0 && (
          <p className="px-3 py-4 text-sm text-ink-muted">
            No Solana pools match “{filter}”.
          </p>
        )}

        {filteredPools.map((pool) => {
          const isSelected = pool.pool_address === selectedPoolAddress
          const reserveLow = pool.reserve_in_usd !== null && pool.reserve_in_usd < 1000
          const buys = pool.buys_m5 ?? 0
          const sells = pool.sells_m5 ?? 0

          return (
            <button
              key={pool.pool_address}
              type="button"
              aria-current={isSelected ? 'true' : undefined}
              onClick={() => onSelectPool(pool)}
              className={`w-full min-h-[56px] text-left px-3 py-2.5 rounded-sm cursor-pointer active:translate-y-px ${
                isSelected
                  ? 'bg-surface-raised ring-1 ring-inset ring-accent'
                  : 'bg-transparent hover:bg-surface-raised'
              }`}
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm font-semibold text-ink truncate">
                  {pool.name}
                </span>
                <span
                  className={`tabular text-sm shrink-0 ${
                    reserveLow ? 'text-danger' : 'text-ink'
                  }`}
                >
                  {formatUsd(pool.reserve_in_usd)}
                </span>
              </div>

              <div className="mt-1 flex items-center justify-between gap-2 text-xs text-ink-muted">
                <span className="truncate">
                  {cleanDexLabel(pool.dex_id, pool.dex_name)}
                </span>
                <span className="flex items-center gap-2.5 shrink-0 tabular">
                  {(buys > 0 || sells > 0) && (
                    <span>
                      <span className="text-safe">{buys}B</span>{' '}
                      <span className="text-danger">{sells}S</span>
                    </span>
                  )}
                  <span>{formatTimeAgo(pool.pool_created_at)}</span>
                </span>
              </div>
            </button>
          )
        })}
      </div>
    </aside>
  )
}
