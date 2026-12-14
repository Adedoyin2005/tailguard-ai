# UNVIBE.md — TailGuard AI Design System & House Rules

> Adapted from *Unvibe* by Koladele Olaitan (`@publikphigor`).

## One-Line Definition of Quality
"Reads like a calm institutional Solana forensic brief where a trader can spot a liquidity pull, check top-trader reputation, and read live buy/sell flow in under ten seconds—with zero visual noise."

## Typography (Two Families, Two Weights Each)
- **Display & UI (`Radio Canada Big`, 400 & 600):** Confident, distinct sans-serif with clear voice for token titles, verdicts, and plain-English findings—avoiding Inter, Space Grotesk, Geist, and the overused serif trio.
- **Data & Addresses (`IBM Plex Mono`, 400 & 500):** Strict `tabular-nums` alignment for Base58 addresses, USD liquidity, PnL ledgers, and live trade ticks.
- **Minimum readable size:** `>= 12px` (`0.75rem`) everywhere; body copy `16px` (`1rem`), measure `<= 65ch`.

## The 11 House Rules (Applied to TailGuard AI)
1. **No pills with middots:** No `·` or `•` joined chip rows or metadata strings.
2. **No eyebrow text:** No tiny uppercase letter-spaced label above headings; headings stand on their own in sentence case.
3. **One creative highlight:** Precision forensic corner-bracket reticle framing the active Safety Score numeral—used once as the page's clear visual anchor.
4. **No thick vertical borders on random things:** No coloured left bars on cards, quotes, alerts, or list items; separate with space, surface tone, and typography.
5. **Fewer horizontal lines:** Separate sections and pool items with spacing and surface contrast; keep lines only inside tables, form fields, and ledgers.
6. **Non-banned character fonts:** `Radio Canada Big` + `IBM Plex Mono`.
7. **Cool WCAG 2.2 AA palette:** Cool deep slate-navy canvas (`#0B0F17`), lighter raised surfaces (`#121826`, `#1B2335`), cool semantic tones—zero warm/beige/amber grounds, zero raw hex in components, every pair verified >= 4.5:1 text / >= 3:1 UI controls.
8. **No gradients or glowing blobs:** Flat colour, crisp geometry, and typography do all the work.
9. **Quiet motion:** `150–300ms` eased opacity/transform only, `<= 16px` travel, no endlessly pulsing dots, full `prefers-reduced-motion: reduce` support.
10. **No decorative numbering:** No `01 / 02 / 03` chrome.
11. **Restrained primary accent (`--accent`):** Marks the primary action (`Audit token`) and focus/active anchor; the rest of the desk stays calm neutral slate.
