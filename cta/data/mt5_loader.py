from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from dotenv import load_dotenv

from cta.config import CACHE_DIR

try:
    import MetaTrader5 as mt5
except ImportError:  # pragma: no cover - optional at import time for unit tests
    mt5 = None  # type: ignore


TIMEFRAME_MAP = {
    "M1": "TIMEFRAME_M1",
    "M5": "TIMEFRAME_M5",
    "M15": "TIMEFRAME_M15",
    "M30": "TIMEFRAME_M30",
    "H1": "TIMEFRAME_H1",
    "H4": "TIMEFRAME_H4",
    "D1": "TIMEFRAME_D1",
}


@dataclass(frozen=True)
class SymbolSpec:
    name: str
    point: float
    digits: int
    trade_contract_size: float
    volume_min: float
    volume_step: float
    currency_profit: str
    trade_tick_size: float = 0.0
    trade_tick_value: float = 0.0


class MT5Client:
    """Thin wrapper around MetaTrader5 for research data pulls."""

    def __init__(self) -> None:
        load_dotenv()
        if mt5 is None:
            raise ImportError("MetaTrader5 is not installed")

    def connect(self) -> None:
        path = os.getenv("MT5_PATH") or None
        login = os.getenv("MT5_LOGIN")
        password = os.getenv("MT5_PASSWORD")
        server = os.getenv("MT5_SERVER")

        # Attach to a running terminal first (passing login into initialize()
        # without a valid path often returns Invalid params on Windows).
        ok = mt5.initialize(path=path) if path else mt5.initialize()
        if not ok:
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")

        if login and password and server:
            authorized = mt5.login(int(login), password=password, server=server)
            if not authorized:
                err = mt5.last_error()
                mt5.shutdown()
                raise RuntimeError(f"MT5 login failed: {err}")
        elif login:
            info = mt5.account_info()
            if info is None or int(info.login) != int(login):
                mt5.shutdown()
                raise RuntimeError(
                    f"MT5 attached account mismatch: expected {login}, "
                    f"got {None if info is None else info.login}. "
                    "Set MT5_PASSWORD and MT5_SERVER or log into the demo in the terminal."
                )

    def shutdown(self) -> None:
        mt5.shutdown()

    def __enter__(self) -> "MT5Client":
        self.connect()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.shutdown()

    def resolve_timeframe(self, timeframe: str):
        key = TIMEFRAME_MAP.get(timeframe.upper())
        if key is None:
            raise ValueError(f"Unsupported timeframe: {timeframe}")
        return getattr(mt5, key)

    def symbol_available(self, symbol: str) -> bool:
        info = mt5.symbol_info(symbol)
        if info is None:
            return False
        if not info.visible:
            return bool(mt5.symbol_select(symbol, True))
        return True

    def available_symbols(self, symbols: Iterable[str]) -> list[str]:
        out: list[str] = []
        for s in symbols:
            if self.symbol_available(s):
                out.append(s)
        return out

    def get_symbol_spec(self, symbol: str) -> SymbolSpec:
        info = mt5.symbol_info(symbol)
        if info is None:
            raise ValueError(f"Unknown symbol: {symbol}")
        tick_size = float(getattr(info, "trade_tick_size", 0.0) or 0.0)
        tick_value = float(getattr(info, "trade_tick_value", 0.0) or 0.0)
        if tick_size <= 0:
            tick_size = float(info.point) or 1e-5
        if tick_value <= 0:
            # Fallback: 1.0 account-ccy per point per lot * contract scaling later
            tick_value = float(info.trade_contract_size) * float(info.point)
        return SymbolSpec(
            name=symbol,
            point=float(info.point),
            digits=int(info.digits),
            trade_contract_size=float(info.trade_contract_size),
            volume_min=float(info.volume_min),
            volume_step=float(info.volume_step),
            currency_profit=str(info.currency_profit),
            trade_tick_size=tick_size,
            trade_tick_value=tick_value,
        )

    def copy_rates(self, symbol: str, timeframe: str, bars: int) -> pd.DataFrame:
        if not self.symbol_available(symbol):
            raise ValueError(f"Symbol unavailable: {symbol}")
        tf = self.resolve_timeframe(timeframe)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, int(bars))
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No rates for {symbol} {timeframe}: {mt5.last_error()}")
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df = df.set_index("time").sort_index()
        keep = ["open", "high", "low", "close", "tick_volume", "spread", "real_volume"]
        return df[[c for c in keep if c in df.columns]].copy()

    def account_info(self):
        info = mt5.account_info()
        if info is None:
            raise RuntimeError(f"account_info failed: {mt5.last_error()}")
        return info

    def ensure_demo(self) -> None:
        info = self.account_info()
        # ACCOUNT_TRADE_MODE_DEMO == 0
        if int(info.trade_mode) != 0:
            raise RuntimeError(
                f"Refusing to trade: account {info.login} trade_mode={info.trade_mode} "
                f"(demo required, mode 0)"
            )

    def equity(self) -> float:
        return float(self.account_info().equity)

    def spread_points(self, symbol: str) -> float:
        info = mt5.symbol_info(symbol)
        if info is None:
            raise ValueError(f"Unknown symbol: {symbol}")
        return float(info.spread)

    def positions_by_magic(self, magic: int) -> list:
        positions = mt5.positions_get()
        if positions is None:
            return []
        return [p for p in positions if int(p.magic) == int(magic)]

    def _filling_mode(self, symbol: str) -> int:
        info = mt5.symbol_info(symbol)
        if info is None:
            raise ValueError(f"Unknown symbol: {symbol}")
        filling = int(info.filling_mode)
        # Prefer IOC then FOK then RETURN
        if filling & 1:  # SYMBOL_FILLING_FOK
            return mt5.ORDER_FILLING_FOK
        if filling & 2:  # SYMBOL_FILLING_IOC
            return mt5.ORDER_FILLING_IOC
        return mt5.ORDER_FILLING_RETURN

    def order_market(
        self,
        symbol: str,
        side: str,
        volume: float,
        magic: int,
        comment: str,
        deviation: int = 30,
    ) -> dict:
        """Place a market order. side in {'buy','sell'}."""
        if not self.symbol_available(symbol):
            raise ValueError(f"Symbol unavailable: {symbol}")
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            raise RuntimeError(f"No tick for {symbol}: {mt5.last_error()}")
        order_type = mt5.ORDER_TYPE_BUY if side.lower() == "buy" else mt5.ORDER_TYPE_SELL
        price = float(tick.ask if side.lower() == "buy" else tick.bid)
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(volume),
            "type": order_type,
            "price": price,
            "deviation": int(deviation),
            "magic": int(magic),
            "comment": comment[:31],
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(symbol),
        }
        result = mt5.order_send(request)
        if result is None:
            raise RuntimeError(f"order_send None for {symbol}: {mt5.last_error()}")
        payload = {
            "retcode": int(result.retcode),
            "deal": int(result.deal),
            "order": int(result.order),
            "volume": float(result.volume),
            "price": float(result.price),
            "comment": str(result.comment),
            "request": request,
        }
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(
                f"order_send failed {symbol} {side} vol={volume}: "
                f"retcode={result.retcode} comment={result.comment}"
            )
        return payload

    def close_position(self, position, deviation: int = 30) -> dict:
        tick = mt5.symbol_info_tick(position.symbol)
        if tick is None:
            raise RuntimeError(f"No tick for {position.symbol}: {mt5.last_error()}")
        # POSITION_TYPE_BUY=0 -> close with sell
        is_buy = int(position.type) == mt5.POSITION_TYPE_BUY
        order_type = mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY
        price = float(tick.bid if is_buy else tick.ask)
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": position.symbol,
            "volume": float(position.volume),
            "type": order_type,
            "position": int(position.ticket),
            "price": price,
            "deviation": int(deviation),
            "magic": int(position.magic),
            "comment": "KFARB|close",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(position.symbol),
        }
        result = mt5.order_send(request)
        if result is None:
            raise RuntimeError(f"close None: {mt5.last_error()}")
        payload = {
            "retcode": int(result.retcode),
            "deal": int(result.deal),
            "order": int(result.order),
            "volume": float(result.volume),
            "price": float(result.price),
            "comment": str(result.comment),
            "ticket": int(position.ticket),
        }
        if result.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(
                f"close failed ticket={position.ticket}: "
                f"retcode={result.retcode} comment={result.comment}"
            )
        return payload

    def close_positions_by_magic(self, magic: int, deviation: int = 30) -> list[dict]:
        results = []
        positions = self.positions_by_magic(magic)
        for pos in positions:
            try:
                results.append(self.close_position(pos, deviation=deviation))
            except RuntimeError:
                # one retry
                results.append(self.close_position(pos, deviation=deviation))
        return results

    def net_side_for_pair(self, magic: int, y_symbol: str) -> float:
        """Infer spread side from Y-leg position under magic: +1 long Y, -1 short Y."""
        positions = self.positions_by_magic(magic)
        y_net = 0.0
        for p in positions:
            if p.symbol != y_symbol:
                continue
            sign = 1.0 if int(p.type) == mt5.POSITION_TYPE_BUY else -1.0
            y_net += sign * float(p.volume)
        if y_net > 0:
            return 1.0
        if y_net < 0:
            return -1.0
        # Flat Y but leftover X → treat as non-flat unclean state via any position
        if positions:
            # Prefer signaling non-zero so reconciler can CLOSE
            return 1.0
        return 0.0


def cache_path(symbol: str, timeframe: str, bars: int, cache_dir: Path | None = None) -> Path:
    root = cache_dir or CACHE_DIR
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{symbol}_{timeframe}_{bars}.parquet"


def load_or_fetch_bars(
    client: MT5Client,
    symbol: str,
    timeframe: str,
    bars: int,
    cache_dir: Path | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    path = cache_path(symbol, timeframe, bars, cache_dir)
    if use_cache and path.exists():
        return pd.read_parquet(path)
    df = client.copy_rates(symbol, timeframe, bars)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return df


def load_bars_map(
    client: MT5Client,
    symbols: Iterable[str],
    timeframe: str,
    bars: int,
    cache_dir: Path | None = None,
    use_cache: bool = True,
) -> tuple[dict[str, pd.DataFrame], dict[str, SymbolSpec], list[str]]:
    """Fetch full OHLCV+spread frames for available symbols."""
    available = client.available_symbols(symbols)
    specs: dict[str, SymbolSpec] = {}
    frames: dict[str, pd.DataFrame] = {}
    skipped = [s for s in symbols if s not in available]

    for symbol in available:
        df = load_or_fetch_bars(client, symbol, timeframe, bars, cache_dir, use_cache)
        if "spread" not in df.columns:
            df = df.copy()
            df["spread"] = 0.0
        frames[symbol] = df
        specs[symbol] = client.get_symbol_spec(symbol)

    if not frames:
        raise RuntimeError("No symbols available from MT5")
    return frames, specs, skipped


def load_panel(
    client: MT5Client,
    symbols: Iterable[str],
    timeframe: str,
    bars: int,
    cache_dir: Path | None = None,
    use_cache: bool = True,
) -> tuple[pd.DataFrame, dict[str, SymbolSpec], list[str]]:
    """Fetch close prices for available symbols; skip missing broker symbols."""
    frames, specs, skipped = load_bars_map(
        client, symbols, timeframe, bars, cache_dir, use_cache
    )
    closes = {s: df["close"].rename(s) for s, df in frames.items()}
    panel = align_closes(closes)
    return panel, specs, skipped


def align_pair_bars(
    y_bars: pd.DataFrame,
    x_bars: pd.DataFrame,
    y_name: str,
    x_name: str,
) -> pd.DataFrame:
    """Align two symbol bars on timestamps; prefix columns with y_/x_."""
    y = y_bars.copy()
    x = x_bars.copy()
    cols = ["open", "high", "low", "close", "spread"]
    for c in cols:
        if c not in y.columns:
            y[c] = 0.0 if c == "spread" else np.nan
        if c not in x.columns:
            x[c] = 0.0 if c == "spread" else np.nan
    y = y[cols].add_prefix("y_")
    x = x[cols].add_prefix("x_")
    out = y.join(x, how="inner").dropna(how="any")
    if out.empty:
        raise ValueError(f"No overlapping bars for {y_name}/{x_name}")
    out.attrs["y_name"] = y_name
    out.attrs["x_name"] = x_name
    return out


def load_pair_bars(
    frames: dict[str, pd.DataFrame],
    y_name: str,
    x_name: str,
) -> pd.DataFrame:
    if y_name not in frames or x_name not in frames:
        raise KeyError(f"Missing bars for pair {y_name}/{x_name}")
    return align_pair_bars(frames[y_name], frames[x_name], y_name, x_name)


def align_closes(closes: dict[str, pd.Series] | pd.DataFrame) -> pd.DataFrame:
    if isinstance(closes, pd.DataFrame):
        panel = closes.copy()
    else:
        panel = pd.concat(closes.values(), axis=1)
    panel = panel.sort_index().astype(float)
    panel = panel.dropna(how="any")
    if panel.empty:
        raise ValueError("Aligned close panel is empty")
    return panel


def synthetic_panel(
    symbols: list[str],
    n: int = 2000,
    seed: int = 42,
    freq: str = "h",
) -> pd.DataFrame:
    """Generate cointegrated synthetic prices for offline tests/demos."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2020-01-01", periods=n, freq=freq, tz="UTC")
    # Shared random walk + small stationary noise => high corr & cointegration
    factor = np.cumsum(rng.normal(0, 0.01, size=n))
    data: dict[str, np.ndarray] = {}
    for i, s in enumerate(symbols):
        beta = 1.0 + 0.15 * (i % 3)
        if "XAU" in s.upper():
            level, noise_scale = 1800.0, 0.15
        elif "XAG" in s.upper():
            level, noise_scale = 22.0, 0.02
        else:
            level, noise_scale = 1.2 + 0.05 * i, 0.0015
        noise = rng.normal(0, noise_scale, size=n)
        data[s] = level + beta * factor * max(level * 0.05, 0.05) + noise
    return pd.DataFrame(data, index=idx)
