import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api, type PairDetailResponse } from '../api/client';
import DataTable from '../components/DataTable';
import TimeSeriesChart from '../components/TimeSeriesChart';
import { useApp } from '../context/AppContext';
import { fmtNum, fmtPct, fmtSignedPct, parsePair } from '../lib/format';

export default function DiagnosticsPage() {
  const { y: yParam, x: xParam } = useParams();
  const { timeframe, selectedPair, setSelectedPair } = useApp();
  const [overviewPairs, setOverviewPairs] = useState<string[]>([]);
  const [data, setData] = useState<PairDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  const y = yParam;
  const x = xParam;

  useEffect(() => {
    api.pairs(timeframe).then((r) => {
      const pairs = (r.pairs ?? [])
        .map((p) => String(p.pair))
        .filter(Boolean);
      setOverviewPairs(pairs);
      if (!y && !x) {
        const pick = selectedPair || pairs[0];
        const parsed = pick ? parsePair(pick) : null;
        if (parsed) {
          setSelectedPair(pick!);
          navigate(`/diagnostics/${parsed.y}/${parsed.x}`, { replace: true });
        }
      }
    });
  }, [timeframe]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!y || !x) return;
    setError(null);
    setSelectedPair(`${y}/${x}`);
    api
      .pairDetail(y, x, timeframe)
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, [y, x, timeframe, setSelectedPair]);

  const latest = data?.latest;
  const th = data?.thresholds;
  const eqKey =
    data?.charts.equity && 'equity' in data.charts.equity
      ? 'equity'
      : data?.charts.equity
        ? Object.keys(data.charts.equity).find((k) => k !== 'time')
        : undefined;

  return (
    <div className="flex flex-col gap-[12px]">
      <div className="flex flex-row items-center justify-between gap-[12px] flex-wrap">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
          &gt; PAIR DIAGNOSTICS
        </span>
        <select
          className="font-pixel text-[11px] bg-[var(--bg-card)] border-2 border-[var(--border-default)] px-[8px] py-[4px]"
          value={y && x ? `${y}/${x}` : ''}
          onChange={(e) => {
            const p = parsePair(e.target.value);
            if (p) navigate(`/diagnostics/${p.y}/${p.x}`);
          }}
        >
          {overviewPairs.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
      </div>

      {error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)]">{error}</div>
      ) : null}

      {data ? (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-[10px]">
            <Metric label="SHARPE" value={fmtNum(data.metrics.sharpe, 2)} />
            <Metric label="RETURN" value={fmtSignedPct(data.metrics.total_return)} green />
            <Metric label="MAX DD" value={fmtPct(data.metrics.max_drawdown)} red />
            <Metric label="TRADES" value={fmtNum(data.metrics.n_trades, 0)} />
          </div>

          <div className="flex flex-row gap-[12px] flex-wrap md:flex-nowrap">
            <div className="flex-1 min-w-0 flex flex-col gap-[10px]">
              <TimeSeriesChart
                title="> PRICES (Y / X)"
                times={data.charts.prices.time}
                series={[
                  { name: data.y, data: data.charts.prices.y ?? [], color: '#A78BFA' },
                  {
                    name: data.x,
                    data: data.charts.prices.x ?? [],
                    color: '#22C55E',
                    yAxisIndex: 1,
                  },
                ]}
              />
              <TimeSeriesChart
                title="> KALMAN STATE (β / α)"
                times={data.charts.kalman.time}
                series={[
                  { name: 'beta', data: data.charts.kalman.beta ?? [], color: '#22C55E' },
                  {
                    name: 'alpha',
                    data: data.charts.kalman.alpha ?? [],
                    color: '#A78BFA',
                    yAxisIndex: 1,
                  },
                ]}
              />
              <TimeSeriesChart
                title="> Z-SCORE"
                times={data.charts.spread.time}
                series={[
                  {
                    name: 'zscore',
                    data: data.charts.spread.zscore ?? [],
                    color: '#C45C26',
                  },
                ]}
                markLines={[
                  { yAxis: th?.entry_z ?? 2, name: '+entry', color: '#EF4444' },
                  { yAxis: -(th?.entry_z ?? 2), name: '-entry', color: '#EF4444' },
                  { yAxis: th?.exit_z ?? 0.5, name: '+exit', color: '#22C55E' },
                  { yAxis: -(th?.exit_z ?? 0.5), name: '-exit', color: '#22C55E' },
                  { yAxis: th?.stop_z ?? 4, name: '+stop', color: '#64748B' },
                  { yAxis: -(th?.stop_z ?? 4), name: '-stop', color: '#64748B' },
                ]}
              />
              <TimeSeriesChart
                title="> EQUITY"
                times={data.charts.equity.time}
                series={[
                  {
                    name: 'equity',
                    data: (eqKey ? (data.charts.equity[eqKey] as (number | null)[]) : []) ?? [],
                    color: '#0D47A1',
                  },
                ]}
              />
            </div>

            <div className="w-full md:w-[260px] shrink-0 flex flex-col gap-[10px]">
              <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[12px] flex flex-col gap-[8px]">
                <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
                  &gt; LATEST SIGNAL
                </span>
                <Row k="Side" v={latest?.side ?? '—'} />
                <Row k="Z" v={fmtNum(latest?.zscore, 3)} />
                <Row k="Pos" v={fmtNum(latest?.position, 0)} />
                <Row k="β" v={fmtNum(latest?.beta, 4)} />
                <Row k="α" v={fmtNum(latest?.alpha, 4)} />
                <Row k="Spread" v={fmtNum(latest?.spread, 6)} />
                <Row k="Time" v={latest?.time?.slice(0, 19) ?? '—'} />
              </div>
              <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[12px] flex flex-col gap-[6px]">
                <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
                  &gt; THRESHOLDS
                </span>
                <Row k="entry_z" v={fmtNum(th?.entry_z, 2)} />
                <Row k="exit_z" v={fmtNum(th?.exit_z, 2)} />
                <Row k="stop_z" v={fmtNum(th?.stop_z, 2)} />
                <Row k="z_window" v={fmtNum(th?.z_window, 0)} />
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-[8px]">
            <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
              &gt; TRADES ({data.n_trades})
            </span>
            <DataTable
              maxHeight="280px"
              rows={data.trades as Array<Record<string, unknown>>}
              columns={[
                {
                  key: 'entry_time',
                  label: 'ENTRY',
                  render: (r) => String(r.entry_time ?? '').slice(0, 19),
                },
                {
                  key: 'exit_time',
                  label: 'EXIT',
                  render: (r) => String(r.exit_time ?? '').slice(0, 19),
                },
                {
                  key: 'side',
                  label: 'SIDE',
                  render: (r) => {
                    const s = Number(r.side);
                    const label = s > 0 ? 'LONG' : s < 0 ? 'SHORT' : 'FLAT';
                    const color =
                      s > 0 ? 'var(--accent-green)' : s < 0 ? 'var(--accent-red)' : undefined;
                    return <span style={{ color }}>{label}</span>;
                  },
                },
                {
                  key: 'y_lots',
                  label: 'Y_LOTS',
                  align: 'right',
                  render: (r) =>
                    r.y_lots != null ? fmtNum(r.y_lots, 2) : '—',
                },
                {
                  key: 'x_lots',
                  label: 'X_LOTS',
                  align: 'right',
                  render: (r) =>
                    r.x_lots != null ? fmtNum(r.x_lots, 2) : '—',
                },
                {
                  key: 'net_pnl',
                  label: 'NET_PNL',
                  align: 'right',
                  render: (r) => {
                    const n = Number(
                      r.net_pnl != null ? r.net_pnl : r.pnl_equity_delta,
                    );
                    return (
                      <span
                        style={{
                          color: n >= 0 ? 'var(--accent-green)' : 'var(--accent-red)',
                        }}
                      >
                        {fmtNum(n, 2)}
                      </span>
                    );
                  },
                },
              ]}
            />
          </div>
        </>
      ) : !error ? (
        <div className="font-pixel text-[11px] text-[var(--text-dim)]">Loading…</div>
      ) : null}
    </div>
  );
}

function Metric({
  label,
  value,
  green,
  red,
}: {
  label: string;
  value: string;
  green?: boolean;
  red?: boolean;
}) {
  const color = green
    ? 'var(--accent-green)'
    : red
      ? 'var(--accent-red)'
      : 'var(--text-primary)';
  return (
    <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[10px]">
      <div className="font-pixel text-[9px] text-[var(--text-dim)]">{label}</div>
      <div className="font-pixel text-[18px] font-bold" style={{ color }}>
        {value}
      </div>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex flex-row justify-between gap-[8px] font-pixel text-[10px]">
      <span className="text-[var(--text-dim)]">{k}</span>
      <span className="text-[var(--text-primary)] text-right break-all">{v}</span>
    </div>
  );
}
