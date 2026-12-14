import type { AuditResponse, HealthResponse, RadarResponse } from '../types/api'

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json()
    if (typeof data?.detail === 'string') return data.detail
  } catch {
    // ignore JSON error
  }
  return `Request failed (HTTP ${res.status})`
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch('/api/health')
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function fetchNewPools(refresh = false): Promise<RadarResponse> {
  const query = new URLSearchParams({ limit: '25', pages: '2' })
  if (refresh) query.set('refresh', 'true')
  const res = await fetch(`/api/radar/new-pools?${query.toString()}`)
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export async function runTokenAudit(
  address: string,
  options?: {
    poolAddress?: string | null
    tokenAddress?: string | null
    refresh?: boolean
  },
): Promise<AuditResponse> {
  const query = new URLSearchParams({ max_wallet_pnl: '3' })
  if (options?.poolAddress) query.set('pool_address', options.poolAddress)
  if (options?.tokenAddress) query.set('token_address', options.tokenAddress)
  if (options?.refresh) query.set('refresh', 'true')

  const res = await fetch(
    `/api/audit/${encodeURIComponent(address.trim())}?${query.toString()}`,
    { method: 'POST' },
  )
  if (!res.ok) throw new Error(await parseError(res))
  return res.json()
}

export function buildPoolWsUrl(poolAddress: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/ws/pool/${encodeURIComponent(poolAddress)}`
}
