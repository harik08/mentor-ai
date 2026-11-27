import { expect, it } from 'vitest';
import { gameStreamToast } from '../utils/gameApi';
import { readStreamEvents } from '../utils/streamEvents';

it('announces a side quest and points to the status window', () => {
  expect(gameStreamToast({ breakdown_logged: false, side_quest_id: 4, side_quest_title: 'Cooked dinner' }))
    .toBe('Side quest found: Cooked dinner. Confirm it in your status window.');
});

it('mentions a logged breakdown and stays silent for empty or malformed events', () => {
  expect(gameStreamToast({ breakdown_logged: true, side_quest_id: null })).toMatch(/breakdown/i);
  expect(gameStreamToast({ breakdown_logged: false, side_quest_id: null })).toBeNull();
  expect(gameStreamToast(null)).toBeNull();
  expect(gameStreamToast('x')).toBeNull();
});

it('lets a game event through the reply stream before done', async () => {
  const text = 'event: game\ndata: {"breakdown_logged":false,"side_quest_id":2,"side_quest_title":"Run"}\n\nevent: done\ndata: ""\n\n';
  const body = new ReadableStream<Uint8Array>({ start(c) { c.enqueue(new TextEncoder().encode(text)); c.close(); } });
  const kinds: string[] = [];
  for await (const event of readStreamEvents(body)) kinds.push(event.kind);
  expect(kinds).toEqual(['game', 'done']);
});
