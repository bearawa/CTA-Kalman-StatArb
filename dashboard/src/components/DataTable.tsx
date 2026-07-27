type Col = {
  key: string;
  label: string;
  align?: 'left' | 'right';
  render?: (row: Record<string, unknown>) => React.ReactNode;
};

type Props = {
  columns: Col[];
  rows: Array<Record<string, unknown>>;
  onRowClick?: (row: Record<string, unknown>) => void;
  maxHeight?: string;
};

export default function DataTable({ columns, rows, onRowClick, maxHeight = '360px' }: Props) {
  return (
    <div
      className="bg-[var(--bg-card)] border-2 border-[var(--border-default)] overflow-auto"
      style={{ maxHeight }}
    >
      <table className="w-full border-collapse">
        <thead className="sticky top-0 bg-[var(--bg-surface)]">
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                className={`font-pixel text-[9px] text-[var(--text-dim)] tracking-[0.05em] px-[8px] py-[6px] ${
                  c.align === 'right' ? 'text-right' : 'text-left'
                }`}
              >
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr
              key={i}
              onClick={() => onRowClick?.(row)}
              className={`border-t border-[var(--border-default)] ${
                onRowClick ? 'cursor-pointer hover:bg-[var(--bg-surface)]' : ''
              }`}
            >
              {columns.map((c) => (
                <td
                  key={c.key}
                  className={`font-pixel text-[10px] text-[var(--text-primary)] px-[8px] py-[5px] ${
                    c.align === 'right' ? 'text-right' : 'text-left'
                  }`}
                >
                  {c.render ? c.render(row) : String(row[c.key] ?? '—')}
                </td>
              ))}
            </tr>
          ))}
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={columns.length}
                className="font-pixel text-[11px] text-[var(--text-dim)] px-[8px] py-[16px] text-center"
              >
                No data — run scripts/run_backtest.py first
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </div>
  );
}
