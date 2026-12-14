import { useEffect, useState } from 'react'
import { ExternalLink } from 'lucide-react'
import { buildPoolWsUrl } from '../lib/api'
import {
  formatClockTime,
  formatPrice,
  formatSignedUsd,
  formatUsd,
  shortenAddress,
} from '../lib/format'
import type {
  LivePoolStatsEvent,
  LiveTradeEvent,
  PoolWsEvent,
  RadarPool,
  WindowStats,
} from '../types/api'

interface LiveTapeProps {
  poolAddress: string | null
  poolOverview: RadarPool | null
}

type StreamState = 'idle' | 'connecting' | 'live' | 'error'

const MAX_TRADES = 45

function PressureRow({
  label,
  stats,
}: {
  label: string
  stats: WindowStats | undefined
}) {
  const buyPct = stats ? stats.buy_pressure_pct : 50
  const sellPct = Math.max(0, Math.round((100 - buyPct) * 10) / 10)

  return (
    <div className="bg-bg rounded-sm p-3 space-y-2">
      <div className="flex items-baseline justify-between gap-2 text-xs">
        <span className="font-medium text-ink">{label}</span>
        {stats ? (
          <span className="tabular flex items-center gap-2">
            <span className="text-safe">{buyPct.toFixed(0)}% buy</span>
            <span className="text-danger">{sellPct.toFixed(0)}% sell</span>
          </span>
        ) : (
          <span className="text-ink-muted">Waiting for swap</span>
        )}
      </div>

      <div className="h-1.5 w-full rounded-xs bg-surface-raised flex overflow-hidden">
        {stats && (
          <>
            <div className="h-full bg-safe" style={{ width: `${buyPct}%` }} />
            <div className="h-full bg-danger" style={{ width: `${100 - buyPct}%` }} />
          </>
        )}
      </div>

      {stats && (
        <div className="flex items-center justify-between text-xs tabular text-ink-muted">
          <span>
            {stats.buys} buys, {stats.sells} sells
          </span>
          <span className={stats.net_volume_usd >= 0 ? 'text-safe' : 'text-danger'}>
            {formatSignedUsd(stats.net_volume_usd)} net
          </span>
        </div>
      )}
    </div>
  )
}

export function LiveTape({ poolAddress, poolOverview }: LiveTapeProps) {
  const [streamState, setStreamState] = useState<StreamState>('idle')
  const [statusNote, setStatusNote] = useState<string | null>(null)
  const [trades, setTrades] = useState<LiveTradeEvent[]>([])
  const [poolStats, setPoolStats] = useState<LivePoolStatsEvent['windows']>({})

  useEffect(() => {
    setTrades([])
    setPoolStats({})
    setStatusNote(null)

    if (!poolAddress) {
      setStreamState('idle')
      return
    }

    setStreamState('connecting')
    const ws = new WebSocket(buildPoolWsUrl(poolAddress))

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data) as PoolWsEvent
        if (msg.type === 'status') {
          if (msg.state === 'subscribed') {
            setStreamState('live')
            setStatusNote(null)
          }
        } else if (msg.type === 'trade') {
          setStreamState('live')
          setTrades((prev) => [msg, ...prev].slice(0, MAX_TRADES))
        } else if (msg.type === 'pool_stats') {
          setStreamState('live')
          setPoolStats(msg.windows)
        } else if (msg.type === 'error') {
          setStreamState('error')
          setStatusNote(msg.detail)
        }
      } catch {
        // ignore malformed frame
      }
    }

    ws.onerror = () => {
      setStreamState('error')
      setStatusNote('WebSocket connection interrupted')
    }

    ws.onclose = () => {
      setStreamState((prev) => (prev === 'error' ? 'error' : 'idle'))
    }

    return () => {
      ws.close()
    }
  }, [poolAddress])

  const fallbackWindow = (
    buys: number | null | undefined,
    sells: number | null | undefined,
    vol: number | null | undefined,
  ): WindowStats | undefined => {
    if (buys === null || buys === undefined || sells === null || sells === undefined) {
      return undefined
    }
    const total = buys + sells
    const buyPct = total > 0 ? Math.round((buys / total) * 1000) / 10 : 50
    return {
      buys,
      sells,
      buyers: 0,
      sellers: 0,
      buy_volume_usd: vol ? Math.round(vol * (buyPct / 100)) : 0,
      sell_volume_usd: vol ? Math.round(vol * (1 - buyPct / 100)) : 0,
      net_volume_usd: 0,
      buy_pressure_pct: buyPct,
    }
  }

  const m5 =
    poolStats.m5 ??
    fallbackWindow(poolOverview?.buys_m5, poolOverview?.sells_m5, poolOverview?.volume_m5_usd)
  const m15 = poolStats.m15
  const h1 =
    poolStats.h1 ??
    fallbackWindow(poolOverview?.buys_h1, poolOverview?.sells_h1, poolOverview?.volume_h1_usd)

  const stateBadge =
    streamState === 'live'
      ? { label: 'Live', cls: 'bg-safe-tint text-safe' }
      : streamState === 'connecting'
        ? { label: 'Connecting', cls: 'bg-caution-tint text-caution' }
        : streamState === 'error'
          ? { label: 'Offline', cls: 'bg-danger-tint text-danger' }
          : { label: 'Idle', cls: 'bg-bg text-ink-muted' }

  return (
    <aside
      aria-label="Live trades and buy sell pressure"
      className="w-full xl:w-[340px] shrink-0 bg-surface rounded-sm flex flex-col min-h-0"
    >
      {/* Header */}
      <div className="p-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-ink leading-snug">
            Live tape
          </h2>
          <p className="text-xs text-ink-muted tabular mt-0.5">
            {poolAddress ? shortenAddress(poolAddress, 6, 6) : 'No pool selected'}
          </p>
        </div>

        <span
          className={`px-2.5 py-1 rounded-sm text-xs font-medium shrink-0 ${stateBadge.cls}`}
        >
          {stateBadge.label}
        </span>
      </div>

      {/* G5 Rolling Pressure Meters */}
      <div className="px-4 pb-4 space-y-2">
        <div className="flex items-baseline justify-between text-xs text-ink-muted">
          <h3 className="font-medium text-ink">Order flow pressure</h3>
          <span className="tabular">G5 stream</span>
        </div>
        <PressureRow label="5 min" stats={m5} />
        <PressureRow label="15 min" stats={m15} />
        <PressureRow label="1 hour" stats={h1} />
      </div>

      {/* G2 Live Trade Ledger */}
      <div className="flex-1 flex flex-col min-h-[260px] xl:min-h-0 px-4 pb-4">
        <div className="flex items-baseline justify-between text-xs text-ink-muted mb-2">
          <h3 className="font-medium text-ink">Recent trades</h3>
          <span className="tabular">{trades.length} logged</span>
        </div>

        <div className="flex-1 overflow-y-auto rounded-sm bg-bg">
          {statusNote && (
            <p className="p-3 text-xs text-danger">{statusNote}</p>
          )}

          {!statusNote && trades.length === 0 && (
            <p className="p-4 text-sm text-ink-muted">
              {poolAddress
                ? 'Listening on CoinGecko WebSocket for the next swap on this pool…'
                : 'Select a pool to watch real-time buys and sells.'}
            </p>
          )}

          {trades.length > 0 && (
            <table className="w-full text-left border-collapse">
              <thead className="sticky top-0 bg-bg">
                <tr className="border-b border-line text-xs text-ink-muted">
                  <th className="py-2 pl-3 pr-2 font-medium">Side</th>
                  <th className="py-2 px-2 font-medium text-right">USD</th>
                  <th className="py-2 px-2 font-medium text-right">Price</th>
                  <th className="py-2 pl-2 pr-3 font-medium text-right">Time</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-xs tabular">
                {trades.map((trade, idx) => {
                  const isBuy = trade.side === 'buy'
                  const key = `${trade.tx_hash || 'tx'}-${trade.timestamp_ms || idx}-${idx}`
                  return (
                    <tr
                      key={key}
                      className={`hover:bg-surface-raised ${
                        idx === 0 ? (isBuy ? 'animate-trade-buy' : 'animate-trade-sell') : ''
                      }`}
                    >
                      <td
                        className={`py-2.5 pl-3 pr-2 font-medium ${
                          isBuy ? 'text-safe' : 'text-danger'
                        }`}
                      >
                        {isBuy ? 'Buy' : 'Sell'}
                      </td>
                      <td className="py-2.5 px-2 text-right text-ink">
                        {formatUsd(trade.volume_usd)}
                      </td>
                      <td className="py-2.5 px-2 text-right text-ink-muted">
                        {formatPrice(trade.price_usd)}
                      </td>
                      <td className="py-2.5 pl-2 pr-3 text-right text-ink-muted">
                        <span className="inline-flex items-center justify-end gap-1">
                          <span>{formatClockTime(trade.timestamp).slice(3)}</span>
                          {trade.tx_hash && (
                            <a
                              href={`https://solscan.io/tx/${trade.tx_hash}`}
                              target="_blank"
                              rel="noreferrer"
                              aria-label="Open swap on Solscan"
                              className="text-ink-muted hover:text-accent p-0.5"
                            >
                              <ExternalLink className="w-3 h-3" aria-hidden="true" />
                            </a>
                          )}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </aside>
  )
}
