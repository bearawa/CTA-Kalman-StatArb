import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type OverviewResponse } from '../api/client';
import KpiCard from '../components/KpiCard';
import DataTable from '../components/DataTable';
import { useApp } from '../context/AppContext';
import { fmtNum, fmtPct, fmtSignedPct, fmtTime, parsePair } from '../lib/format';

export default function DashboardPage() {
  const { timeframe, setSelectedPair } = useApp();
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    setError(null);
    api
      .overview(timeframe)
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, [timeframe]);

  const k = data?.kpis;

  return (
    <div className="flex flex-col gap-[16px]">
      {error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)] border-2 border-[var(--accent-red)] p-[10px]">
          {error}
        </div>
      ) : null}

      <div className="flex flex-row gap-[12px] flex-wrap">
        <KpiCard
          label="BEST SHARPE"
          value={fmtNum(k?.best_sharpe, 2)}
          valueColor="var(--accent-purple-light)"
          sub={data?.best_pair ? `Pair ${data.best_pair}` : '—'}
        />
        <KpiCard
          label="BEST RETURN"
          value={fmtSignedPct(k?.best_total_return)}
          valueColor="var(--accent-green)"
          sub={`${k?.n_pairs ?? 0} backtested pairs`}
          subColor="var(--text-secondary)"
        />
        <KpiCard
          label="MAX DRAWDOWN"
          value={fmtPct(k?.best_max_drawdown)}
          valueColor="var(--accent-red)"
          sub="Best pair DD"
          subColor="var(--text-secondary)"
        />
        <KpiCard
          label="WIN RATE"
          value={fmtPct(k?.best_win_rate)}
          valueColor="var(--accent-green)"
          sub={`${k?.total_trades ?? 0} total trades · ${k?.n_candidates ?? 0} candidates`}
        />
      </div>

      <div className="font-pixel text-[10px] text-[var(--text-dim)] flex flex-row flex-wrap gap-[16px]">
        <span>Last backtest: {fmtTime(data?.meta.last_backtest)}</span>
        <span>Source: {data?.meta.data_source ?? '—'}</span>
        <span>Symbols: {data?.meta.n_symbols ?? 0}</span>
        <span>Dir: {data?.meta.output_dir ?? '—'}</span>
      </div>

      <div className="flex flex-col gap-[8px]">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
          &gt; TOP PAIRS
        </span>
        <DataTable
          maxHeight="420px"
          rows={(data?.top_pairs ?? []) as Array<Record<string, unknown>>}
          onRowClick={(row) => {
            const pair = String(row.pair ?? '');
            setSelectedPair(pair);
            const p = parsePair(pair);
            if (p) navigate(`/diagnostics/${p.y}/${p.x}`);
          }}
          columns={[
            { key: 'pair', label: 'PAIR' },
            {
              key: 'sharpe',
              label: 'SHARPE',
              align: 'right',
              render: (r) => fmtNum(r.sharpe, 2),
            },
            {
              key: 'total_return',
              label: 'RETURN',
              align: 'right',
              render: (r) => (
                <span
                  style={{
                    color:
                      Number(r.total_return) >= 0
                        ? 'var(--accent-green)'
                        : 'var(--accent-red)',
                  }}
                >
                  {fmtSignedPct(r.total_return)}
                </span>
              ),
            },
            {
              key: 'max_drawdown',
              label: 'MAX DD',
              align: 'right',
              render: (r) => fmtPct(r.max_drawdown),
            },
            {
              key: 'n_trades',
              label: 'TRADES',
              align: 'right',
              render: (r) => fmtNum(r.n_trades, 0),
            },
            {
              key: 'win_rate',
              label: 'WIN%',
              align: 'right',
              render: (r) => fmtPct(r.win_rate),
            },
          ]}
        />
      </div>
    </div>
  );
}
