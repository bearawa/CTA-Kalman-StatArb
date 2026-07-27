interface KpiCardProps {
  label: string;
  value: string;
  valueColor?: string;
  sub?: string;
  subColor?: string;
}

export default function KpiCard({
  label,
  value,
  valueColor = 'var(--text-primary)',
  sub,
  subColor = 'var(--text-dim)',
}: KpiCardProps) {
  return (
    <div className="flex-1 flex flex-col gap-[8px] p-[16px] bg-[var(--bg-card)] border-2 border-[var(--border-default)] min-w-0">
      <span className="font-pixel text-[10px] text-[var(--text-dim)] tracking-[0.15em]">
        {label}
      </span>
      <span
        className="font-pixel text-[24px] font-bold tracking-[0.02em] truncate"
        style={{ color: valueColor }}
      >
        {value}
      </span>
      {sub ? (
        <span className="font-pixel text-[10px] truncate" style={{ color: subColor }}>
          {sub}
        </span>
      ) : null}
    </div>
  );
}
