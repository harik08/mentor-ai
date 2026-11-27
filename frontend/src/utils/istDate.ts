/** All user-facing dates render in IST regardless of device timezone. */
const IST_TZ = 'Asia/Kolkata';

export function istTodayStr(): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: IST_TZ,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date());
}

/**
 * Backend accountability day (app/accountability/tracker.py, ACC_DAY_ROLLOVER_HOUR = 2):
 * the day for date D runs until D+1 02:00 IST, so between 00:00 and 02:00 IST it is still "yesterday".
 * Subtracting the rollover hours from the instant, then taking the IST date, gives exactly that rule.
 */
export const ACCOUNTABILITY_ROLLOVER_HOUR = 2;

export function accountabilityTodayStr(now: Date = new Date()): string {
  return istFormatKey(new Date(now.getTime() - ACCOUNTABILITY_ROLLOVER_HOUR * 3_600_000));
}

export function istNowParts(): { hour: number; minute: number } {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: IST_TZ,
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).formatToParts(new Date());
  const get = (t: string) => Number(parts.find((p) => p.type === t)?.value ?? 0);
  return { hour: get('hour'), minute: get('minute') };
}

export function formatIstDate(dateStr: string, opts: Intl.DateTimeFormatOptions): string {
  return new Date(`${dateStr}T12:00:00+05:30`).toLocaleDateString('en-IN', { timeZone: IST_TZ, ...opts });
}

/** "20:05" -> "8:05 PM". Returns the input untouched when it is not an HH:MM time. */
export function formatClock12(hhmm: string | null | undefined): string {
  const match = /^(\d{1,2}):(\d{2})/.exec(hhmm ?? '');
  if (!match) return hhmm ?? '';
  const hour = Number(match[1]);
  return `${hour % 12 || 12}:${match[2]} ${hour >= 12 ? 'PM' : 'AM'}`;
}

export function addDays(dateStr: string, delta: number): string {
  const d = new Date(`${dateStr}T12:00:00+05:30`);
  d.setDate(d.getDate() + delta);
  return istFormatKey(d);
}

function istFormatKey(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: IST_TZ,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(d);
}
