import { beforeEach, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { VoiceMode } from '../components/voice/VoiceMode';

const detector = vi.hoisted(() => ({ options: null as null | Record<string, (value?: unknown) => void> }));
vi.mock('@ricky0123/vad-web', () => ({
  default: undefined,
  MicVAD: {
    new: async (options: Record<string, (value?: unknown) => void>) => {
      detector.options = options;
      return { start: async () => {}, pause: async () => {}, destroy: async () => {}, setOptions: () => {} };
    },
  },
}));

beforeEach(() => {
  localStorage.clear();
  detector.options = null;
  vi.stubGlobal('isSecureContext', true);
  if (!navigator.mediaDevices) Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn() } });
  let count = 0;
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ text: ++count === 1 ? 'So today' : 'was a long day.' }), { status: 200 })));
});

const view = (onUtterance: (text: string) => void) => (
  <VoiceMode isThinking={false} isSpeaking={false} caption="" onUtterance={onUtterance} onInterrupt={() => {}} onClose={() => {}} />
);
const say = async () => { await act(async () => { detector.options!.onSpeechEnd(new Float32Array(160)); }); };

it('replies after each pause by default', async () => {
  const sent = vi.fn();
  renderWithProviders(view(sent));
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Listening'));
  await say();
  await waitFor(() => expect(sent).toHaveBeenCalledWith('So today'));
});

it('waits through pauses until the owner says they are done', async () => {
  const sent = vi.fn();
  renderWithProviders(view(sent));
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Listening'));
  fireEvent.click(screen.getByRole('button', { name: /Wait until I’m done/ }));
  await say();
  await say();
  await screen.findByText('So today was a long day.');
  expect(sent).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button', { name: 'I’m done, reply' }));
  await waitFor(() => expect(sent).toHaveBeenCalledExactlyOnceWith('So today was a long day.'));
});
