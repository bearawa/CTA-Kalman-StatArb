import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import LiveStatusBadge from './LiveStatusBadge';
import { useApp } from '../context/AppContext';

export default function Layout() {
  const { timeframe } = useApp();

  return (
    <div className="w-full h-full flex flex-row overflow-hidden bg-[var(--bg-primary)]">
      <Sidebar />
      <div className="flex-1 flex flex-col p-[20px] gap-[16px] overflow-hidden min-w-0">
        <div className="flex flex-row items-center justify-between px-[4px] shrink-0 gap-[12px]">
          <div className="flex flex-col gap-[4px] min-w-0">
            <h1 className="font-pixel text-[20px] font-bold text-[var(--text-primary)] tracking-[0.02em]">
              Kalman 动态统计套利
            </h1>
            <p className="font-pixel text-[11px] text-[var(--text-dim)] tracking-[0.02em]">
              &gt; Research Console · {timeframe}
            </p>
          </div>
          <LiveStatusBadge />
        </div>
        <div className="h-[2px] bg-[var(--border-default)] shrink-0" />
        <div className="flex-1 min-h-0 overflow-auto">
          <Outlet />
        </div>
      </div>
    </div>
  );
}
