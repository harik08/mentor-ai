import { describe, it, expect } from 'vitest';
import { accountabilityTodayStr, formatClock12, istTodayStr } from '../utils/istDate';

describe('formatClock12', () => {
  it('formats 24h times for humans', () => {
    expect(formatClock12('08:00')).toBe('8:00 AM');
    expect(formatClock12('20:05')).toBe('8:05 PM');
    expect(formatClock12('00:30')).toBe('12:30 AM');
    expect(formatClock12('12:00')).toBe('12:00 PM');
    expect(formatClock12(null)).toBe('');
    expect(formatClock12('soon')).toBe('soon');
  });
});

// IST is UTC+05:30, so 00:30 IST on 27 Nov is 19:00 UTC on 26 Nov.
describe('accountabilityTodayStr (rolls over at 02:00 IST like the backend)', () => {
  it('still reports the previous day at 00:30 IST', () => {
    const now = new Date('2026-11-26T19:00:00Z'); // 27 Nov 00:30 IST
    expect(accountabilityTodayStr(now)).toBe('2026-11-26');
  });

  it('still reports the previous day at 01:59 IST', () => {
    const now = new Date('2026-11-26T20:29:00Z'); // 27 Nov 01:59 IST
    expect(accountabilityTodayStr(now)).toBe('2026-11-26');
  });

  it('rolls over exactly at 02:00 IST', () => {
    const now = new Date('2026-11-26T20:30:00Z'); // 27 Nov 02:00 IST
    expect(accountabilityTodayStr(now)).toBe('2026-11-27');
  });

  it('matches the calendar date during the rest of the day', () => {
    const now = new Date('2026-11-27T06:30:00Z'); // 27 Nov 12:00 IST
    expect(accountabilityTodayStr(now)).toBe('2026-11-27');
    expect(accountabilityTodayStr(new Date('2026-11-27T18:29:00Z'))).toBe('2026-11-27'); // 23:59 IST
  });

  it('crosses month and year boundaries', () => {
    expect(accountabilityTodayStr(new Date('2026-12-31T19:00:00Z'))).toBe('2026-12-31'); // 1 Jan 00:30 IST
    expect(accountabilityTodayStr(new Date('2026-02-28T19:00:00Z'))).toBe('2026-02-28'); // 1 Mar 00:30 IST
  });

  it('defaults to the current time and leaves istTodayStr alone', () => {
    expect(accountabilityTodayStr()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(istTodayStr()).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});
