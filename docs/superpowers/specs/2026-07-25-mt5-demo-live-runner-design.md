# MT5 Demo Live Runner Design

## Goal

Automate Kalman pairs mean-reversion on MT5 **demo** accounts: Top N pairs from research ranking, 60s polling, market orders, per-pair magic and risk.

## Decisions

- Independent `scripts/run_live.py` process (not embedded in FastAPI)
- Top N = 3 from `outputs/H1/ranking.csv`, locked at startup
- Direct demo market orders (no dry-run gate)
- Poll every 60s; recompute Kalman + z-score on latest H1 history
- Open hedge leg X first, then Y; rollback X if Y fails
- Refuse start if account is not demo
- Default: do not flatten on Ctrl+C

## Modules

- `cta/live/book.py` — load Top N + magic assignment
- `cta/live/signals.py` — fetch bars, generate target position
- `cta/live/reconcile.py` — target vs MT5 positions → actions
- `cta/live/orders.py` — market open/close + rollback
- `cta/live/risk.py` — lot sizing, spread filter, demo check
- `cta/live/runner.py` — main loop + logging
- `configs/live.yaml` — knobs

## Acceptance

1. Non-demo / MT5 init failure → refuse start
2. Unit tests cover reconcile action table
3. Demo: two-leg open/close with correct magic
4. Single-leg failure rolls back and logs `actions.jsonl`
5. Ctrl+C exits without forced flatten (default)
