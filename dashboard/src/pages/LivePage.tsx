import { useEffect, useState } from 'react';
import { api, type LiveStatusResponse } from '../api/client';
import DataTable from '../components/DataTable';
import { fmtNum, fmtTime } from '../lib/format';

export default function LivePage() {
  const [data, setData] = useState<LiveStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = () =>
    api
      .liveStatus()
      .then((r) => {
        setData(r);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));

  useEffect(() => {
    let cancelled = false;
    const pull = () => {
      api
        .liveStatus()
        .then((r) => {
          if (!cancelled) {
            setData(r);
            setError(null);
          }
        })
        .catch((e: Error) => {
          if (!cancelled) setError(e.message);
        });
    };
    pull();
    const id = window.setInterval(pull, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  const acc = data?.account;
  const runner = data?.runner;
  const canStart =
    !!data?.mt5_connected && !!data?.demo && !runner?.alive && !busy;
  const canStop = !!runner?.alive && !busy;

  const onStart = async () => {
    setBusy(true);
    setActionMsg(null);
    try {
      const r = await api.liveStart();
      setActionMsg(r.message || `Started pid=${r.pid}`);
      await refresh();
    } catch (e) {
      setActionMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const onStop = async () => {
    setBusy(true);
    setActionMsg(null);
    try {
      const r = await api.liveStop();
      setActionMsg(r.message || `Stopped pid=${r.pid}`);
      await refresh();
    } catch (e) {
      setActionMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-[16px]">
      <div className="flex flex-row items-center justify-between flex-wrap gap-[8px]">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
          &gt; LIVE / DEMO CONNECTION
        </span>
        <span className="font-pixel text-[10px] text-[var(--text-dim)]">
          Checked: {fmtTime(data?.checked_at)}
        </span>
      </div>

      <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[16px] flex flex-row flex-wrap items-center justify-between gap-[12px]">
        <div className="flex flex-col gap-[4px] min-w-0">
          <span className="font-pixel text-[14px] font-bold text-[var(--text-primary)]">
            One-click Demo Live
          </span>
          <span className="font-pixel text-[10px] text-[var(--text-dim)]">
            Starts Top-{data?.live_config.top_n ?? 3} pairs · poll{' '}
            {data?.live_config.poll_seconds ?? 60}s · market orders on Demo only
          </span>
        </div>
        <div className="flex flex-row gap-[10px] items-center">
          <button
            type="button"
            disabled={!canStart}
            onClick={onStart}
            className={`font-pixel text-[14px] font-bold px-[20px] py-[10px] border-2 tracking-[0.08em] ${
              canStart
                ? 'border-[var(--accent-green)] bg-[var(--accent-green)] text-[#0D0D1A] shadow-glow-green cursor-pointer'
                : 'border-[var(--border-default)] text-[var(--text-dim)] cursor-not-allowed opacity-60'
            }`}
          >
            {busy && !runner?.alive ? 'STARTING…' : '▶ START LIVE'}
          </button>
          <button
            type="button"
            disabled={!canStop}
            onClick={onStop}
            className={`font-pixel text-[12px] font-bold px-[14px] py-[10px] border-2 tracking-[0.06em] ${
              canStop
                ? 'border-[var(--accent-red)] text-[var(--accent-red)] cursor-pointer'
                : 'border-[var(--border-default)] text-[var(--text-dim)] cursor-not-allowed opacity-60'
            }`}
          >
            {busy && runner?.alive ? 'STOPPING…' : '■ STOP'}
          </button>
        </div>
      </div>

      {actionMsg ? (
        <div
          className={`font-pixel text-[11px] border-2 p-[10px] ${
            actionMsg.toLowerCase().includes('fail') ||
            actionMsg.toLowerCase().includes('error') ||
            actionMsg.toLowerCase().includes('already')
              ? 'text-[var(--accent-red)] border-[var(--accent-red)]'
              : 'text-[var(--accent-green)] border-[var(--accent-green)]'
          }`}
        >
          {actionMsg}
        </div>
      ) : null}

      {error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)] border-2 border-[var(--accent-red)] p-[10px]">
          {error}
        </div>
      ) : null}

      {data?.error ? (
        <div className="font-pixel text-[11px] text-[var(--accent-red)] border-2 border-[var(--accent-red)] p-[10px]">
          MT5: {data.error}
        </div>
      ) : null}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-[10px]">
        <StatusCard
          label="MT5"
          value={data?.mt5_connected ? 'CONNECTED' : 'DOWN'}
          ok={!!data?.mt5_connected}
        />
        <StatusCard
          label="ACCOUNT"
          value={data?.demo ? 'DEMO' : data?.mt5_connected ? 'NOT DEMO' : '—'}
          ok={!!data?.demo}
        />
        <StatusCard
          label="RUNNER"
          value={runner?.alive ? 'ALIVE' : 'STOPPED'}
          ok={!!runner?.alive}
        />
        <StatusCard
          label="POSITIONS"
          value={String(data?.positions?.length ?? 0)}
          ok
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-[12px]">
        <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[12px] flex flex-col gap-[6px]">
          <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
            &gt; ACCOUNT
          </span>
          <Row k="Login" v={acc?.login != null ? String(acc.login) : '—'} />
          <Row k="Server" v={acc?.server ?? '—'} />
          <Row k="Company" v={acc?.company ?? '—'} />
          <Row k="Name" v={acc?.name ?? '—'} />
          <Row
            k="Balance"
            v={acc ? `${fmtNum(acc.balance, 2)} ${acc.currency}` : '—'}
          />
          <Row
            k="Equity"
            v={acc ? `${fmtNum(acc.equity, 2)} ${acc.currency}` : '—'}
          />
          <Row k="Profit" v={acc ? fmtNum(acc.profit, 2) : '—'} />
          <Row k="Leverage" v={acc ? `1:${acc.leverage}` : '—'} />
          <Row
            k="Trade allowed"
            v={acc ? String(acc.trade_allowed) : '—'}
          />
          <Row k="Algo trading" v={acc ? String(acc.trade_expert) : '—'} />
        </div>

        <div className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] p-[12px] flex flex-col gap-[6px]">
          <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
            &gt; RUNNER / CONFIG
          </span>
          <Row k="Alive" v={runner?.alive ? 'yes' : 'no'} />
          <Row k="Managed" v={runner?.managed ? 'yes' : 'no'} />
          <Row
            k="Managed PID"
            v={runner?.managed_pid != null ? String(runner.managed_pid) : '—'}
          />
          <Row
            k="Heartbeat age"
            v={
              runner?.heartbeat_age_sec != null
                ? `${fmtNum(runner.heartbeat_age_sec, 0)}s`
                : '—'
            }
          />
          <Row k="Heartbeat" v={fmtTime(runner?.heartbeat?.ts ?? null)} />
          <Row
            k="HB PID"
            v={runner?.heartbeat?.pid != null ? String(runner.heartbeat.pid) : '—'}
          />
          <Row k="Top N" v={String(data?.live_config.top_n ?? '—')} />
          <Row k="Poll" v={`${data?.live_config.poll_seconds ?? '—'}s`} />
          <Row k="TF" v={String(data?.live_config.timeframe ?? '—')} />
          <Row k="Magic base" v={String(data?.live_config.magic_base ?? '—')} />
        </div>
      </div>

      <div className="flex flex-col gap-[8px]">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
          &gt; LIVE BOOK (Top N)
        </span>
        {data?.book_error ? (
          <div className="font-pixel text-[10px] text-[var(--accent-red)]">
            {data.book_error}
          </div>
        ) : null}
        <DataTable
          maxHeight="200px"
          rows={(data?.book ?? []) as Array<Record<string, unknown>>}
          columns={[
            { key: 'rank', label: 'RANK', render: (r) => String(Number(r.rank) + 1) },
            { key: 'pair', label: 'PAIR' },
            { key: 'magic', label: 'MAGIC', align: 'right' },
          ]}
        />
      </div>

      <div className="flex flex-col gap-[8px]">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-purple-light)]">
          &gt; OPEN POSITIONS (strategy magics)
        </span>
        <DataTable
          maxHeight="220px"
          rows={(data?.positions ?? []) as Array<Record<string, unknown>>}
          columns={[
            { key: 'ticket', label: 'TICKET' },
            { key: 'symbol', label: 'SYMBOL' },
            {
              key: 'type',
              label: 'SIDE',
              render: (r) => (
                <span
                  style={{
                    color:
                      r.type === 'buy'
                        ? 'var(--accent-green)'
                        : 'var(--accent-red)',
                  }}
                >
                  {String(r.type).toUpperCase()}
                </span>
              ),
            },
            {
              key: 'volume',
              label: 'LOTS',
              align: 'right',
              render: (r) => fmtNum(r.volume, 2),
            },
            {
              key: 'profit',
              label: 'PNL',
              align: 'right',
              render: (r) => {
                const n = Number(r.profit);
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
            { key: 'magic', label: 'MAGIC', align: 'right' },
          ]}
        />
      </div>

      <div className="flex flex-col gap-[8px]">
        <span className="font-pixel text-[11px] font-bold text-[var(--accent-green)]">
          &gt; RECENT ACTIONS
        </span>
        <DataTable
          maxHeight="240px"
          rows={[...(data?.recent_actions ?? [])].reverse() as Array<Record<string, unknown>>}
          columns={[
            {
              key: 'ts',
              label: 'TIME',
              render: (r) => String(r.ts ?? '').slice(0, 19),
            },
            { key: 'pair', label: 'PAIR' },
            { key: 'event', label: 'EVENT' },
            {
              key: 'ok',
              label: 'OK',
              render: (r) =>
                r.ok === undefined ? '—' : r.ok ? 'yes' : 'no',
            },
            {
              key: 'error',
              label: 'ERROR',
              render: (r) => String(r.error ?? '—').slice(0, 48),
            },
          ]}
        />
      </div>
    </div>
  );
}

function StatusCard({
  label,
  value,
  ok,
}: {
  label: string;
  value: string;
  ok: boolean;
}) {
  return (
    <div
      className={`bg-[var(--bg-card)] border-2 p-[12px] ${
        ok
          ? 'border-[var(--accent-green)] shadow-inner-glow-green'
          : 'border-[var(--accent-red)]'
      }`}
    >
      <div className="font-pixel text-[9px] text-[var(--text-dim)]">{label}</div>
      <div
        className="font-pixel text-[16px] font-bold"
        style={{ color: ok ? 'var(--accent-green)' : 'var(--accent-red)' }}
      >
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
