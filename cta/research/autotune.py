from __future__ import annotations

import itertools
from concurrent.futures import ThreadPoolExecutor, as_completed
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from cta.backtest.engine import BacktestConfig
from cta.backtest.mt5_engine import run_mt5_backtest
from cta.data.mt5_loader import SymbolSpec, load_pair_bars
from cta.research.screener import PairCandidate
from cta.strategy.pairs_mean_reversion import SignalConfig


@dataclass(frozen=True)
class ParamSet:
    entry_z: float
    exit_z: float
    z_window: int
    stop_z: float
    kalman_delta: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "entry_z": float(self.entry_z),
            "exit_z": float(self.exit_z),
            "z_window": int(self.z_window),
            "stop_z": float(self.stop_z),
            "kalman_delta": float(self.kalman_delta),
        }

    def key(self) -> str:
        d = self.as_dict()
        return (
            f"ez={d['entry_z']}|xz={d['exit_z']}|zw={d['z_window']}|"
            f"sz={d['stop_z']}|kd={d['kalman_delta']}"
        )


def expand_grid(grid: dict[str, list]) -> list[ParamSet]:
    keys = ["entry_z", "exit_z", "z_window", "stop_z", "kalman_delta"]
    values = [list(grid[k]) for k in keys]
    out: list[ParamSet] = []
    for combo in itertools.product(*values):
        out.append(
            ParamSet(
                entry_z=float(combo[0]),
                exit_z=float(combo[1]),
                z_window=int(combo[2]),
                stop_z=float(combo[3]),
                kalman_delta=float(combo[4]),
            )
        )
    return out


def time_split(df: pd.DataFrame, train_frac: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    n = len(df)
    cut = max(1, min(n - 1, int(n * float(train_frac))))
    return df.iloc[:cut].copy(), df.iloc[cut:].copy()


def apply_params_to_strategy(strategy: dict, params: dict[str, Any]) -> dict:
    """Return a deep-copied strategy with signal/kalman fields overridden."""
    out = deepcopy(strategy)
    signals = out.setdefault("signals", {})
    kalman = out.setdefault("kalman", {})
    if "entry_z" in params:
        signals["entry_z"] = float(params["entry_z"])
    if "exit_z" in params:
        signals["exit_z"] = float(params["exit_z"])
    if "z_window" in params:
        signals["z_window"] = int(params["z_window"])
    if "stop_z" in params:
        signals["stop_z"] = float(params["stop_z"])
    if "kalman_delta" in params:
        kalman["delta"] = float(params["kalman_delta"])
    return out


def _signal_cfg(strategy: dict, params: ParamSet) -> SignalConfig:
    s = strategy["signals"]
    return SignalConfig(
        z_window=int(params.z_window),
        entry_z=float(params.entry_z),
        exit_z=float(params.exit_z),
        stop_z=float(params.stop_z),
        max_hold_bars=int(s.get("max_hold_bars", 120)),
    )


def _bt_cfg(strategy: dict) -> BacktestConfig:
    b = strategy["backtest"]
    return BacktestConfig(
        initial_equity=float(b.get("initial_equity", 100000)),
        risk_per_trade=float(b.get("risk_per_trade", 0.01)),
        cost_per_unit=float(b.get("cost_per_unit", 0.0)),
        commission_per_lot=float(b.get("commission_per_lot", 0.0)),
        slippage_points=float(b.get("slippage_points", 0.0)),
        use_bar_spread=bool(b.get("use_bar_spread", True)),
        max_lots_per_leg=float(b.get("max_lots_per_leg", 5.0)),
        top_n_risk_split=int(b.get("top_n_risk_split", 1)),
    )


def _passes_constraints(
    metrics: dict[str, float],
    min_trades: int,
    max_drawdown: float,
) -> bool:
    n = float(metrics.get("n_trades", 0.0) or 0.0)
    dd = float(metrics.get("max_drawdown", 0.0) or 0.0)
    return n >= float(min_trades) and dd >= float(max_drawdown)


def _run_one(
    pair_bars: pd.DataFrame,
    cand: PairCandidate,
    y_spec: SymbolSpec,
    x_spec: SymbolSpec,
    strategy: dict,
    params: ParamSet,
) -> dict[str, float]:
    k = strategy["kalman"]
    res = run_mt5_backtest(
        pair_bars,
        cand.y,
        cand.x,
        y_spec,
        x_spec,
        signal_cfg=_signal_cfg(strategy, params),
        bt_cfg=_bt_cfg(strategy),
        kalman_delta=float(params.kalman_delta),
        kalman_ve=float(k.get("ve", 1e-3)),
        kalman_p0=float(k.get("p0", 1.0)),
    )
    m = res.metrics
    return {
        "sharpe": float(m.get("sharpe", float("nan"))),
        "total_return": float(m.get("total_return", float("nan"))),
        "max_drawdown": float(m.get("max_drawdown", float("nan"))),
        "n_trades": float(m.get("n_trades", 0.0)),
        "win_rate": float(m.get("win_rate", float("nan"))),
    }


def run_autotune(
    frames: dict[str, pd.DataFrame],
    specs: dict[str, SymbolSpec],
    candidates: list[PairCandidate],
    strategy: dict,
    autotune_cfg: dict,
    out_dir: Path,
    default_spec_factory=None,
) -> dict[str, Any]:
    """
    Grid-search params on train (70%), score on test (30%).
    Global best maximizes mean train Sharpe across pairs that pass constraints.
    """
    train_frac = float(autotune_cfg.get("train_frac", 0.7))
    min_trades = int(autotune_cfg.get("min_trades", 30))
    max_dd = float(autotune_cfg.get("max_drawdown", -0.35))
    min_valid = int(autotune_cfg.get("min_valid_pairs", 1))
    grid = expand_grid(autotune_cfg["grid"])

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    pair_data: list[tuple[PairCandidate, pd.DataFrame, pd.DataFrame, SymbolSpec, SymbolSpec]] = []
    for c in candidates:
        if c.y not in frames or c.x not in frames:
            continue
        bars = load_pair_bars(frames, c.y, c.x)
        if len(bars) < 200:
            continue
        train, test = time_split(bars, train_frac)
        if len(train) < 120 or len(test) < 60:
            continue
        if default_spec_factory is None:
            y_spec = specs[c.y]
            x_spec = specs[c.x]
        else:
            y_spec = specs.get(c.y) or default_spec_factory(c.y)
            x_spec = specs.get(c.x) or default_spec_factory(c.x)
        pair_data.append((c, train, test, y_spec, x_spec))

    if not pair_data:
        raise RuntimeError("No candidate pairs with enough bars for autotune")

    trial_rows: list[dict[str, Any]] = []
    # Aggregate train scores per param key
    agg: dict[str, list[float]] = {p.key(): [] for p in grid}
    param_by_key = {p.key(): p for p in grid}

    def _train_job(args: tuple) -> dict[str, Any]:
        params, c, train, y_spec, x_spec = args
        metrics = _run_one(train, c, y_spec, x_spec, strategy, params)
        ok = _passes_constraints(metrics, min_trades, max_dd)
        return {
            "pair": c.key,
            "split": "train",
            "param_key": params.key(),
            **params.as_dict(),
            **metrics,
            "valid": ok,
        }

    jobs = [
        (params, c, train, y_spec, x_spec)
        for params in grid
        for c, train, _test, y_spec, x_spec in pair_data
    ]
    print(
        f"autotune train jobs={len(jobs)} (grid={len(grid)} pairs={len(pair_data)})",
        flush=True,
    )
    done = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(_train_job, job) for job in jobs]
        for fut in as_completed(futures):
            row = fut.result()
            trial_rows.append(row)
            if row["valid"] and pd.notna(row["sharpe"]):
                agg[row["param_key"]].append(float(row["sharpe"]))
            done += 1
            if done % 50 == 0 or done == len(jobs):
                print(f"autotune train progress {done}/{len(jobs)}", flush=True)

    # Pick global best by mean train Sharpe (among param sets with enough valid pairs)
    best_key = None
    best_mean = float("-inf")
    summary_rows = []
    for key, scores in agg.items():
        mean_s = float(sum(scores) / len(scores)) if scores else float("nan")
        summary_rows.append(
            {
                "param_key": key,
                **param_by_key[key].as_dict(),
                "n_valid_pairs": len(scores),
                "mean_train_sharpe": mean_s,
            }
        )
        if len(scores) >= min_valid and mean_s > best_mean:
            best_mean = mean_s
            best_key = key

    if best_key is None:
        # Fallback: highest mean among any with scores, else first grid point
        for key, scores in agg.items():
            if scores:
                mean_s = float(sum(scores) / len(scores))
                if mean_s > best_mean:
                    best_mean = mean_s
                    best_key = key
    if best_key is None:
        best_key = grid[0].key()

    best_params = param_by_key[best_key]
    best_dict = best_params.as_dict()

    # Per-pair: pick best train trial already computed, then score test once
    train_trials = [r for r in trial_rows if r["split"] == "train"]
    per_pair_rows: list[dict[str, Any]] = []
    for c, _train, test, y_spec, x_spec in pair_data:
        pair_trials = [
            r
            for r in train_trials
            if r["pair"] == c.key and r.get("valid") and pd.notna(r.get("sharpe"))
        ]
        if pair_trials:
            best_row = max(pair_trials, key=lambda r: float(r["sharpe"]))
            chosen = param_by_key[best_row["param_key"]]
            best_pair_sharpe = float(best_row["sharpe"])
        else:
            chosen = best_params
            best_pair_sharpe = float("nan")

        test_local = _run_one(test, c, y_spec, x_spec, strategy, chosen)
        test_global = _run_one(test, c, y_spec, x_spec, strategy, best_params)
        trial_rows.append(
            {
                "pair": c.key,
                "split": "test_local",
                "param_key": chosen.key(),
                **chosen.as_dict(),
                **test_local,
                "valid": _passes_constraints(test_local, min_trades, max_dd),
            }
        )
        trial_rows.append(
            {
                "pair": c.key,
                "split": "test_global",
                "param_key": best_params.key(),
                **best_params.as_dict(),
                **test_global,
                "valid": _passes_constraints(test_global, min_trades, max_dd),
            }
        )
        per_pair_rows.append(
            {
                "pair": c.key,
                "y": c.y,
                "x": c.x,
                "train_best_sharpe": best_pair_sharpe,
                **{f"local_{k}": v for k, v in chosen.as_dict().items()},
                "test_sharpe_local": test_local["sharpe"],
                "test_n_trades_local": test_local["n_trades"],
                "test_max_dd_local": test_local["max_drawdown"],
                "test_sharpe_global": test_global["sharpe"],
                "test_n_trades_global": test_global["n_trades"],
                "test_max_dd_global": test_global["max_drawdown"],
            }
        )

    trials_df = pd.DataFrame(trial_rows)
    per_pair_df = pd.DataFrame(per_pair_rows)
    grid_summary = pd.DataFrame(summary_rows).sort_values(
        "mean_train_sharpe", ascending=False
    )

    trials_df.to_csv(out_dir / "trials.csv", index=False)
    per_pair_df.to_csv(out_dir / "per_pair_best.csv", index=False)
    grid_summary.to_csv(out_dir / "grid_summary.csv", index=False)

    payload = {
        "best_params": best_dict,
        "mean_train_sharpe": float(best_mean) if best_mean != float("-inf") else None,
        "n_pairs": len(pair_data),
        "n_grid": len(grid),
        "constraints": {
            "min_trades": min_trades,
            "max_drawdown": max_dd,
            "train_frac": train_frac,
        },
        "mean_test_sharpe_global": float(per_pair_df["test_sharpe_global"].mean())
        if not per_pair_df.empty
        else None,
    }
    with open(out_dir / "best_params.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(payload, f, sort_keys=False)

    return payload


def load_best_params(path: Path | str) -> dict[str, Any] | None:
    p = Path(path)
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if isinstance(data, dict) and "best_params" in data:
        return data
    if isinstance(data, dict) and "entry_z" in data:
        return {"best_params": data}
    return None
