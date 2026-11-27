import { describe, expect, it, vi } from 'vitest';
import { waitFor } from '@testing-library/react';
import { detectSentences } from '../utils/audioPlayer';
import { ServerSpeechEngine } from '../utils/speech';
import { buildReminderIcs, repeatRule } from '../utils/ics';
import { encodeWav } from '../utils/wav';

describe('sentences for read-aloud', () => {
  it('waits for text after punctuation while streaming, and splits on new lines', () => {
    expect(detectSentences('Version 3.', false).sentences).toEqual([]);
    expect(detectSentences('First line\nSecond one. Third', false)).toEqual({ sentences: ['First line', 'Second one.'], remaining: ' Third' });
    expect(detectSentences('All done.', true).sentences).toEqual(['All done.']);
  });
});

describe('laptop voice', () => {
  it('plays sentences in the order spoken and reports when finished', async () => {
    const played: string[] = [];
    const bodies: Record<string, unknown>[] = [];
    vi.stubGlobal('fetch', vi.fn(async (_url: string, init: RequestInit) => {
      const body = JSON.parse(init.body as string); bodies.push(body);
      return new Response(body.text, { status: 200 });
    }));
    URL.createObjectURL = vi.fn((blob: Blob) => `blob:${(blob as Blob).size}`);
    URL.revokeObjectURL = vi.fn();
    vi.stubGlobal('Audio', class {
      src = ''; onended: (() => void) | null = null; onerror = null;
      pause() {}
      play() { played.push(this.src); setTimeout(() => this.onended?.(), 1); return Promise.resolve(); }
    });
    const ended = vi.fn();
    const engine = new ServerSpeechEngine('', 'af_heart', ended, undefined, { speed: 1.2 });
    engine.speak('a'); engine.speak('bbbb');
    expect(engine.isBusy).toBe(true);
    await waitFor(() => expect(ended).toHaveBeenCalledOnce());
    expect(played).toEqual(['blob:1', 'blob:4']);
    expect(bodies[0]).toEqual({ text: 'a', voice: 'af_heart', speed: 1.2 });
  });
});

describe('phone calendar reminders', () => {
  it('creates an India-time event with an alarm', () => {
    const ics = buildReminderIcs({ title: 'Phone away, sleep', schedule_time: '2026-11-25 22:30:00' });
    expect(ics).toContain('DTSTART;TZID=Asia/Kolkata:20261125T223000');
    expect(ics).toContain('SUMMARY:Phone away\\, sleep');
    expect(ics).toContain('BEGIN:VALARM');
    expect(ics).not.toContain('RRULE');
    expect(() => buildReminderIcs({ title: 'x', schedule_time: '' })).toThrow();
  });
  it('repeats daily and weekly habits', () => {
    expect(repeatRule('30 22 * * *')).toBe('FREQ=DAILY');
    expect(repeatRule('0 19 * * 1-3,sat')).toBe('FREQ=WEEKLY;BYDAY=MO,TU,WE,SA');
    expect(repeatRule('0 19 1 * *')).toBeNull();
  });
});

it('writes a 16 kHz mono WAV', () => {
  expect(encodeWav(new Float32Array([0, 1, -1])).size).toBe(50);
});
