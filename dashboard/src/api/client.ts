const BASE = '';

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || res.statusText);
  }
  return res.json() as Promise<T>;
}

async function post<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { method: 'POST' });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = body.detail || body.error || JSON.stringify(body);
    } catch {
      msg = await res.text();
    }
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return res.json() as Promise<T>;
}

export type OverviewResponse = {
  timeframe: string;
  kpis: {
    best_sharpe: number | null;
    best_total_return: number | null;
    best_max_drawdown: number | null;
    best_win_rate: number | null;
    total_trades: number;
    n_pairs: number;
    n_candidates: number;
  };
  top_pairs: Array<Record<string, unknown>>;
  best_pair: string | null;
  meta: {
    output_dir: string;
    last_backtest: string | null;
    n_symbols: number;
    symbols: string[];
    data_source: string;
  };
};

export type PairsResponse = {
  timeframe: string;
  pairs: Array<Record<string, unknown>>;
};

export type PairDetailResponse = {
  timeframe: string;
  pair: string;
  y: string;
  x: string;
  metrics: Record<string, unknown>;
  thresholds: {
    entry_z: number;
    exit_z: number;
    stop_z: number;
    z_window: number;
  };
  latest: {
    zscore: number | null;
    position: number | null;
    side: string;
    beta: number | null;
    alpha: number | null;
    spread: number | null;
    y: number | null;
    x: number | null;
    time: string;
  } | null;
  charts: {
    prices: { time: string[]; y?: (number | null)[]; x?: (number | null)[] };
    kalman: { time: string[]; beta?: (number | null)[]; alpha?: (number | null)[] };
    spread: {
      time: string[];
      spread?: (number | null)[];
      zscore?: (number | null)[];
      position?: (number | null)[];
    };
    equity: { time: string[]; equity?: (number | null)[]; [k: string]: unknown };
  };
  trades: Array<Record<string, unknown>>;
  n_trades: number;
  n_signal_points: number;
};

export type RobustnessResponse = {
  rows: Array<Record<string, unknown>>;
  by_pair: Array<{
    pair: string;
    sharpes: Record<string, number | null>;
    max_sharpe: number | null;
    min_sharpe: number | null;
    n_timeframes: number;
  }>;
  warnings: string[];
  last_updated: string | null;
};

export type ConfigResponse = {
  universe: Record<string, unknown>;
  strategy: Record<string, unknown>;
  autotune?: Record<string, unknown>;
  best_params?: Record<string, unknown> | null;
  highlights: Record<string, unknown>;
};

export type LiveStatusResponse = {
  mt5_connected: boolean;
  demo: boolean;
  account: {
    login: number;
    server: string;
    company: string;
    name: string;
    currency: string;
    balance: number;
    equity: number;
    margin: number;
    margin_free: number;
    profit: number;
    leverage: number;
    trade_mode: number;
    trade_allowed: boolean;
    trade_expert: boolean;
  };
  error: string | null;
  book: Array<Record<string, unknown>>;
  book_error: string | null;
  positions: Array<Record<string, unknown>>;
  runner: {
    alive: boolean;
    heartbeat_age_sec: number | null;
    managed?: boolean;
    managed_pid?: number | null;
    heartbeat: {
      ts?: string;
      pid?: number;
      poll_seconds?: number;
      equity?: number;
      server?: string;
      [k: string]: unknown;
    } | null;
  };
  recent_actions: Array<Record<string, unknown>>;
  live_config: {
    top_n: number;
    poll_seconds: number;
    timeframe: string;
    magic_base: number;
    max_lots_per_leg?: number;
  };
  checked_at: string;
};

export const api = {
  timeframes: () => get<{ timeframes: string[] }>('/api/timeframes'),
  overview: (tf: string) => get<OverviewResponse>(`/api/overview?timeframe=${tf}`),
  pairs: (tf: string, sortBy = 'sharpe') =>
    get<PairsResponse>(`/api/pairs?timeframe=${tf}&sort_by=${sortBy}`),
  pairDetail: (y: string, x: string, tf: string) =>
    get<PairDetailResponse>(`/api/pair/${y}/${x}?timeframe=${tf}`),
  robustness: () => get<RobustnessResponse>('/api/robustness'),
  config: () => get<ConfigResponse>('/api/config'),
  liveStatus: () => get<LiveStatusResponse>('/api/live/status'),
  liveStart: () => post<{ ok: boolean; pid?: number; message?: string }>('/api/live/start'),
  liveStop: () => post<{ ok: boolean; pid?: number; message?: string }>('/api/live/stop'),
};
