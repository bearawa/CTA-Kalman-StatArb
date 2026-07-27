from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs"
CONFIG_DIR = ROOT / "configs"

app = FastAPI(title="Kalman Stat-Arb Research API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _safe_float(v: Any) -> Any:
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return None
    if hasattr(v, "item"):
        try:
            v = v.item()
        except Exception:
            pass
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
        return None
    return v


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    if df.empty:
        return []
    out = df.where(pd.notnull(df), None).to_dict(orient="records")
    for row in out:
        for k, v in list(row.items()):
            row[k] = _safe_float(v)
    return out


def _resolve_tf_dir(timeframe: str) -> Path:
    tf = timeframe.upper()
    # Prefer top-level outputs/{TF}, then robustness/{TF}
    primary = OUTPUT_DIR / tf
    if (primary / "ranking.csv").exists():
        return primary
    robust = OUTPUT_DIR / "robustness" / tf
    if (robust / "ranking.csv").exists():
        return robust
    raise HTTPException(status_code=404, detail=f"No outputs for timeframe {tf}")


def _list_timeframes() -> list[str]:
    found: set[str] = set()
    if OUTPUT_DIR.exists():
        for p in OUTPUT_DIR.iterdir():
            if p.is_dir() and (p / "ranking.csv").exists() and p.name.lower() != "robustness":
                found.add(p.name.upper())
        rob = OUTPUT_DIR / "robustness"
        if rob.exists():
            for p in rob.iterdir():
                if p.is_dir() and (p / "ranking.csv").exists():
                    found.add(p.name.upper())
    order = ["M15", "H1", "H4", "D1"]
    ordered = [t for t in order if t in found]
    ordered.extend(sorted(found - set(ordered)))
    return ordered or ["H1"]


def _pair_dir(tf_dir: Path, y: str, x: str) -> Path:
    path = tf_dir / "pairs" / f"{y}_{x}"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Pair folder not found: {y}/{x}")
    return path


def _mtime_iso(path: Path) -> str | None:
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/timeframes")
def timeframes() -> dict[str, Any]:
    return {"timeframes": _list_timeframes()}


@app.get("/api/overview")
def overview(timeframe: str = Query("H1")) -> dict[str, Any]:
    tf_dir = _resolve_tf_dir(timeframe)
    ranking_path = tf_dir / "ranking.csv"
    ranking = pd.read_csv(ranking_path) if ranking_path.exists() else pd.DataFrame()
    cand_path = tf_dir / "candidates.csv"
    n_candidates = int(len(pd.read_csv(cand_path))) if cand_path.exists() else 0

    if ranking.empty:
        kpis = {
            "best_sharpe": None,
            "best_total_return": None,
            "best_max_drawdown": None,
            "best_win_rate": None,
            "total_trades": 0,
            "n_pairs": 0,
            "n_candidates": n_candidates,
        }
        top = []
        best_pair = None
    else:
        best = ranking.iloc[0]
        kpis = {
            "best_sharpe": _safe_float(best.get("sharpe")),
            "best_total_return": _safe_float(best.get("total_return")),
            "best_max_drawdown": _safe_float(best.get("max_drawdown")),
            "best_win_rate": _safe_float(best.get("win_rate")),
            "total_trades": int(ranking["n_trades"].fillna(0).sum()) if "n_trades" in ranking else 0,
            "n_pairs": int(len(ranking)),
            "n_candidates": n_candidates,
        }
        top = _records(ranking.head(20))
        best_pair = str(best.get("pair"))

    # Infer symbols from ranking / candidates
    symbols: set[str] = set()
    for col in ("y", "x"):
        if not ranking.empty and col in ranking.columns:
            symbols.update(ranking[col].astype(str).tolist())
    if cand_path.exists():
        c = pd.read_csv(cand_path)
        for col in ("y", "x"):
            if col in c.columns:
                symbols.update(c[col].astype(str).tolist())

    return {
        "timeframe": timeframe.upper(),
        "kpis": kpis,
        "top_pairs": top,
        "best_pair": best_pair,
        "meta": {
            "output_dir": str(tf_dir.relative_to(ROOT)),
            "last_backtest": _mtime_iso(ranking_path),
            "n_symbols": len(symbols),
            "symbols": sorted(symbols),
            "data_source": "outputs cache (MT5 or synthetic run)",
        },
    }


@app.get("/api/pairs")
def pairs(
    timeframe: str = Query("H1"),
    sort_by: str = Query("sharpe"),
    ascending: bool = Query(False),
) -> dict[str, Any]:
    tf_dir = _resolve_tf_dir(timeframe)
    ranking = (
        pd.read_csv(tf_dir / "ranking.csv")
        if (tf_dir / "ranking.csv").exists()
        else pd.DataFrame()
    )
    candidates = (
        pd.read_csv(tf_dir / "candidates.csv")
        if (tf_dir / "candidates.csv").exists()
        else pd.DataFrame()
    )

    if ranking.empty and candidates.empty:
        return {"timeframe": timeframe.upper(), "pairs": []}

    if not ranking.empty and not candidates.empty:
        merged = ranking.merge(candidates, on="pair", how="outer", suffixes=("", "_cand"))
        for col in ("y", "x"):
            cand_col = f"{col}_cand"
            if col in merged.columns and cand_col in merged.columns:
                merged[col] = merged[col].fillna(merged[cand_col])
                merged.drop(columns=[cand_col], inplace=True)
            elif cand_col in merged.columns:
                merged.rename(columns={cand_col: col}, inplace=True)
    elif not ranking.empty:
        merged = ranking.copy()
    else:
        merged = candidates.copy()

    if sort_by in merged.columns:
        merged = merged.sort_values(sort_by, ascending=ascending, na_position="last")
    return {"timeframe": timeframe.upper(), "pairs": _records(merged)}


@app.get("/api/pair/{y}/{x}")
def pair_detail(
    y: str,
    x: str,
    timeframe: str = Query("H1"),
    max_points: int = Query(800, ge=100, le=5000),
) -> dict[str, Any]:
    tf_dir = _resolve_tf_dir(timeframe)
    pdir = _pair_dir(tf_dir, y, x)

    signals = pd.read_csv(pdir / "signals.csv", index_col=0, parse_dates=True)
    equity = pd.read_csv(pdir / "equity.csv", index_col=0, parse_dates=True)
    trades = (
        pd.read_csv(pdir / "trades.csv", parse_dates=["entry_time", "exit_time"])
        if (pdir / "trades.csv").exists()
        else pd.DataFrame()
    )

    # Downsample for charts
    step = max(1, len(signals) // max_points)
    sig_ds = signals.iloc[::step].copy()
    eq_ds = equity.iloc[::step].copy() if not equity.empty else equity

    def series_payload(df: pd.DataFrame, cols: list[str]) -> dict[str, list]:
        idx = [t.isoformat() if hasattr(t, "isoformat") else str(t) for t in df.index]
        payload: dict[str, list] = {"time": idx}
        for c in cols:
            if c in df.columns:
                payload[c] = [_safe_float(v) for v in df[c].tolist()]
        return payload

    latest = signals.iloc[-1] if len(signals) else None
    latest_signal = None
    if latest is not None:
        z = _safe_float(latest.get("zscore"))
        pos = _safe_float(latest.get("position"))
        side = "FLAT"
        if pos is not None:
            if pos > 0:
                side = "LONG_SPREAD"
            elif pos < 0:
                side = "SHORT_SPREAD"
        latest_signal = {
            "zscore": z,
            "position": pos,
            "side": side,
            "beta": _safe_float(latest.get("beta")),
            "alpha": _safe_float(latest.get("alpha")),
            "spread": _safe_float(latest.get("spread")),
            "y": _safe_float(latest.get("y")),
            "x": _safe_float(latest.get("x")),
            "time": signals.index[-1].isoformat()
            if hasattr(signals.index[-1], "isoformat")
            else str(signals.index[-1]),
        }

    # Ranking row if present
    metrics = {}
    ranking_path = tf_dir / "ranking.csv"
    if ranking_path.exists():
        ranking = pd.read_csv(ranking_path)
        row = ranking[ranking["pair"] == f"{y}/{x}"]
        if not row.empty:
            metrics = {k: _safe_float(v) for k, v in row.iloc[0].to_dict().items()}

    # Load thresholds from strategy config
    strategy = {}
    strat_path = CONFIG_DIR / "strategy.yaml"
    if strat_path.exists():
        with open(strat_path, encoding="utf-8") as f:
            strategy = yaml.safe_load(f) or {}
    signals_cfg = strategy.get("signals", {})

    trade_records = _records(trades)
    for t in trade_records:
        for key in ("entry_time", "exit_time"):
            if key in t and t[key] is not None:
                t[key] = str(t[key])

    return {
        "timeframe": timeframe.upper(),
        "pair": f"{y}/{x}",
        "y": y,
        "x": x,
        "metrics": metrics,
        "thresholds": {
            "entry_z": signals_cfg.get("entry_z", 2.0),
            "exit_z": signals_cfg.get("exit_z", 0.5),
            "stop_z": signals_cfg.get("stop_z", 4.0),
            "z_window": signals_cfg.get("z_window", 60),
        },
        "latest": latest_signal,
        "charts": {
            "prices": series_payload(sig_ds, ["y", "x"]),
            "kalman": series_payload(sig_ds, ["beta", "alpha"]),
            "spread": series_payload(sig_ds, ["spread", "zscore", "position"]),
            "equity": series_payload(eq_ds, ["equity"] if "equity" in eq_ds.columns else list(eq_ds.columns)),
        },
        "trades": trade_records,
        "n_trades": len(trade_records),
        "n_signal_points": len(signals),
    }


@app.get("/api/robustness")
def robustness() -> dict[str, Any]:
    path = OUTPUT_DIR / "robustness" / "cross_timeframe_top.csv"
    if not path.exists():
        # Build from per-TF rankings if cross file missing
        rows = []
        for tf in _list_timeframes():
            try:
                tf_dir = _resolve_tf_dir(tf)
            except HTTPException:
                continue
            ranking = pd.read_csv(tf_dir / "ranking.csv")
            if ranking.empty:
                continue
            top = ranking.head(5).copy()
            top.insert(0, "timeframe", tf)
            rows.append(top)
        if not rows:
            return {"rows": [], "by_pair": [], "warnings": []}
        df = pd.concat(rows, ignore_index=True)
    else:
        df = pd.read_csv(path)

    # Pair-level cross-TF pivot for overfitting hints
    by_pair: list[dict[str, Any]] = []
    warnings: list[str] = []
    if "pair" in df.columns and "timeframe" in df.columns and "sharpe" in df.columns:
        for pair, g in df.groupby("pair"):
            sharpes = {
                str(r.timeframe): _safe_float(r.sharpe)
                for r in g.itertuples(index=False)
            }
            vals = [v for v in sharpes.values() if v is not None]
            item = {
                "pair": pair,
                "sharpes": sharpes,
                "max_sharpe": max(vals) if vals else None,
                "min_sharpe": min(vals) if vals else None,
                "n_timeframes": len(sharpes),
            }
            by_pair.append(item)
            if len(vals) >= 2 and max(vals) > 0 and min(vals) < max(vals) * 0.35:
                warnings.append(
                    f"{pair}: strong on one TF only (sharpe {min(vals):.2f}–{max(vals):.2f})"
                )

    by_pair.sort(key=lambda r: (r["max_sharpe"] is None, -(r["max_sharpe"] or 0)))
    return {
        "rows": _records(df),
        "by_pair": by_pair,
        "warnings": warnings[:20],
        "last_updated": _mtime_iso(path) if path.exists() else None,
    }


@app.get("/api/live/status")
def live_status() -> dict[str, Any]:
    """MT5 connection + demo live-runner heartbeat for the research console."""
    from cta.data.mt5_loader import MT5Client
    from cta.live.book import load_top_pairs

    live_cfg: dict[str, Any] = {}
    if live_cfg_path := (CONFIG_DIR / "live.yaml"):
        if live_cfg_path.exists():
            with open(live_cfg_path, encoding="utf-8") as f:
                live_cfg = yaml.safe_load(f) or {}
    magic_base = int(live_cfg.get("magic_base", 260725))
    top_n = int(live_cfg.get("top_n", 3))

    book: list[dict[str, Any]] = []
    book_error: str | None = None
    try:
        pairs = load_top_pairs(
            live_cfg.get("ranking_path", "outputs/H1/ranking.csv"),
            top_n,
            magic_base,
        )
        book = [
            {"pair": p.key, "y": p.y, "x": p.x, "magic": p.magic, "rank": p.rank}
            for p in pairs
        ]
    except Exception as exc:  # noqa: BLE001
        book_error = str(exc)

    heartbeat_path = OUTPUT_DIR / "live" / "heartbeat.json"
    actions_path = OUTPUT_DIR / "live" / "actions.jsonl"
    heartbeat = None
    if heartbeat_path.exists():
        try:
            heartbeat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            heartbeat = None

    from api.live_control import managed_status, _pid_alive

    managed = managed_status()
    runner_alive = bool(managed.get("managed"))
    heartbeat_age_sec = None
    if heartbeat and heartbeat.get("ts"):
        try:
            ts = datetime.fromisoformat(str(heartbeat["ts"]).replace("Z", "+00:00"))
            heartbeat_age_sec = (datetime.now(timezone.utc) - ts).total_seconds()
            poll = float(
                (heartbeat.get("poll_seconds") or live_cfg.get("poll_seconds") or 60)
            )
            hb_pid = int(heartbeat.get("pid") or 0)
            hb_fresh = heartbeat_age_sec <= max(90.0, poll * 2.5)
            hb_running = bool(heartbeat.get("running", True))
            if not runner_alive and hb_fresh and hb_running and hb_pid and _pid_alive(hb_pid):
                runner_alive = True
        except Exception:  # noqa: BLE001
            pass

    recent_actions: list[dict[str, Any]] = []
    if actions_path.exists():
        try:
            lines = actions_path.read_text(encoding="utf-8").strip().splitlines()
            for line in lines[-20:]:
                if line.strip():
                    recent_actions.append(json.loads(line))
        except Exception:  # noqa: BLE001
            recent_actions = []

    mt5_connected = False
    demo = False
    account: dict[str, Any] = {}
    positions: list[dict[str, Any]] = []
    error: str | None = None

    try:
        with MT5Client() as client:
            info = client.account_info()
            mt5_connected = True
            demo = int(info.trade_mode) == 0
            account = {
                "login": int(info.login),
                "server": str(info.server),
                "company": str(info.company),
                "name": str(info.name),
                "currency": str(info.currency),
                "balance": float(info.balance),
                "equity": float(info.equity),
                "margin": float(info.margin),
                "margin_free": float(info.margin_free),
                "profit": float(info.profit),
                "leverage": int(info.leverage),
                "trade_mode": int(info.trade_mode),
                "trade_allowed": bool(info.trade_allowed),
                "trade_expert": bool(info.trade_expert),
            }
            magics = {int(p["magic"]) for p in book} or {
                magic_base + i for i in range(top_n)
            }
            import MetaTrader5 as mt5

            all_pos = mt5.positions_get() or []
            for p in all_pos:
                magic = int(p.magic)
                if magic not in magics and not (magic_base <= magic < magic_base + 100):
                    continue
                positions.append(
                    {
                        "ticket": int(p.ticket),
                        "symbol": str(p.symbol),
                        "type": "buy" if int(p.type) == 0 else "sell",
                        "volume": float(p.volume),
                        "price_open": float(p.price_open),
                        "price_current": float(p.price_current),
                        "profit": float(p.profit),
                        "magic": magic,
                        "comment": str(p.comment),
                    }
                )
    except Exception as exc:  # noqa: BLE001
        error = str(exc)

    return {
        "mt5_connected": mt5_connected,
        "demo": demo,
        "account": account,
        "error": error,
        "book": book,
        "book_error": book_error,
        "positions": positions,
        "runner": {
            "alive": runner_alive,
            "heartbeat_age_sec": heartbeat_age_sec,
            "heartbeat": heartbeat,
            "managed": managed.get("managed", False),
            "managed_pid": managed.get("pid"),
        },
        "recent_actions": recent_actions,
        "live_config": {
            "top_n": top_n,
            "poll_seconds": live_cfg.get("poll_seconds", 60),
            "timeframe": live_cfg.get("timeframe", "H1"),
            "magic_base": magic_base,
            "max_lots_per_leg": live_cfg.get("max_lots_per_leg"),
        },
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/live/start")
def live_start() -> dict[str, Any]:
    """One-click start for the MT5 demo live runner (demo accounts only)."""
    from api.live_control import start_live_runner
    from cta.data.mt5_loader import MT5Client

    try:
        with MT5Client() as client:
            client.ensure_demo()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"MT5 demo check failed: {exc}") from exc

    result = start_live_runner()
    if not result.get("ok"):
        raise HTTPException(status_code=409, detail=result.get("error") or "start failed")
    return result


@app.post("/api/live/stop")
def live_stop() -> dict[str, Any]:
    from api.live_control import stop_live_runner

    result = stop_live_runner()
    if not result.get("ok"):
        raise HTTPException(status_code=404, detail=result.get("error") or "stop failed")
    return result


@app.get("/api/config")
def config(timeframe: str = Query("H1")) -> dict[str, Any]:
    universe_path = CONFIG_DIR / "universe.yaml"
    strategy_path = CONFIG_DIR / "strategy.yaml"
    autotune_path = CONFIG_DIR / "autotune.yaml"
    universe = {}
    strategy = {}
    autotune_cfg = {}
    if universe_path.exists():
        with open(universe_path, encoding="utf-8") as f:
            universe = yaml.safe_load(f) or {}
    if strategy_path.exists():
        with open(strategy_path, encoding="utf-8") as f:
            strategy = yaml.safe_load(f) or {}
    if autotune_path.exists():
        with open(autotune_path, encoding="utf-8") as f:
            autotune_cfg = yaml.safe_load(f) or {}

    tf = timeframe or universe.get("timeframe") or "H1"
    best_params_path = OUTPUT_DIR / str(tf) / "autotune" / "best_params.yaml"
    best_params = None
    if best_params_path.exists():
        with open(best_params_path, encoding="utf-8") as f:
            best_params = yaml.safe_load(f) or None

    bp = (best_params or {}).get("best_params") if isinstance(best_params, dict) else None
    highlights = {
        "kalman_delta": strategy.get("kalman", {}).get("delta"),
        "kalman_ve": strategy.get("kalman", {}).get("ve"),
        "z_window": strategy.get("signals", {}).get("z_window"),
        "entry_z": strategy.get("signals", {}).get("entry_z"),
        "exit_z": strategy.get("signals", {}).get("exit_z"),
        "stop_z": strategy.get("signals", {}).get("stop_z"),
        "max_hold_bars": strategy.get("signals", {}).get("max_hold_bars"),
        "cost_per_unit": strategy.get("backtest", {}).get("cost_per_unit"),
        "commission_per_lot": strategy.get("backtest", {}).get("commission_per_lot"),
        "slippage_points": strategy.get("backtest", {}).get("slippage_points"),
        "max_lots_per_leg": strategy.get("backtest", {}).get("max_lots_per_leg"),
        "timeframe": universe.get("timeframe"),
        "lookback_bars": universe.get("lookback_bars"),
        "best_entry_z": (bp or {}).get("entry_z") if bp else None,
        "best_exit_z": (bp or {}).get("exit_z") if bp else None,
        "best_z_window": (bp or {}).get("z_window") if bp else None,
        "best_stop_z": (bp or {}).get("stop_z") if bp else None,
        "best_kalman_delta": (bp or {}).get("kalman_delta") if bp else None,
    }
    return {
        "universe": universe,
        "strategy": strategy,
        "autotune": autotune_cfg,
        "best_params": best_params,
        "highlights": highlights,
    }
