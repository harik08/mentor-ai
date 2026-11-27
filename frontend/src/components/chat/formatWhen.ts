const IST_TZ = 'Asia/Kolkata';

const dayKey = (d: Date): string =>
  new Intl.DateTimeFormat('en-CA', { timeZone: IST_TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d);

/** Human date and time in IST, e.g. "Today, 9:34 PM" or "24 Nov, 9:34 PM". */
export function formatWhen(value: string | undefined | null, now: Date = new Date()): string {
  if (!value) return '';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '';
  const time = d
    .toLocaleTimeString('en-US', { timeZone: IST_TZ, hour: 'numeric', minute: '2-digit', hour12: true });
  const dayDiff = Math.round(
    (Date.parse(`${dayKey(d)}T00:00:00Z`) - Date.parse(`${dayKey(now)}T00:00:00Z`)) / 86_400_000,
  );
  if (dayDiff === 0) return `Today, ${time}`;
  if (dayDiff === 1) return `Tomorrow, ${time}`;
  if (dayDiff === -1) return `Yesterday, ${time}`;
  const date = d.toLocaleDateString('en-GB', { timeZone: IST_TZ, day: 'numeric', month: 'short' });
  return `${date}, ${time}`;
}
