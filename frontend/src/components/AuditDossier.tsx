import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Link2,
  Lock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react'
import type { AuditResponse, AuditVerdict, WalletReputationItem } from '../types/api'
import {
  cleanDexLabel,
  formatClockTime,
  formatPrice,
  formatSignedUsd,
  formatUsd,
  shortenAddress,
} from '../lib/format'

interface AuditDossierProps {
  auditData: AuditResponse | null
  loading: boolean
  error: string | null
  activeAddress: string | null
  onRescan: () => void
  onQuickScan: (address: string) => void
}

type ForensicTab = 'liquidity' | 'traders' | 'signals'

function verdictStyle(verdict: AuditVerdict) {
  switch (verdict) {
    case 'SAFE':
      return {
        label: 'Safe',
        text: 'text-safe',
        tint: 'bg-safe-tint',
        bar: 'bg-safe',
        icon: ShieldCheck,
      }
    case 'CAUTION':
      return {
        label: 'Watch closely',
        text: 'text-caution',
        tint: 'bg-caution-tint',
        bar: 'bg-caution',
        icon: AlertTriangle,
      }
    case 'HIGH_RISK':
      return {
        label: 'High risk',
        text: 'text-danger',
        tint: 'bg-danger-tint',
        bar: 'bg-danger',
        icon: ShieldAlert,
      }
    case 'RUG_ALERT':
      return {
        label: 'Rug alert',
        text: 'text-danger',
        tint: 'bg-danger-tint',
        bar: 'bg-danger',
        icon: ShieldAlert,
      }
  }
}

function AddressAction({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)

  const handleCopy = () => {
    navigator.clipboard.writeText(value).then(() => {
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    })
  }

  return (
    <div className="inline-flex items-center gap-1 rounded-sm bg-bg px-2.5 min-h-[44px] text-xs">
      <span className="text-ink-muted">{label}</span>
      <span className="tabular text-ink">{shortenAddress(value, 5, 5)}</span>
      <button
        type="button"
        onClick={handleCopy}
        aria-label={copied ? `${label} copied` : `Copy ${label} address`}
        className="min-w-[36px] min-h-[36px] rounded-sm hover:bg-surface-raised text-ink-muted hover:text-ink flex items-center justify-center cursor-pointer active:translate-y-px"
      >
        {copied ? (
          <Check className="w-3.5 h-3.5 text-safe" strokeWidth={2} aria-hidden="true" />
        ) : (
          <Copy className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
        )}
      </button>
      <a
        href={`https://solscan.io/account/${value}`}
        target="_blank"
        rel="noreferrer"
        aria-label={`View ${label} on Solscan`}
        className="min-w-[36px] min-h-[36px] rounded-sm hover:bg-surface-raised text-ink-muted hover:text-ink flex items-center justify-center cursor-pointer"
      >
        <ExternalLink className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
      </a>
    </div>
  )
}

export function AuditDossier({
  auditData,
  loading,
  error,
  activeAddress,
  onRescan,
  onQuickScan,
}: AuditDossierProps) {
  const [activeTab, setActiveTab] = useState<ForensicTab>('liquidity')
  const [linkCopied, setLinkCopied] = useState(false)
  const [swapOverride, setSwapOverride] = useState(false)

  useEffect(() => {
    setSwapOverride(false)
    setLinkCopied(false)
  }, [auditData?.dossier.input_address, auditData?.dossier.pool_address])

  const handleCopyShareLink = () => {
    const shareTarget =
      auditData?.dossier.pool_address || auditData?.dossier.token_address || activeAddress
    if (!shareTarget) return
    const shareUrl = `${window.location.origin}/?address=${encodeURIComponent(shareTarget)}`
    navigator.clipboard.writeText(shareUrl).then(() => {
      setLinkCopied(true)
      window.setTimeout(() => setLinkCopied(false), 1800)
    })
  }

  if (loading && !auditData) {
    return (
      <main className="flex-1 min-w-0 bg-bg">
        <div className="bg-surface rounded-sm p-6 lg:p-8 space-y-6" aria-busy="true">
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-6">
            <div className="space-y-3">
              <div className="h-9 w-56 bg-surface-raised rounded-sm" />
              <div className="h-4 w-72 bg-surface-raised rounded-sm opacity-70" />
            </div>
            <div className="forensic-reticle w-36 h-24 bg-bg rounded-sm" />
          </div>

          <p className="text-sm text-ink-muted tabular">
            Checking metadata, liquidity pulls, top traders, and wallet PnL for{' '}
            {shortenAddress(activeAddress, 6, 6)}…
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {['Liquidity reserve', 'Liquidity pulled', 'GeckoTerminal score', 'Token authorities'].map(
              (label) => (
                <div key={label} className="p-4 rounded-sm bg-bg">
                  <p className="text-xs text-ink-muted">{label}</p>
                  <div className="h-6 w-24 bg-surface-raised rounded-sm mt-2" />
                </div>
              ),
            )}
          </div>
        </div>
      </main>
    )
  }

  if (error) {
    return (
      <main className="flex-1 min-w-0 bg-bg">
        <div className="bg-surface rounded-sm p-6 lg:p-8 space-y-4">
          <div className="inline-flex items-center gap-2 text-danger text-sm font-semibold">
            <ShieldAlert className="w-4 h-4" strokeWidth={2} aria-hidden="true" />
            <span>Audit interrupted</span>
          </div>
          <p className="text-base text-ink max-w-[65ch]">{error}</p>
          <p className="text-sm text-ink-muted max-w-[65ch]">
            Verify that the Solana pool or token address is active on CoinGecko, then run the scan
            again.
          </p>
          <button
            type="button"
            onClick={onRescan}
            className="min-h-[44px] px-4 rounded-sm border border-control bg-bg hover:bg-surface-raised text-sm font-medium text-ink cursor-pointer active:translate-y-px"
          >
            Run audit again
          </button>
        </div>
      </main>
    )
  }

  if (!auditData) {
    return (
      <main className="flex-1 min-w-0 bg-bg">
        <div className="bg-surface rounded-sm p-6 lg:p-10 space-y-5">
          <h1 className="text-3xl sm:text-4xl font-semibold tracking-tight text-ink leading-[1.1]">
            Inspect a newly launched Solana pool before you trade.
          </h1>
          <p className="text-base text-ink-muted max-w-[65ch]">
            Choose any pool from Launch radar or paste a Solana mint or pool address above.
            TailGuard checks liquidity removals, token authorities, top trader concentration, and
            cross-token wallet PnL in parallel.
          </p>
          <div className="pt-2 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => onQuickScan('58oQChx4yWmvKdwLLZzBi4ChoCc2fqCUWBkwMihLYQo2')}
              className="min-h-[44px] px-4 rounded-sm border border-control bg-bg hover:bg-surface-raised text-sm font-medium text-ink cursor-pointer active:translate-y-px"
            >
              Inspect SOL / USDC
            </button>
            <button
              type="button"
              onClick={() => onQuickScan('EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm')}
              className="min-h-[44px] px-4 rounded-sm border border-control bg-bg hover:bg-surface-raised text-sm font-medium text-ink cursor-pointer active:translate-y-px"
            >
              Inspect dogwifhat (WIF)
            </button>
          </div>
        </div>
      </main>
    )
  }

  const { audit, risk_metrics: metrics, dossier } = auditData
  const style = verdictStyle(audit.verdict)
  const VerdictIcon = style.icon

  const displayName =
    dossier.pool_overview?.name ||
    (dossier.token_info?.symbol ? `${dossier.token_info.symbol} / SOL` : null) ||
    dossier.token_info?.name ||
    shortenAddress(dossier.input_address, 6, 6)

  const dexLabel = dossier.pool_overview
    ? cleanDexLabel(dossier.pool_overview.dex_id, dossier.pool_overview.dex_name)
    : 'Solana'

  const priceText =
    dossier.pool_overview?.price_usd !== null && dossier.pool_overview?.price_usd !== undefined
      ? formatPrice(dossier.pool_overview.price_usd)
      : null

  const walletRepMap = new Map<string, WalletReputationItem>(
    dossier.wallet_reputations.map((w) => [w.wallet_address, w]),
  )

  const formatAuthority = (val: boolean | null) => {
    if (val === false) return { text: 'Revoked', cls: 'text-safe' }
    if (val === true) return { text: 'Active', cls: 'text-danger' }
    return { text: 'Unreported', cls: 'text-ink-muted' }
  }

  const mintAuth = formatAuthority(metrics.mint_authority_enabled)
  const freezeAuth = formatAuthority(metrics.freeze_authority_enabled)

  const WSOL_MINT = 'So11111111111111111111111111111111111111112'
  const jupiterUrl = dossier.token_address
    ? dossier.token_address === WSOL_MINT
      ? 'https://jup.ag/swap/USDC-SOL'
      : `https://jup.ag/swap/SOL-${encodeURIComponent(dossier.token_address)}`
    : null
  const isHighRisk = audit.verdict === 'HIGH_RISK' || audit.verdict === 'RUG_ALERT'

  const socialChannels = [
    { label: 'Website', present: metrics.has_website },
    { label: 'X', present: metrics.has_twitter },
    { label: 'Telegram', present: metrics.has_telegram },
    { label: 'Discord', present: metrics.has_discord },
  ]
    .filter((s) => s.present)
    .map((s) => s.label)

  return (
    <main className="flex-1 min-w-0 xl:overflow-y-auto space-y-6">
      {/* 1. Primary Visual Anchor — Token Header + Forensic Score Reticle */}
      <section className="bg-surface rounded-sm p-5 sm:p-7 space-y-6">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-6">
          <div className="min-w-0 space-y-3">
            <div>
              <h1 className="text-3xl sm:text-[2.5rem] font-semibold tracking-[-0.025em] leading-[1.08] text-ink">
                {displayName}
              </h1>
              <p className="mt-1.5 text-sm text-ink-muted">
                Traded on {dexLabel}
                {priceText ? ` at ${priceText}` : ''}
                {dossier.token_info?.name && dossier.token_info.name !== displayName
                  ? `, ${dossier.token_info.name}`
                  : ''}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {dossier.pool_address && <AddressAction label="Pool" value={dossier.pool_address} />}
              {dossier.token_address && (
                <AddressAction label="Mint" value={dossier.token_address} />
              )}
              <button
                type="button"
                onClick={onRescan}
                disabled={loading}
                className="min-h-[44px] px-3.5 rounded-sm border border-control bg-bg hover:bg-surface-raised text-xs font-medium text-ink inline-flex items-center gap-2 cursor-pointer active:translate-y-px disabled:opacity-50"
              >
                <RefreshCw className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>{loading ? 'Refreshing…' : 'Refresh audit'}</span>
              </button>
              <button
                type="button"
                onClick={handleCopyShareLink}
                className="min-h-[44px] px-3.5 rounded-sm border border-control bg-bg hover:bg-surface-raised text-xs font-medium text-ink inline-flex items-center gap-2 cursor-pointer active:translate-y-px"
              >
                {linkCopied ? (
                  <Check className="w-3.5 h-3.5 text-safe" strokeWidth={2} aria-hidden="true" />
                ) : (
                  <Link2 className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                )}
                <span>{linkCopied ? 'Link copied' : 'Copy report link'}</span>
              </button>
            </div>

            {/* Solana Execution Guard — Risk-Gated Jupiter Swap */}
            {jupiterUrl && (
              <div className="pt-1 flex flex-wrap items-center gap-3">
                {!isHighRisk || swapOverride ? (
                  <a
                    href={jupiterUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="min-h-[44px] px-4 rounded-sm border border-control bg-bg hover:bg-surface-raised text-xs font-medium text-ink inline-flex items-center gap-2 cursor-pointer"
                  >
                    <span>Trade on Jupiter</span>
                    <ExternalLink className="w-3.5 h-3.5 text-ink-muted" aria-hidden="true" />
                  </a>
                ) : (
                  <div className="flex flex-wrap items-center gap-3 rounded-sm bg-danger-tint px-3.5 py-2 text-xs">
                    <span className="inline-flex items-center gap-1.5 font-medium text-danger">
                      <Lock className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />
                      <span>Jupiter swap gated due to {style.label.toLowerCase()}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setSwapOverride(true)}
                      className="min-h-[36px] px-2.5 rounded-sm border border-control bg-bg hover:bg-surface-raised text-ink font-medium cursor-pointer"
                    >
                      Unlock link anyway
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Signature Forensic Reticle Score Anchor */}
          <div className="forensic-reticle bg-bg rounded-sm shrink-0 flex flex-row sm:flex-col items-center sm:items-end justify-between gap-3">
            <div className="flex items-baseline gap-1.5">
              <span
                className={`tabular text-5xl sm:text-[3.5rem] font-semibold leading-none tracking-tight ${style.text}`}
              >
                {String(audit.safety_score).padStart(2, '0')}
              </span>
              <span className="tabular text-sm text-ink-muted">/100</span>
            </div>

            <div
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-sm text-xs font-semibold ${style.tint} ${style.text}`}
            >
              <VerdictIcon className="w-3.5 h-3.5" strokeWidth={2} aria-hidden="true" />
              <span>{style.label}</span>
            </div>
          </div>
        </div>

        {/* Clean Segmented Safety Scale (No Middots) */}
        <div>
          <div
            className="relative h-2.5 rounded-xs bg-bg overflow-hidden"
            role="meter"
            aria-label="Safety score"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={audit.safety_score}
          >
            <div
              className={`h-full ${style.bar}`}
              style={{ width: `${Math.max(3, audit.safety_score)}%` }}
            />
            <div className="absolute inset-y-0 left-1/4 w-[2px] bg-surface" />
            <div className="absolute inset-y-0 left-1/2 w-[2px] bg-surface" />
            <div className="absolute inset-y-0 left-3/4 w-[2px] bg-surface" />
          </div>
          <div className="mt-2 grid grid-cols-4 text-xs text-ink-muted">
            <span>0 Rug alert</span>
            <span className="text-center">25 High risk</span>
            <span className="text-center">50 Watch</span>
            <span className="text-right">75 to 100 Safe</span>
          </div>
        </div>

        {/* Plain-English Executive Summary (No Thick Vertical Bar) */}
        <div className="bg-bg rounded-sm p-4 sm:p-5 space-y-2">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="text-sm font-semibold text-ink">Executive summary</h2>
            <span className="text-xs text-ink-muted">
              {auditData.analysis_source === 'gemini'
                ? `Generated by Gemini (${auditData.model_name})`
                : 'Scored by deterministic on-chain rules'}
            </span>
          </div>
          <p className="text-base leading-relaxed text-ink max-w-[65ch]">
            {audit.executive_summary}
          </p>
        </div>

        {/* Asymmetric 4-Metric Strip separated by space (no hairline grid clutter) */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="bg-bg rounded-sm p-4">
            <p className="text-xs text-ink-muted">Liquidity reserve</p>
            <p
              className={`mt-1.5 text-2xl font-semibold tabular leading-tight ${
                metrics.reserve_usd !== null && metrics.reserve_usd < 1000
                  ? 'text-danger'
                  : 'text-ink'
              }`}
            >
              {formatUsd(metrics.reserve_usd)}
            </p>
            <p className="mt-1 text-xs text-ink-muted tabular">
              FDV {formatUsd(metrics.fdv_usd)}
            </p>
          </div>

          <div className="bg-bg rounded-sm p-4">
            <p className="text-xs text-ink-muted">Liquidity pulled</p>
            <p
              className={`mt-1.5 text-2xl font-semibold tabular leading-tight ${
                metrics.liquidity_remove_count > 0 ? 'text-danger' : 'text-ink'
              }`}
            >
              {metrics.liquidity_events_available
                ? formatUsd(metrics.liquidity_removed_usd)
                : 'N/A'}
            </p>
            <p className="mt-1 text-xs text-ink-muted tabular">
              {metrics.liquidity_events_available
                ? `${metrics.liquidity_add_count} added, ${metrics.liquidity_remove_count} removed`
                : 'Unsupported DEX'}
            </p>
          </div>

          <div className="bg-bg rounded-sm p-4">
            <p className="text-xs text-ink-muted">GeckoTerminal score</p>
            <p className="mt-1.5 text-2xl font-semibold tabular leading-tight text-ink">
              {metrics.gt_score !== null ? `${metrics.gt_score.toFixed(1)}/100` : 'Pending'}
            </p>
            <p className="mt-1 text-xs text-ink-muted truncate">
              {socialChannels.length > 0 ? socialChannels.join(', ') : 'No socials listed'}
            </p>
          </div>

          <div className="bg-bg rounded-sm p-4">
            <p className="text-xs text-ink-muted">Token authorities</p>
            <div className="mt-2 space-y-1 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-muted">Mint</span>
                <span className={`font-medium ${mintAuth.cls}`}>{mintAuth.text}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-ink-muted">Freeze</span>
                <span className={`font-medium ${freezeAuth.cls}`}>{freezeAuth.text}</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 2. Red Flags & Green Flags (Clear Icon + Typography, Zero Colored Left Borders) */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-surface rounded-sm p-5 space-y-3">
          <div className="flex items-baseline justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Red flags</h2>
            <span className="tabular text-xs text-ink-muted">{audit.red_flags.length}</span>
          </div>
          <ul className="space-y-3">
            {audit.red_flags.map((flag, idx) => (
              <li key={idx} className="flex items-start gap-2.5 text-sm leading-relaxed text-ink">
                <AlertTriangle
                  className="w-4 h-4 text-danger shrink-0 mt-1"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <span>{flag}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="bg-surface rounded-sm p-5 space-y-3">
          <div className="flex items-baseline justify-between gap-2">
            <h2 className="text-base font-semibold text-ink">Green flags</h2>
            <span className="tabular text-xs text-ink-muted">{audit.green_flags.length}</span>
          </div>
          <ul className="space-y-3">
            {audit.green_flags.map((flag, idx) => (
              <li key={idx} className="flex items-start gap-2.5 text-sm leading-relaxed text-ink">
                <CheckCircle2
                  className="w-4 h-4 text-safe shrink-0 mt-1"
                  strokeWidth={1.75}
                  aria-hidden="true"
                />
                <span>{flag}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* 3. On-Chain Evidence Ledgers (Lines used strictly inside tables) */}
      <section className="bg-surface rounded-sm p-5 space-y-4">
        <div
          role="tablist"
          aria-label="On-chain evidence views"
          className="flex flex-wrap items-center gap-2"
        >
          {(
            [
              {
                id: 'liquidity',
                label: 'Liquidity events',
                count: dossier.liquidity_events.total_events,
              },
              {
                id: 'traders',
                label: 'Top traders and wallet PnL',
                count: dossier.top_traders.length,
              },
              {
                id: 'signals',
                label: 'Signal telemetry',
                count: Object.keys(dossier.signal_statuses).length,
              },
            ] as const
          ).map((tab) => {
            const isActive = activeTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => setActiveTab(tab.id)}
                className={`min-h-[44px] px-3.5 rounded-sm text-sm font-medium inline-flex items-center gap-2 cursor-pointer active:translate-y-px ${
                  isActive
                    ? 'bg-surface-raised text-ink ring-1 ring-inset ring-accent'
                    : 'bg-bg text-ink-muted hover:text-ink hover:bg-surface-raised'
                }`}
              >
                <span>{tab.label}</span>
                <span className="tabular text-xs text-ink-muted">{tab.count}</span>
              </button>
            )
          })}
        </div>

        {/* Tab 1: Liquidity Events */}
        {activeTab === 'liquidity' && (
          <div>
            {!dossier.liquidity_events.available ? (
              <p className="text-sm text-ink-muted max-w-[65ch]">
                {dossier.liquidity_events.note ||
                  'Liquidity event tracking is unavailable for this DEX.'}
              </p>
            ) : dossier.liquidity_events.events.length === 0 ? (
              <p className="text-sm text-ink-muted max-w-[65ch]">
                No liquidity add or remove events have been recorded for this pool yet.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-line text-xs text-ink-muted">
                      <th className="py-2.5 pr-3 font-medium">Action</th>
                      <th className="py-2.5 px-3 font-medium text-right">Volume (USD)</th>
                      <th className="py-2.5 px-3 font-medium">Wallet</th>
                      <th className="py-2.5 px-3 font-medium">Time (UTC)</th>
                      <th className="py-2.5 pl-3 font-medium text-right">Transaction</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line text-sm">
                    {dossier.liquidity_events.events.map((ev, idx) => {
                      const isRemove = ev.kind === 'remove'
                      return (
                        <tr key={ev.tx_hash || idx} className="hover:bg-surface-raised">
                          <td className="py-3 pr-3 font-medium">
                            <span className={isRemove ? 'text-danger' : 'text-safe'}>
                              {isRemove ? 'Removed' : 'Added'}
                            </span>
                          </td>
                          <td className="py-3 px-3 text-right tabular text-ink">
                            {formatUsd(ev.volume_in_usd)}
                          </td>
                          <td className="py-3 px-3 tabular text-ink-muted">
                            {shortenAddress(ev.tx_from_address, 5, 5)}
                          </td>
                          <td className="py-3 px-3 tabular text-ink-muted">
                            {formatClockTime(ev.block_timestamp)}
                          </td>
                          <td className="py-3 pl-3 text-right">
                            {ev.tx_hash ? (
                              <a
                                href={`https://solscan.io/tx/${ev.tx_hash}`}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 tabular text-xs text-accent hover:underline"
                              >
                                {shortenAddress(ev.tx_hash, 4, 4)}
                                <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                              </a>
                            ) : (
                              <span className="text-ink-muted">—</span>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Tab 2: Top Traders & Wallet Reputation */}
        {activeTab === 'traders' && (
          <div>
            {dossier.top_traders.length === 0 ? (
              <p className="text-sm text-ink-muted max-w-[65ch]">
                No top trader leaderboard was returned for this token. Brand-new launches and
                wrapped native tokens like WSOL often do not have a leaderboard yet.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-line text-xs text-ink-muted">
                      <th className="py-2.5 pr-3 font-medium">Wallet</th>
                      <th className="py-2.5 px-3 font-medium text-right">Bought</th>
                      <th className="py-2.5 px-3 font-medium text-right">Sold</th>
                      <th className="py-2.5 px-3 font-medium text-right">Token PnL</th>
                      <th className="py-2.5 pl-3 font-medium text-right">Solana history</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line text-sm">
                    {dossier.top_traders.slice(0, 10).map((trader) => {
                      const rep = walletRepMap.get(trader.wallet_address)
                      const isFresh =
                        rep?.available && rep.total_tokens !== null && rep.total_tokens <= 3

                      return (
                        <tr key={trader.wallet_address} className="hover:bg-surface-raised">
                          <td className="py-3 pr-3">
                            <div className="flex items-center gap-2">
                              <a
                                href={
                                  trader.explorer_url ||
                                  `https://solscan.io/account/${trader.wallet_address}`
                                }
                                target="_blank"
                                rel="noreferrer"
                                className="tabular text-ink hover:text-accent inline-flex items-center gap-1"
                              >
                                {shortenAddress(trader.wallet_address, 5, 5)}
                                <ExternalLink
                                  className="w-3.5 h-3.5 text-ink-muted"
                                  aria-hidden="true"
                                />
                              </a>
                              {isFresh && (
                                <span className="px-2 py-0.5 rounded-sm bg-caution-tint text-caution text-xs font-medium">
                                  Fresh wallet
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="py-3 px-3 text-right tabular text-ink-muted">
                            {formatUsd(trader.total_buy_usd)}
                          </td>
                          <td className="py-3 px-3 text-right tabular text-ink-muted">
                            {formatUsd(trader.total_sell_usd)}
                          </td>
                          <td
                            className={`py-3 px-3 text-right tabular font-medium ${
                              (trader.realized_pnl_usd ?? 0) >= 0 ? 'text-safe' : 'text-danger'
                            }`}
                          >
                            {formatSignedUsd(trader.realized_pnl_usd)}
                          </td>
                          <td className="py-3 pl-3 text-right tabular text-xs">
                            {rep?.available ? (
                              <div className="inline-flex flex-wrap items-center justify-end gap-2">
                                <span
                                  className={
                                    (rep.realized_pnl_usd ?? 0) >= 0 ? 'text-safe' : 'text-danger'
                                  }
                                >
                                  {formatSignedUsd(rep.realized_pnl_usd)}
                                </span>
                                {rep.total_tokens !== null && (
                                  <span className="text-ink-muted">
                                    {rep.total_tokens.toLocaleString()} tokens
                                  </span>
                                )}
                                {rep.win_rate !== null && (
                                  <span className="text-ink-muted">{rep.win_rate}% win</span>
                                )}
                              </div>
                            ) : (
                              <span className="text-ink-muted">Not fetched</span>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Tab 3: Signal Telemetry Ledger */}
        {activeTab === 'signals' && (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-line text-xs text-ink-muted">
                  <th className="py-2.5 pr-3 font-medium">Signal</th>
                  <th className="py-2.5 px-3 font-medium">Status</th>
                  <th className="py-2.5 px-3 font-medium">Details</th>
                  <th className="py-2.5 pl-3 font-medium text-right">Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line text-sm">
                {Object.entries(dossier.signal_statuses).map(([key, status]) => (
                  <tr key={key}>
                    <td className="py-2.5 pr-3 tabular text-ink">{key}</td>
                    <td className="py-2.5 px-3 text-xs font-medium">
                      <span className={status.ok ? 'text-safe' : 'text-caution'}>
                        {status.ok ? 'OK' : 'Partial'}
                        {status.status_code ? ` (${status.status_code})` : ''}
                      </span>
                    </td>
                    <td className="py-2.5 px-3 text-xs text-ink-muted">
                      {status.note || 'Received'}
                    </td>
                    <td className="py-2.5 pl-3 text-right tabular text-xs text-ink-muted">
                      {status.latency_ms !== null ? `${status.latency_ms} ms` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  )
}
