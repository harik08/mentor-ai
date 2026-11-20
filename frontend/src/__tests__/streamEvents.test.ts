import { expect, it } from 'vitest';
import { readStreamEvents } from '../utils/streamEvents';

const body = (text: string, terminal = true) => new ReadableStream<Uint8Array>({ start(controller) {
  const bytes = new TextEncoder().encode(text + (terminal ? 'event: done\ndata: ""\n\n' : ''));
  for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
  controller.close();
} });

it('preserves Unicode and literal protocol markers across arbitrary chunk boundaries', async () => {
  const events = [];
  for await (const event of readStreamEvents(body('event: token\ndata: "Hello 😀 [STREAM_END] [ERROR]"\n\n'))) events.push(event);
  expect(events).toEqual([{ kind: 'token', data: 'Hello 😀 [STREAM_END] [ERROR]' }, { kind: 'done', data: '' }]);
});

it('rejects partial replies and framed errors without marking completion', async () => {
  const read = async (text: string) => { for await (const event of readStreamEvents(body(text, false))) void event; };
  await expect(read('event: token\ndata: "Partial"\n\n')).rejects.toThrow('interrupted');
  await expect(read('event: token\ndata: "Partial"\n\nevent: error\ndata: {"code":"persistence_failed","message":"Not saved"}\n\n')).rejects.toThrow('Not saved');
});
