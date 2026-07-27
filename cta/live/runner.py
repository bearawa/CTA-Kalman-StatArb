from __future__ import annotations

import json
import logging
import os
import signal
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from cta.config import OUTPUT_DIR, ROOT, load_yaml
from cta.data.mt5_loader import MT5Client
from cta.live.book import LivePair, load_top_pairs
from cta.live.orders import close_spread, open_spread
from cta.live.reconcile import Action, reconcile
from cta.live.risk import plan_lots
from cta.live.signals import compute_live_signal

DEFAULT_LIVE_CFG = ROOT / "configs" / "live.yaml"


def setup_logging(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("cta.live")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = logging.FileHandler(log_dir / "live.log", encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logger.addHandler(fh)
    logger.addHandler(sh)
    return logger


class LiveRunner:
    def __init__(self, config_path: Path | str | None = None) -> None:
        self.cfg = load_yaml(config_path or DEFAULT_LIVE_CFG)
        self.out_dir = OUTPUT_DIR / "live"
        self.logger = setup_logging(self.out_dir)
        self.actions_path = self.out_dir / "actions.jsonl"
        self._stop = False
        self.pairs: list[LivePair] = []

    def request_stop(self, *_args) -> None:
        self.logger.info("Stop requested")
        self._stop = True

    def _log_action(self, payload: dict[str, Any]) -> None:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        with open(self.actions_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")

    def _write_heartbeat(self, extra: dict[str, Any] | None = None) -> None:
        hb = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "running": not self._stop,
            "pairs": [{"pair": p.key, "magic": p.magic, "rank": p.rank} for p in self.pairs],
            "poll_seconds": self.cfg.get("poll_seconds", 60),
            "pid": os.getpid(),
        }
        if extra:
            hb.update(extra)
        path = self.out_dir / "heartbeat.json"
        path.write_text(json.dumps(hb, ensure_ascii=False, indent=2), encoding="utf-8")

    def _spread_ok(self, client: MT5Client, pair: LivePair) -> bool:
        max_sp = float(self.cfg.get("max_spread_points", 50))
        sy = client.spread_points(pair.y)
        sx = client.spread_points(pair.x)
        if sy > max_sp or sx > max_sp:
            self.logger.warning(
                "%s spread too wide y=%s x=%s max=%s", pair.key, sy, sx, max_sp
            )
            return False
        return True

    def process_pair(self, client: MT5Client, pair: LivePair) -> None:
        deviation = int(self.cfg.get("deviation_points", 30))
        timeframe = str(self.cfg.get("timeframe", "H1"))
        lookback = int(self.cfg.get("lookback_bars", 800))

        if not self._spread_ok(client, pair):
            self._log_action(
                {"pair": pair.key, "magic": pair.magic, "event": "skip_spread"}
            )
            return

        sig = compute_live_signal(client, pair, timeframe, lookback)
        positions = client.positions_by_magic(pair.magic)
        current = client.net_side_for_pair(pair.magic, pair.y)
        # Orphan hedge leg (X without Y) → force flatten before new signals
        y_pos = [p for p in positions if p.symbol == pair.y]
        if positions and not y_pos:
            self.logger.warning("%s unclean book (X without Y); forcing close", pair.key)
            res = close_spread(client, pair, deviation=deviation)
            self._log_action(
                {
                    "pair": pair.key,
                    "magic": pair.magic,
                    "event": "unclean_close",
                    "ok": res.ok,
                    "error": res.error,
                    "details": res.details,
                }
            )
            return

        decision = reconcile(current, sig.target)
        self.logger.info(
            "%s z=%.3f beta=%.4f current=%.0f target=%.0f action=%s",
            pair.key,
            sig.zscore,
            sig.beta,
            decision.current,
            decision.target,
            decision.action.value,
        )

        if decision.action == Action.HOLD:
            self._log_action(
                {
                    "pair": pair.key,
                    "magic": pair.magic,
                    "event": "hold",
                    "zscore": sig.zscore,
                    "target": sig.target,
                }
            )
            return

        y_spec = client.get_symbol_spec(pair.y)
        x_spec = client.get_symbol_spec(pair.x)
        lots = plan_lots(
            equity=client.equity(),
            risk_per_trade=float(self.cfg.get("risk_per_trade", 0.01)),
            top_n=int(self.cfg.get("top_n", 3)),
            beta=sig.beta,
            y_spec=y_spec,
            x_spec=x_spec,
            spread_vol=sig.spread_vol,
            max_lots_per_leg=float(self.cfg.get("max_lots_per_leg", 5.0)),
            y_prices=sig.y_prices,
            x_prices=sig.x_prices,
            vol_window=int(sig.z_window),
        )

        if decision.action in (Action.CLOSE, Action.FLIP):
            res = close_spread(client, pair, deviation=deviation)
            self._log_action(
                {
                    "pair": pair.key,
                    "magic": pair.magic,
                    "event": "close",
                    "ok": res.ok,
                    "error": res.error,
                    "details": res.details,
                }
            )
            if not res.ok:
                self.logger.error("%s close failed: %s", pair.key, res.error)
                return

        if decision.action in (Action.OPEN, Action.FLIP):
            if lots.y_lots <= 0 or lots.x_lots <= 0:
                self.logger.warning("%s lot size zero; skip open", pair.key)
                self._log_action(
                    {
                        "pair": pair.key,
                        "magic": pair.magic,
                        "event": "skip_lots",
                        "lots": lots.__dict__,
                    }
                )
                return
            res = open_spread(client, pair, decision.target, lots, deviation=deviation)
            self._log_action(
                {
                    "pair": pair.key,
                    "magic": pair.magic,
                    "event": "open",
                    "target": decision.target,
                    "lots": lots.__dict__,
                    "ok": res.ok,
                    "error": res.error,
                    "details": res.details,
                    "zscore": sig.zscore,
                    "beta": sig.beta,
                }
            )
            if not res.ok:
                self.logger.error("%s open failed: %s", pair.key, res.error)

    def run(self) -> None:
        signal.signal(signal.SIGINT, self.request_stop)
        signal.signal(signal.SIGTERM, self.request_stop)

        self.pairs = load_top_pairs(
            self.cfg["ranking_path"],
            int(self.cfg["top_n"]),
            int(self.cfg["magic_base"]),
        )
        self.logger.info(
            "Live book locked: %s",
            [(p.key, p.magic) for p in self.pairs],
        )

        poll = float(self.cfg.get("poll_seconds", 60))
        with MT5Client() as client:
            client.ensure_demo()
            acc = client.account_info()
            self.logger.info(
                "Connected demo login=%s equity=%.2f server=%s",
                acc.login,
                acc.equity,
                acc.server,
            )
            self._write_heartbeat(
                {
                    "account_login": int(acc.login),
                    "server": str(acc.server),
                    "equity": float(acc.equity),
                }
            )
            while not self._stop:
                cycle_errors = 0
                for pair in self.pairs:
                    if self._stop:
                        break
                    try:
                        self.process_pair(client, pair)
                    except Exception as exc:  # noqa: BLE001
                        cycle_errors += 1
                        self.logger.exception("%s cycle error: %s", pair.key, exc)
                        self._log_action(
                            {
                                "pair": pair.key,
                                "magic": pair.magic,
                                "event": "error",
                                "error": str(exc),
                            }
                        )
                try:
                    acc = client.account_info()
                    self._write_heartbeat(
                        {
                            "account_login": int(acc.login),
                            "server": str(acc.server),
                            "equity": float(acc.equity),
                            "cycle_errors": cycle_errors,
                        }
                    )
                except Exception:  # noqa: BLE001
                    self._write_heartbeat({"cycle_errors": cycle_errors})
                if self._stop:
                    break
                # Sleep in small slices for responsive Ctrl+C
                end = time.time() + poll
                while time.time() < end and not self._stop:
                    time.sleep(0.5)

            if bool(self.cfg.get("flatten_on_exit", False)):
                self.logger.info("Flattening all live magics on exit")
                for pair in self.pairs:
                    res = close_spread(
                        client, pair, deviation=int(self.cfg.get("deviation_points", 30))
                    )
                    self._log_action(
                        {
                            "pair": pair.key,
                            "magic": pair.magic,
                            "event": "flatten_exit",
                            "ok": res.ok,
                            "error": res.error,
                        }
                    )

        self.logger.info("Live runner stopped")


def load_live_config(path: Path | str | None = None) -> dict:
    p = Path(path) if path else DEFAULT_LIVE_CFG
    with open(p, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
