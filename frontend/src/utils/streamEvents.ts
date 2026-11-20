import { ApiError } from './apiClient';

export interface StreamEvent { kind: string; data: unknown }

export async function* readStreamEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let terminal = false;
  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      let boundary: number;
      while ((boundary = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const kind = frame.split('\n').find(line => line.startsWith('event: '))?.slice(7);
        const encoded = frame.split('\n').find(line => line.startsWith('data: '))?.slice(6);
        if (!kind || encoded === undefined || terminal) throw new Error('Invalid reply event');
        const data: unknown = JSON.parse(encoded);
        if (kind === 'error') {
          const failure = data as { code: string; message: string };
          throw new ApiError(failure.message || 'The reply failed. Please retry.', failure.code === 'startup_timeout' ? 504 : 502, failure);
        }
        if (kind === 'token' && typeof data !== 'string') throw new Error('Invalid reply text');
        terminal = kind === 'done' || kind === 'plan';
        yield { kind, data };
      }
      if (buffer.length > 65536) throw new Error('Reply event too large');
      if (done) break;
    }
    if (!terminal || buffer.trim()) throw new ApiError('The reply was interrupted and has not been saved. Please retry.', 502, { code: 'stream_failed' });
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
