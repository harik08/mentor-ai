import { beforeEach, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { renderWithProviders } from './utils/renderWithProviders';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});
let mode: 'http' | 'frame' | 'unreachable' | 'research';
let requests: Record<string, unknown>[];
let startupTimers: (() => void)[];
let release: (response: Response) => void;
let busyRetry: boolean;
let researchRequests: Record<string, unknown>[];

beforeEach(() => {
  localStorage.clear(); localStorage.setItem('mentor_authenticated', 'true');
  requests = []; startupTimers = []; mode = 'http'; busyRetry = false;
  researchRequests = [];
  const original = globalThis.setTimeout;
  vi.spyOn(globalThis, 'setTimeout').mockImplementation(((handler: (...args: unknown[]) => void, ms?: number, ...args: unknown[]) => {
    if (ms === 240000) startupTimers.push(() => handler(...args));
    return original(handler, ms, ...args);
  }) as typeof setTimeout);
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.includes('/api/auth/session')) return json({ authenticated: true });
    if (url.includes('/api/chat/research_execute')) {
      researchRequests.push(JSON.parse(init?.body as string));
      const content = researchRequests.length === 1
        ? 'event: token\ndata: "Unsaved research"\n\nevent: error\ndata: {"code":"stream_failed","message":"Research interrupted"}\n\n'
        : 'event: token\ndata: "Completed research"\n\nevent: done\ndata: null\n\n';
      return new Response(content, { headers: { 'X-Mentor-Stream': 'events' } });
    }
    if (url.includes('/api/chat/stream')) {
      requests.push(JSON.parse(init?.body as string));
      if (requests.length === 2 && busyRetry) return json({ detail: 'The previous request is still ending. Retry shortly.' }, 409);
      if (requests.length === 1) {
        if (mode === 'research') return new Response('[RESEARCH_PLAN] {"title":"Research plan","summary":"Read sources","sub_queries":[]}');
        if (mode === 'http') return json({ detail: 'The mentor did not start replying within 30 seconds. Please retry.' }, 504);
        if (mode === 'unreachable') return new Promise<Response>(resolve => { release = resolve; });
        return new Response('[THOUGHT] Preparing\n[CONTENT] \n[ERROR] {"code":"startup_timeout","message":"The mentor did not start replying within 30 seconds. Please retry."}\n');
      }
      return new Response('[CONTENT] A complete answer\n[STREAM_END]');
    }
    if (url.includes('/history')) return json({ history: [{ id: 1, role: 'ai', content: 'Earlier reply' }] });
    if (url.includes('/api/sessions?')) return json({ sessions: [{ id: 1, session_hash: 'chat', title: 'chat', user_id: 12345 }] });
    return json({});
  }));
});

it.each(['http', 'frame'] as const)('shows a %s startup failure and retries the original turn without a duplicate message', async (failure) => {
  mode = failure;
  renderWithProviders(<App />);
  await screen.findByText('Earlier reply');
  const input = await screen.findByRole('textbox', { name: 'Prompt input' });
  fireEvent.change(input, { target: { value: 'My question' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  await screen.findByRole('button', { name: 'Retry' });
  expect(screen.queryByText(/\[ERROR\]/)).not.toBeInTheDocument();
  fireEvent.change(input, { target: { value: 'An unsent draft' } });
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
  await screen.findByText('A complete answer');
  expect(requests).toHaveLength(2);
  expect(requests[1]).toMatchObject({ retry: true, turn_id: requests[0].turn_id, message: 'My question' });
  expect(screen.getAllByText('My question')).toHaveLength(1);
  expect(input).toHaveValue('An unsent draft');
});

it('bounds an unreachable API in the browser and ignores its delayed response after Retry', async () => {
  mode = 'unreachable';
  renderWithProviders(<App />);
  await screen.findByText('Earlier reply');
  fireEvent.change(await screen.findByRole('textbox', { name: 'Prompt input' }), { target: { value: 'My question' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  await waitFor(() => expect(requests).toHaveLength(1));
  await act(async () => startupTimers[0]());
  fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
  await screen.findByText('A complete answer');
  await act(async () => release(new Response('[CONTENT] Old ghost reply\n[STREAM_END]')));
  expect(screen.queryByText('Old ghost reply')).not.toBeInTheDocument();
  expect(requests[1].turn_id).toBe(requests[0].turn_id);
});

it('allows deep research planning more time instead of starting the ordinary chat timer', async () => {
  mode = 'research';
  renderWithProviders(<App />);
  await screen.findByText('Earlier reply');
  await screen.findByRole('textbox', { name: 'Prompt input' });
  fireEvent.click(screen.getByRole('button', { name: 'Tools and options' }));
  fireEvent.click(screen.getByRole('menuitem', { name: 'Deep Research' }));
  fireEvent.change(screen.getByRole('textbox', { name: 'Prompt input' }), { target: { value: 'Research this' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  await screen.findByText('Research plan');
  expect(startupTimers).toHaveLength(0);
});

it('retries failed research using the same approved plan and turn', async () => {
  mode = 'research';
  renderWithProviders(<App />);
  await screen.findByText('Earlier reply');
  fireEvent.click(screen.getByRole('button', { name: 'Tools and options' }));
  fireEvent.click(screen.getByRole('menuitem', { name: 'Deep Research' }));
  fireEvent.change(screen.getByRole('textbox', { name: 'Prompt input' }), { target: { value: 'Research this' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Proceed with Research' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
  await screen.findByText('Completed research');
  expect(researchRequests).toHaveLength(2);
  expect(researchRequests[1]).toEqual(researchRequests[0]);
  expect(requests).toHaveLength(1);
});

it('keeps Retry available if cancellation has not yet released the server session', async () => {
  busyRetry = true;
  renderWithProviders(<App />);
  await screen.findByText('Earlier reply');
  fireEvent.change(screen.getByRole('textbox', { name: 'Prompt input' }), { target: { value: 'My question' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));
  await screen.findByText('The previous request is still ending. Retry shortly.');
  fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
  await screen.findByText('A complete answer');
  expect(requests[2].turn_id).toBe(requests[0].turn_id);
  expect(screen.getAllByText('My question')).toHaveLength(1);
});
