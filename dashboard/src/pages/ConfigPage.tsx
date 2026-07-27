import { useEffect, useState } from 'react';
import { api, type ConfigResponse } from '../api/client';
import { fmtNum } from '../lib/format';

export default function ConfigPage() {
  const [data, setData] = useState<ConfigResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .config()
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  const h = data?.highlights ?? {};

  return (
    <div className="flex flex-col gap-[16px]">
      <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
        &gt; CONFIG · read-only
      </span>

      {error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)]">{error}</div>
      ) : null}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-[10px]">
        <HL label="δ (delta)" value={String(h.kalman_delta ?? '—')} />
        <HL label="Ve" value={String(h.kalman_ve ?? '—')} />
        <HL label="z_window" value={fmtNum(h.z_window, 0)} />
        <HL label="entry_z" value={fmtNum(h.entry_z, 2)} />
        <HL label="exit_z" value={fmtNum(h.exit_z, 2)} />
        <HL label="stop_z" value={fmtNum(h.stop_z, 2)} />
        <HL label="max_hold" value={fmtNum(h.max_hold_bars, 0)} />
        <HL label="max lots/leg" value={fmtNum(h.max_lots_per_leg, 1)} />
        <HL label="cost/unit" value={fmtNum(h.cost_per_unit, 4)} />
        <HL label="commission/lot" value={fmtNum(h.commission_per_lot, 2)} />
        <HL label="slippage pts" value={fmtNum(h.slippage_points, 2)} />
        <HL label="default TF" value={String(h.timeframe ?? '—')} />
        <HL label="lookback" value={fmtNum(h.lookback_bars, 0)} />
      </div>

      {data?.best_params ? (
        <div className="flex flex-col gap-[10px]">
          <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
            &gt; AUTOTUNE best_params
          </span>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-[10px]">
            <HL label="best entry_z" value={fmtNum(h.best_entry_z, 2)} />
            <HL label="best exit_z" value={fmtNum(h.best_exit_z, 2)} />
            <HL label="best z_window" value={fmtNum(h.best_z_window, 0)} />
            <HL label="best stop_z" value={fmtNum(h.best_stop_z, 2)} />
            <HL label="best δ" value={String(h.best_kalman_delta ?? '—')} />
          </div>
          <YamlBlock title="best_params.yaml" data={data.best_params} />
        </div>
      ) : (
        <div className="font-pixel text-[10px] text-[var(--text-dim)]">
          No autotune best_params yet — run scripts/run_autotune.py
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-[12px]">
        <YamlBlock title="universe.yaml" data={data?.universe} />
        <YamlBlock title="strategy.yaml" data={data?.strategy} />
      </div>
      {data?.autotune ? (
        <YamlBlock title="autotune.yaml" data={data.autotune} />
      ) : null}
    </div>
  );
}

function HL({ label, value }: { label: string; value: string }) {
  return (
    <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[10px]">
      <div className="font-pixel text-[9px] text-[var(--text-dim)]">{label}</div>
      <div className="font-pixel text-[14px] font-bold text-[var(--text-primary)] break-all">
        {value}
      </div>
    </div>
  );
}

function YamlBlock({ title, data }: { title: string; data?: Record<string, unknown> }) {
  return (
    <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[12px] flex flex-col gap-[8px] min-h-[240px]">
      <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
        &gt; {title}
      </span>
      <pre className="font-pixel text-[10px] text-[var(--text-secondary)] whitespace-pre-wrap break-all overflow-auto max-h-[420px]">
        {data ? JSON.stringify(data, null, 2) : '—'}
      </pre>
    </div>
  );
}
