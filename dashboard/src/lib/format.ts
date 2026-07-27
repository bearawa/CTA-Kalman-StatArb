export function fmtNum(v: unknown, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
  return Number(v).toFixed(digits);
}

export function fmtPct(v: unknown, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
  return `${(Number(v) * 100).toFixed(digits)}%`;
}

export function fmtSignedPct(v: unknown, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—';
  const n = Number(v) * 100;
  const sign = n > 0 ? '+' : '';
  return `${sign}${n.toFixed(digits)}%`;
}

export function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
  } catch {
    return String(iso);
  }
}

export function parsePair(pair: string): { y: string; x: string } | null {
  const parts = pair.split('/');
  if (parts.length !== 2) return null;
  return { y: parts[0], x: parts[1] };
}
