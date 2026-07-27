import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import DataTable from '../components/DataTable';
import { useApp } from '../context/AppContext';
import { fmtNum, fmtPct, fmtSignedPct, parsePair } from '../lib/format';

type SortKey = 'sharpe' | 'coint_pvalue' | 'corr' | 'max_drawdown' | 'total_return';

export default function PairsPage() {
  const { timeframe, setSelectedPair } = useApp();
  const [rows, setRows] = useState<Array<Record<string, unknown>>>([]);
  const [sortBy, setSortBy] = useState<SortKey>('sharpe');
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    setError(null);
    api
      .pairs(timeframe, sortBy)
      .then((r) => setRows(r.pairs))
      .catch((e: Error) => setError(e.message));
  }, [timeframe, sortBy]);

  const filtered = useMemo(() => {
    const q = filter.trim().toUpperCase();
    if (!q) return rows;
    return rows.filter((r) => String(r.pair ?? '').toUpperCase().includes(q));
  }, [rows, filter]);

  return (
    <div className="flex flex-col gap-[12px]">
      <div className="flex flex-row items-center justify-between gap-[12px] flex-wrap">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
          &gt; PAIR EXPLORER · screen + backtest
        </span>
        <div className="flex flex-row gap-[8px] items-center flex-wrap">
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter pair…"
            className="font-pixel text-[11px] bg-[var(--bg-card)] border-2 border-[var(--border-default)] px-[8px] py-[4px] text-[var(--text-primary)] outline-none"
          />
          <select
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortKey)}
            className="font-pixel text-[11px] bg-[var(--bg-card)] border-2 border-[var(--border-default)] px-[8px] py-[4px] text-[var(--text-primary)]"
          >
            <option value="sharpe">Sort: Sharpe</option>
            <option value="total_return">Sort: Return</option>
            <option value="max_drawdown">Sort: Max DD</option>
            <option value="coint_pvalue">Sort: Coint p</option>
            <option value="corr">Sort: Corr</option>
          </select>
        </div>
      </div>

      {error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)]">{error}</div>
      ) : null}

      <DataTable
        maxHeight="560px"
        rows={filtered}
        onRowClick={(row) => {
          const pair = String(row.pair ?? '');
          setSelectedPair(pair);
          const p = parsePair(pair);
          if (p) navigate(`/diagnostics/${p.y}/${p.x}`);
        }}
        columns={[
          { key: 'pair', label: 'PAIR' },
          {
            key: 'corr',
            label: 'CORR',
            align: 'right',
            render: (r) => fmtNum(r.corr, 3),
          },
          {
            key: 'coint_pvalue',
            label: 'COINT P',
            align: 'right',
            render: (r) => fmtNum(r.coint_pvalue, 4),
          },
          {
            key: 'hedge_ols',
            label: 'OLS β',
            align: 'right',
            render: (r) => fmtNum(r.hedge_ols, 3),
          },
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
            render: (r) => fmtSignedPct(r.total_return),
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
        ]}
      />
    </div>
  );
}
