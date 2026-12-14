import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Search } from 'lucide-react'
import type { HealthResponse } from '../types/api'

interface TopBarProps {
  health: HealthResponse | null
  scanning: boolean
  onScanAddress: (address: string) => void
  onResetHome: () => void
}

const SOLANA_RE = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/

export function TopBar({ health, scanning, onScanAddress, onResetHome }: TopBarProps) {
  const [input, setInput] = useState('')
  const [validationError, setValidationError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const handleKey = (e: KeyboardEvent) => {
      if (
        e.key === '/' &&
        document.activeElement?.tagName !== 'INPUT' &&
        document.activeElement?.tagName !== 'TEXTAREA'
      ) {
        e.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [])

  const validateValue = (raw: string): string | null => {
    const cleaned = raw.trim()
    if (!cleaned) return null
    if (!SOLANA_RE.test(cleaned)) {
      return 'Enter a valid Solana Base58 pool or token address (32 to 44 characters).'
    }
    return null
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (scanning) return
    const cleaned = input.trim()
    if (!cleaned) {
      setValidationError('Paste a Solana pool or token address to inspect.')
      return
    }
    const err = validateValue(cleaned)
    if (err) {
      setValidationError(err)
      return
    }
    setValidationError(null)
    onScanAddress(cleaned)
  }

  return (
    <header className="shrink-0 bg-bg px-4 lg:px-6 py-3">
      <div className="max-w-[1440px] mx-auto flex flex-col md:flex-row md:items-end justify-between gap-3">
        {/* Brand Home Link */}
        <div className="flex items-center justify-between gap-4">
          <button
            type="button"
            onClick={onResetHome}
            className="min-h-[44px] flex items-center gap-3 text-left cursor-pointer active:translate-y-px rounded-sm px-1 -ml-1 hover:bg-surface"
          >
            <span
              className="w-8 h-8 rounded-sm bg-surface flex items-center justify-center shrink-0"
              aria-hidden="true"
            >
              <svg width="20" height="20" viewBox="0 0 32 32" fill="none">
                <path
                  d="M6 12V6H12M20 6H26V12M26 20V26H20M12 26H6V20"
                  stroke="currentColor"
                  className="text-accent"
                  strokeWidth="2.4"
                  strokeLinecap="square"
                />
                <rect x="13" y="13" width="6" height="6" fill="currentColor" className="text-ink" />
              </svg>
            </span>
            <span>
              <span className="block text-[1.125rem] font-semibold leading-tight tracking-tight text-ink">
                TailGuard
              </span>
              <span className="block text-xs text-ink-muted leading-tight">
                Solana pool due diligence
              </span>
            </span>
          </button>

          {/* Compact mobile status text */}
          <div className="md:hidden text-xs text-ink-muted tabular">
            {health?.coingecko_key_configured ? 'CoinGecko connected' : 'Offline'}
          </div>
        </div>

        {/* Address Scanner Form with visible label */}
        <form onSubmit={handleSubmit} noValidate className="flex-1 max-w-2xl">
          <label
            htmlFor="solana-address-input"
            className="block text-xs font-medium text-ink-muted mb-1"
          >
            Inspect a Solana pool or token address
          </label>
          <div className="flex items-stretch gap-2">
            <div className="relative flex-1 min-w-0">
              <Search
                className="w-4 h-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <input
                ref={inputRef}
                id="solana-address-input"
                name="solanaAddress"
                type="text"
                inputMode="text"
                autoComplete="off"
                spellCheck={false}
                value={input}
                aria-invalid={Boolean(validationError)}
                aria-describedby={validationError ? 'solana-address-error' : undefined}
                onChange={(e) => {
                  setInput(e.target.value)
                  if (validationError) setValidationError(null)
                }}
                onBlur={() => setValidationError(validateValue(input))}
                placeholder="e.g. 58oQChx4yWmvKdwLLZzBi4ChoCc2fqCUWBkwMihLYQo2"
                className={`w-full min-h-[44px] bg-surface border rounded-sm pl-9 pr-3 text-sm tabular text-ink placeholder:text-ink-muted ${
                  validationError ? 'border-danger' : 'border-control'
                }`}
              />
            </div>

            <button
              type="submit"
              disabled={scanning}
              className="min-h-[44px] min-w-[132px] px-4 rounded-sm bg-accent hover:bg-accent-hover disabled:opacity-60 text-accent-ink text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer active:translate-y-px shrink-0"
            >
              <span>{scanning ? 'Auditing…' : 'Audit token'}</span>
              {!scanning && <ArrowRight className="w-4 h-4" strokeWidth={2} aria-hidden="true" />}
            </button>
          </div>

          {validationError && (
            <p
              id="solana-address-error"
              role="alert"
              className="mt-1.5 text-xs text-danger"
            >
              {validationError}
            </p>
          )}
        </form>

        {/* Quiet Desktop Connection Summary */}
        <div className="hidden lg:flex items-center gap-4 shrink-0 min-h-[44px] text-xs text-ink-muted">
          <span>
            Feed:{' '}
            <strong className="font-medium text-ink">
              {health?.coingecko_key_configured ? 'CoinGecko Pro' : 'Disconnected'}
            </strong>
          </span>
          <span>
            Engine:{' '}
            <strong className="font-medium text-ink">
              {health?.gemini_key_configured ? 'Gemini AI' : 'On-chain rules'}
            </strong>
          </span>
        </div>
      </div>
    </header>
  )
}
