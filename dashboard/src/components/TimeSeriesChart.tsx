import ReactECharts from 'echarts-for-react';
import type { EChartsOption } from 'echarts';

type SeriesDef = {
  name: string;
  data: (number | null | undefined)[];
  color?: string;
  yAxisIndex?: number;
};

type Props = {
  title: string;
  times: string[];
  series: SeriesDef[];
  height?: number;
  markLines?: Array<{ yAxis: number; name?: string; color?: string }>;
};

export default function TimeSeriesChart({
  title,
  times,
  series,
  height = 220,
  markLines,
}: Props) {
  const option: EChartsOption = {
    backgroundColor: 'transparent',
    title: {
      text: title,
      left: 8,
      top: 4,
      textStyle: { color: '#A78BFA', fontSize: 11, fontFamily: 'Pixelify Sans' },
    },
    tooltip: { trigger: 'axis' },
    legend: {
      top: 4,
      right: 8,
      textStyle: { color: '#94A3B8', fontSize: 10 },
    },
    grid: { left: 48, right: 24, top: 36, bottom: 28 },
    xAxis: {
      type: 'category',
      data: times.map((t) => t.slice(0, 16).replace('T', ' ')),
      axisLabel: { color: '#64748B', fontSize: 9 },
      axisLine: { lineStyle: { color: '#2D2D4A' } },
    },
    yAxis: [
      {
        type: 'value',
        scale: true,
        axisLabel: { color: '#64748B', fontSize: 9 },
        splitLine: { lineStyle: { color: '#2D2D4A' } },
      },
      {
        type: 'value',
        scale: true,
        show: series.some((s) => s.yAxisIndex === 1),
        axisLabel: { color: '#64748B', fontSize: 9 },
        splitLine: { show: false },
      },
    ],
    series: series.map((s) => ({
      name: s.name,
      type: 'line',
      showSymbol: false,
      data: s.data.map((v) => (v === undefined ? null : v)),
      yAxisIndex: s.yAxisIndex ?? 0,
      lineStyle: { width: 1.2, color: s.color },
      itemStyle: { color: s.color },
      markLine: markLines
        ? {
            symbol: 'none',
            data: markLines.map((m) => ({
              yAxis: m.yAxis,
              name: m.name,
              lineStyle: { color: m.color || '#64748B', type: 'dashed', width: 1 },
              label: { color: m.color || '#64748B', fontSize: 9 },
            })),
          }
        : undefined,
    })),
  };

  return (
    <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] w-full">
      <ReactECharts option={option} style={{ height, width: '100%' }} opts={{ renderer: 'canvas' }} />
    </div>
  );
}
