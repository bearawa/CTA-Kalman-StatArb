import { useEffect, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';
import { api, type RobustnessResponse } from '../api/client';
import DataTable from '../components/DataTable';
import { fmtNum, fmtPct, fmtSignedPct, fmtTime } from '../lib/format';

export default function RobustnessPage() {
  const [data, setData] = useState<RobustnessResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .robustness()
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  const chartOption: EChartsOption | null = data
    ? {
        backgroundColor: 'transparent',
        title: {
          text: '> CROSS-TF SHARPE',
          left: 8,
          top: 4,
          textStyle: { color: '#A78BFA', fontSize: 11, fontFamily: 'Pixelify Sans' },
        },
        tooltip: { trigger: 'axis' },
        legend: { top: 4, right: 8, textStyle: { color: '#94A3B8', fontSize: 10 } },
        grid: { left: 48, right: 16, top: 40, bottom: 80 },
        xAxis: {
          type: 'category',
          data: data.by_pair.slice(0, 12).map((p) => p.pair),
          axisLabel: { color: '#64748B', fontSize: 9, rotate: 35 },
          axisLine: { lineStyle: { color: '#2D2D4A' } },
        },
        yAxis: {
          type: 'value',
          axisLabel: { color: '#64748B', fontSize: 9 },
          splitLine: { lineStyle: { color: '#2D2D4A' } },
        },
        series: ['M15', 'H1', 'H4'].map((tf, i) => ({
          name: tf,
          type: 'bar',
          data: data.by_pair.slice(0, 12).map((p) => p.sharpes[tf] ?? null),
          itemStyle: {
            color: ['#8B5CF6', '#22C55E', '#C45C26'][i],
          },
        })),
      }
    : null;

  return (
    <div className="flex flex-col gap-[12px]">
      <div className="flex flex-row justify-between items-center">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
          &gt; ROBUSTNESS · M15 / H1 / H4
        </span>
        <span className="font-pixel text-[10px] text-[var(--text-dim)]">
          Updated: {fmtTime(data?.last_updated)}
        </span>
      </div>

      {error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)]">{error}</div>
      ) : null}

      {data?.warnings?.length ? (
        <div className="bg-[var(--bg-card)] border-2 border-[var(--accent-red)] p-[10px] flex flex-col gap-[4px]">
          <span className="font-pixel text-[10px] font-bold text-[var(--accent-red)]">
            OVERFIT HINTS
          </span>
          {data.warnings.map((w) => (
            <span key={w} className="font-pixel text-[10px] text-[var(--text-secondary)]">
              · {w}
            </span>
          ))}
        </div>
      ) : null}

      {chartOption ? (
        <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)]">
          <ReactECharts option={chartOption} style={{ height: 320, width: '100%' }} />
        </div>
      ) : null}

      <DataTable
        maxHeight="360px"
        rows={(data?.rows ?? []) as Array<Record<string, unknown>>}
        columns={[
          { key: 'timeframe', label: 'TF' },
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
