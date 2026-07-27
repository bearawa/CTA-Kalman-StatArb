import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api, type LiveStatusResponse } from '../api/client';

export default function LiveStatusBadge() {
  const [data, setData] = useState<LiveStatusResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    const pull = () => {
      api
        .liveStatus()
        .then((r) => {
          if (!cancelled) setData(r);
        })
        .catch(() => {
          if (!cancelled) setData(null);
        });
    };
    pull();
    const id = window.setInterval(pull, 5000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, []);

  const connected = !!data?.mt5_connected;
  const demo = !!data?.demo;
  const runner = !!data?.runner?.alive;
  const ok = connected && demo;

  let label = 'MT5 OFF';
  if (connected && demo && runner) label = 'DEMO LIVE';
  else if (connected && demo) label = 'DEMO IDLE';
  else if (connected && !demo) label = 'NOT DEMO';

  return (
    <Link
      to="/live"
      className={`flex flex-row items-center gap-[8px] px-[8px] py-[4px] bg-[var(--bg-card)] border-2 ${
        ok
          ? 'border-[var(--accent-green)] shadow-inner-glow-green'
          : 'border-[var(--border-default)]'
      }`}
      title={
        data?.account
          ? `${data.account.server} · ${data.account.login} · equity ${data.account.equity}`
          : 'Live status'
      }
    >
      <span
        className={`w-[8px] h-[8px] ${
          runner
            ? 'bg-[var(--accent-green)] shadow-glow-green'
            : ok
              ? 'bg-[var(--accent-purple-light)]'
              : 'bg-[var(--accent-red)]'
        }`}
      />
      <span
        className="font-pixel text-[10px]"
        style={{
          color: ok ? 'var(--accent-green)' : 'var(--text-secondary)',
        }}
      >
        {label}
        {data?.account?.login ? ` · ${data.account.login}` : ''}
      </span>
    </Link>
  );
}
