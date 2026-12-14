import { useCallback, useEffect, useRef, useState } from 'react'
import { AuditDossier } from './components/AuditDossier'
import { LaunchRadar } from './components/LaunchRadar'
import { LiveTape } from './components/LiveTape'
import { TopBar } from './components/TopBar'
import { fetchHealth, fetchNewPools, runTokenAudit } from './lib/api'
import type { AuditResponse, HealthResponse, RadarPool } from './types/api'

type MobilePane = 'audit' | 'radar' | 'tape'

export default function App() {
  const [pathname, setPathname] = useState(() => window.location.pathname)
  const [mobilePane, setMobilePane] = useState<MobilePane>('audit')

  const [health, setHealth] = useState<HealthResponse | null>(null)

  const [pools, setPools] = useState<RadarPool[]>([])
  const [radarLoading, setRadarLoading] = useState(true)
  const [radarError, setRadarError] = useState<string | null>(null)
  const [radarFetchedAt, setRadarFetchedAt] = useState<string | null>(null)

  const [selectedPoolAddress, setSelectedPoolAddress] = useState<string | null>(null)
  const [activeAddress, setActiveAddress] = useState<string | null>(null)
  const [activePoolHint, setActivePoolHint] = useState<{
    poolAddress?: string | null
    tokenAddress?: string | null
  }>({})

  const [auditData, setAuditData] = useState<AuditResponse | null>(null)
  const [auditLoading, setAuditLoading] = useState(false)
  const [auditError, setAuditError] = useState<string | null>(null)

  const didAutoSelectRef = useRef(false)
  const initialQueryAddressRef = useRef<string | null>(
    new URLSearchParams(window.location.search).get('address')?.trim() || null,
  )

  useEffect(() => {
    const handlePop = () => setPathname(window.location.pathname)
    window.addEventListener('popstate', handlePop)
    return () => window.removeEventListener('popstate', handlePop)
  }, [])

  // Keep page title synchronized with active token (Wayfinding principle)
  useEffect(() => {
    if (pathname !== '/' && pathname !== '/index.html') {
      document.title = 'Page not found — TailGuard'
      return
    }
    const label =
      auditData?.dossier.pool_overview?.name || auditData?.dossier.token_info?.symbol
    document.title = label
      ? `${label} (${auditData?.audit.safety_score}/100) — TailGuard`
      : 'TailGuard — Solana token due diligence'
  }, [auditData, pathname])

  const performAudit = useCallback(
    async (
      address: string,
      options?: {
        poolAddress?: string | null
        tokenAddress?: string | null
        refresh?: boolean
      },
    ) => {
      setActiveAddress(address)
      setActivePoolHint({
        poolAddress: options?.poolAddress,
        tokenAddress: options?.tokenAddress,
      })
      if (options?.poolAddress) {
        setSelectedPoolAddress(options.poolAddress)
      }
      setAuditLoading(true)
      setAuditError(null)
      setMobilePane('audit')

      try {
        const result = await runTokenAudit(address, options)
        setAuditData(result)
        const canonical = result.dossier.pool_address || result.dossier.token_address || address
        if (result.dossier.pool_address) {
          setSelectedPoolAddress(result.dossier.pool_address)
        }
        const nextUrl = `/?address=${encodeURIComponent(canonical)}`
        if (window.location.pathname + window.location.search !== nextUrl) {
          window.history.replaceState({}, '', nextUrl)
        }
      } catch (err) {
        setAuditError(err instanceof Error ? err.message : 'Unable to finish token audit.')
      } finally {
        setAuditLoading(false)
      }
    },
    [],
  )

  const loadRadar = useCallback(
    async (refresh = false) => {
      setRadarLoading(true)
      setRadarError(null)
      try {
        const data = await fetchNewPools(refresh)
        setPools(data.pools)
        setRadarFetchedAt(data.fetched_at)

        if (!didAutoSelectRef.current) {
          didAutoSelectRef.current = true
          const queryAddr = initialQueryAddressRef.current
          if (queryAddr && /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(queryAddr)) {
            void performAudit(queryAddr)
          } else if (data.pools.length > 0) {
            const preferred =
              data.pools.find(
                (p) =>
                  p.base_token_address &&
                  ((p.dex_id || '').includes('pumpswap') ||
                    (p.dex_id || '').includes('meteora-damm-v2')),
              ) ?? data.pools[0]

            void performAudit(preferred.pool_address, {
              poolAddress: preferred.pool_address,
              tokenAddress: preferred.base_token_address,
            })
          }
        }
      } catch (err) {
        setRadarError(err instanceof Error ? err.message : 'Unable to load Solana pools.')
      } finally {
        setRadarLoading(false)
      }
    },
    [performAudit],
  )

  useEffect(() => {
    void fetchHealth()
      .then(setHealth)
      .catch(() => setHealth(null))
    void loadRadar(false)
  }, [loadRadar])

  const handleSelectPool = (pool: RadarPool) => {
    void performAudit(pool.pool_address, {
      poolAddress: pool.pool_address,
      tokenAddress: pool.base_token_address,
    })
  }

  const handleScanAddress = (address: string) => {
    if (pathname !== '/') {
      window.history.pushState({}, '', '/')
      setPathname('/')
    }
    setSelectedPoolAddress(null)
    void performAudit(address)
  }

  const handleRescan = () => {
    if (!activeAddress) return
    void performAudit(activeAddress, {
      ...activePoolHint,
      refresh: true,
    })
  }

  const handleResetHome = () => {
    if (pathname !== '/') {
      window.history.pushState({}, '', '/')
      setPathname('/')
    }
    setMobilePane('audit')
  }

  const isNotFound = pathname !== '/' && pathname !== '/index.html'

  const livePoolAddress = auditData?.dossier.pool_address ?? selectedPoolAddress
  const livePoolOverview =
    auditData?.dossier.pool_overview ??
    pools.find((p) => p.pool_address === livePoolAddress) ??
    null

  return (
    <div className="min-h-screen flex flex-col bg-bg text-ink">
      <TopBar
        health={health}
        scanning={auditLoading}
        onScanAddress={handleScanAddress}
        onResetHome={handleResetHome}
      />

      {isNotFound ? (
        <main className="flex-1 flex items-center justify-center px-4 py-16">
          <div className="max-w-md w-full bg-surface rounded-sm p-8 space-y-4">
            <h1 className="text-3xl font-semibold tracking-tight text-ink">
              Page not found
            </h1>
            <p className="text-base text-ink-muted">
              The route <span className="tabular text-ink">{pathname}</span> does not exist on
              TailGuard. Return to the Solana due-diligence desk to inspect a live pool.
            </p>
            <button
              type="button"
              onClick={handleResetHome}
              className="min-h-[44px] px-4 rounded-sm bg-accent hover:bg-accent-hover text-accent-ink text-sm font-semibold cursor-pointer active:translate-y-px"
            >
              Return to security desk
            </button>
          </div>
        </main>
      ) : (
        <>
          {/* Mobile & Tablet Pane Switcher (keeps 390px view crisp and zero-scroll-bloat) */}
          <nav
            aria-label="Workspace view"
            className="xl:hidden px-4 pt-2 pb-1"
          >
            <div className="max-w-[1440px] mx-auto grid grid-cols-3 gap-2">
              {(
                [
                  { id: 'audit', label: 'Audit dossier' },
                  { id: 'radar', label: `Radar (${pools.length})` },
                  { id: 'tape', label: 'Live tape' },
                ] as const
              ).map((tab) => {
                const active = mobilePane === tab.id
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-current={active ? 'page' : undefined}
                    onClick={() => setMobilePane(tab.id)}
                    className={`min-h-[44px] px-2 rounded-sm text-xs font-medium cursor-pointer active:translate-y-px ${
                      active
                        ? 'bg-surface-raised text-ink ring-1 ring-inset ring-accent'
                        : 'bg-surface text-ink-muted hover:text-ink'
                    }`}
                  >
                    {tab.label}
                  </button>
                )
              })}
            </div>
          </nav>

          {/* 3-Column Workstation (1440px max-width, separated by space & surface tone) */}
          <div className="flex-1 w-full max-w-[1440px] mx-auto px-4 lg:px-6 py-4 flex flex-col xl:flex-row gap-4 xl:h-[calc(100vh-124px)] xl:min-h-[680px]">
            <div className={mobilePane === 'radar' ? 'flex xl:flex min-h-0' : 'hidden xl:flex min-h-0'}>
              <LaunchRadar
                pools={pools}
                loading={radarLoading}
                error={radarError}
                selectedPoolAddress={selectedPoolAddress}
                fetchedAt={radarFetchedAt}
                onSelectPool={handleSelectPool}
                onRefresh={() => void loadRadar(true)}
              />
            </div>

            <div
              className={
                mobilePane === 'audit'
                  ? 'flex-1 min-w-0 flex flex-col min-h-0'
                  : 'hidden xl:flex xl:flex-1 min-w-0 flex-col min-h-0'
              }
            >
              <AuditDossier
                auditData={auditData}
                loading={auditLoading}
                error={auditError}
                activeAddress={activeAddress}
                onRescan={handleRescan}
                onQuickScan={handleScanAddress}
              />
            </div>

            <div className={mobilePane === 'tape' ? 'flex xl:flex min-h-0' : 'hidden xl:flex min-h-0'}>
              <LiveTape
                poolAddress={livePoolAddress}
                poolOverview={livePoolOverview}
              />
            </div>
          </div>
        </>
      )}

      {/* Calm, Useful Footer */}
      <footer className="shrink-0 bg-bg px-4 lg:px-6 py-3">
        <div className="max-w-[1440px] mx-auto flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs text-ink-muted">
          <p>
            TailGuard AI reads live Solana on-chain telemetry via CoinGecko Analyst API. Verify
            contract addresses before signing any transaction.
          </p>
          <p className="shrink-0">
            Built for Long Tail: A CoinGecko API Hackathon on Solana
          </p>
        </div>
      </footer>
    </div>
  )
}
