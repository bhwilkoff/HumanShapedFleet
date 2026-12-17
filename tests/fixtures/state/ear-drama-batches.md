## Batches (in order)

- [x] **B1 Quick fixes** (done 2026-11-23). (a) Apple Library foot shows two Export rows: one. (b) N8 Android's stall
  watchdog counts a slow seek as a stall (fixed on Apple and web; mirror). (c) N10 housekeeping:
  `.wrangler/` in `.gitignore`; prune merged `worktree-agent-*` branches under the worktree rule above.
  (d) SCRATCHPAD Current State brought up to date.
- [x] **B2 Worker deploy** (a8982b67, 2026-11-23). The $0.00 stack Worker changes (SCRATCHPAD "The Worker needs a deploy"),
  under the deploy rule above; then watch `wrangler tail` for a minute for errors.
- [x] **B3 Relay rules on Apple and Android** (de3cb83d; delta: apps have no cast-sheet pickup and no watch tick, quieter than web; Keep receiving takes flow untested directly). Mirror the web's receiver and sender rules (hidden or idle
