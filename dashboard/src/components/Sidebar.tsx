import { NavLink } from 'react-router-dom';
import { useApp } from '../context/AppContext';

const navItems = [
  { to: '/', label: 'DASHBOARD', end: true },
  { to: '/pairs', label: 'PAIRS' },
  { to: '/diagnostics', label: 'DIAGNOSTICS' },
  { to: '/robustness', label: 'ROBUSTNESS' },
  { to: '/live', label: 'LIVE' },
  { to: '/config', label: 'CONFIG' },
];

export default function Sidebar() {
  const { timeframe, setTimeframe, timeframes } = useApp();

  return (
    <div className="flex flex-col w-[220px] h-full bg-[var(--bg-surface)] p-[20px] gap-[12px] overflow-hidden shrink-0">
      <div className="flex flex-col gap-[2px] px-[8px]">
        <span className="font-pixel text-[18px] font-bold text-[var(--accent-purple-light)] tracking-[0.2em]">
          K A L M A N
        </span>
        <span className="font-pixel text-[10px] text-[var(--text-dim)] tracking-[0.15em]">
          &gt; RESEARCH_
        </span>
      </div>

      <div className="h-[2px] bg-[var(--border-default)]" />

      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            `flex flex-row items-center gap-[10px] px-[10px] py-[6px] font-pixel text-[12px] tracking-[0.05em] ${
              isActive
                ? 'border-2 border-[var(--accent-purple)] text-[var(--text-primary)] font-semibold shadow-inner-glow-purple shadow-glow-purple'
                : 'text-[var(--text-secondary)] border-2 border-transparent'
            }`
          }
        >
          {({ isActive }) => (
            <>
              <span
                className={`w-[12px] h-[12px] ${
                  isActive ? 'bg-[var(--accent-purple)]' : 'bg-[var(--text-dim)]'
                }`}
              />
              {item.label}
            </>
          )}
        </NavLink>
      ))}

      <div className="h-[2px] bg-[var(--border-default)]" />

      <div className="flex flex-col gap-[6px] px-[4px]">
        <span className="font-pixel text-[9px] text-[var(--text-dim)] tracking-[0.1em]">
          TIMEFRAME
        </span>
        <div className="flex flex-row flex-wrap gap-[6px]">
          {timeframes.map((tf) => (
            <button
              key={tf}
              type="button"
              onClick={() => setTimeframe(tf)}
              className={`font-pixel text-[10px] px-[6px] py-[3px] border-2 ${
                timeframe === tf
                  ? 'border-[var(--accent-purple)] bg-[var(--accent-purple)] text-white'
                  : 'border-[var(--border-default)] text-[var(--text-secondary)]'
              }`}
            >
              {tf}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1" />

      <NavLink
        to="/live"
        className="flex flex-row items-center gap-[10px] px-[12px] py-[8px] bg-[var(--bg-card)] border-2 border-[var(--border-default)] text-[var(--text-secondary)]"
      >
        <span className="w-[10px] h-[10px] bg-[var(--accent-green)]" />
        <span className="font-pixel text-[11px] font-bold tracking-[0.08em]">
          DEMO STATUS
        </span>
      </NavLink>
    </div>
  );
}
