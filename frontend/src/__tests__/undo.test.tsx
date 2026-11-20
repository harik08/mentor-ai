import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { renderWithProviders } from './utils/renderWithProviders';
import type { Message } from '../types';

type Pending = { session: string; turn: string; signal: AbortSignal; controller: ReadableStreamDefaultController<Uint8Array> };
let pending: Pending[];
let undoFails: boolean;
let undos: { session: string; turn: string }[];
let histories: Map<string, Message[]>;

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});

beforeEach(() => {
  localStorage.clear();
  localStorage.setItem('mentor_authenticated', 'true');
  pending = []; undos = []; undoFails = false;
  histories = new Map(['chat-a', 'chat-b'].map(hash => [hash, [{ role: 'ai', content: `Previous reply ${hash}` }]]));
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.includes('/api/auth/session')) return json({ authenticated: true });
    if (url.includes('/api/chat/stream') || url.includes('/api/chat/research_execute')) {
      const body = JSON.parse(init?.body as string);
      if (body.message && body.session_hash !== 'temporary') histories.get(body.session_hash)?.push({ role: 'user', content: body.message, turn_id: body.turn_id });
      return new Response(new ReadableStream<Uint8Array>({
        start(controller) { pending.push({ session: body.session_hash, turn: body.turn_id, signal: init?.signal as AbortSignal, controller }); },
      }));
    }
    if (url.endsWith('/revert')) {
      const session = url.split('/sessions/')[1].split('/')[0];
      const turn = JSON.parse(init?.body as string).turn_id;
      undos.push({ session, turn });
      if (undoFails) return json({ detail: 'Undo unavailable' }, 400);
      histories.set(session, (histories.get(session) || []).filter(m => m.turn_id !== turn));
      return json({ status: 'undone', turn_id: turn });
    }
    if (url.includes('/history')) {
      const hash = url.split('/sessions/')[1].split('/')[0];
      return json({ history: histories.get(hash) || [] });
    }
    if (url.includes('/api/sessions?')) return json({ sessions: ['chat-a', 'chat-b'].map((hash, index) => ({
      id: index + 1, session_hash: hash, user_id: 12345, title: hash, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    })) });
    return json({});
  }));
});

async function send(text: string) {
  const count = pending.length;
  fireEvent.change(await screen.findByRole('textbox', { name: 'Prompt input' }), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
  await waitFor(() => expect(pending).toHaveLength(count + 1));
  return pending[count];
}

async function emit(request: Pending, text: string, close = false) {
  await act(async () => {
    request.controller.enqueue(new TextEncoder().encode(text));
    if (close) request.controller.close();
  });
}

async function switchChat(hash: string) {
  fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }));
  fireEvent.click(await screen.findByRole('button', { name: new RegExp(hash) }));
}

describe('Stop undoes its entire conversation turn', () => {
  it.each(['cancel plan', 'stop research'])('uses the original question turn ID to %s', async (action) => {
    renderWithProviders(<App />);
    await screen.findByText('Previous reply chat-a');
    fireEvent.click(screen.getByRole('button', { name: 'Tools and options' }));
    fireEvent.click(screen.getByRole('menuitem', { name: 'Deep Research' }));
    const planRequest = await send('Research my topic');
    await emit(planRequest, '[RESEARCH_PLAN] ' + JSON.stringify({ title: 'Topic plan', summary: 'Review the topic', sub_queries: ['Topic'] }), true);
    await screen.findByText('Topic plan');
    if (action === 'cancel plan') {
      fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    } else {
      fireEvent.click(screen.getByRole('button', { name: 'Proceed with Research' }));
      await waitFor(() => expect(pending).toHaveLength(2));
      expect(pending[1].turn).toBe(planRequest.turn);
      await emit(pending[1], '[CONTENT] Partial research');
      await screen.findByText('Partial research');
      fireEvent.click(screen.getByRole('button', { name: 'Stop generating' }));
    }
    await screen.findByRole('button', { name: 'Send message' });
    expect(undos[0]).toEqual({ session: 'chat-a', turn: planRequest.turn });
    expect(screen.queryByText('Research my topic', { selector: 'p' })).not.toBeInTheDocument();
    if (action === 'stop research') {
      expect(pending[1].signal.aborted).toBe(true);
      await emit(pending[1], ' Late research', true);
      expect(screen.queryByText(/Late research/)).not.toBeInTheDocument();
    }
  });

  it('cancels the selected session, preserves the other stream, and rejects late chunks', async () => {
    renderWithProviders(<App />);
    await screen.findByText('Previous reply chat-a');
    const a = await send('Undo message A');
    await emit(a, '[CONTENT] Partial A');
    await screen.findByText('Partial A');
    await switchChat('chat-b');
    await screen.findByText('Previous reply chat-b');
    const b = await send('Keep message B');
    await emit(b, '[CONTENT] Partial B');
    await switchChat('chat-a');
    await screen.findByText('Partial A');
    fireEvent.click(screen.getByRole('button', { name: 'Stop generating' }));
    await screen.findByRole('button', { name: 'Send message' });
    expect(undos).toEqual([{ session: 'chat-a', turn: a.turn }]);
    expect(a.signal.aborted).toBe(true);
    expect(b.signal.aborted).toBe(false);
    expect(screen.queryByText('Undo message A', { selector: 'p' })).not.toBeInTheDocument();
    expect(screen.queryByText('Partial A')).not.toBeInTheDocument();
    await emit(a, ' GHOST A\n[STREAM_END]', true);
    expect(screen.queryByText(/GHOST A/)).not.toBeInTheDocument();
    const next = await send('A replacement question');
    expect(next.turn).not.toBe(a.turn);
    await switchChat('chat-b');
    await screen.findByText('Partial B');
    await emit(b, ' finished\n[STREAM_END]', true);
    await screen.findByText('Partial B finished');
    await emit(next, '[CONTENT] Replacement reply\n[STREAM_END]', true);
  });

  it('shows a failed undo and allows retry without claiming the message was removed', async () => {
    renderWithProviders(<App />);
    await screen.findByText('Previous reply chat-a');
    const request = await send('Retry this undo');
    await emit(request, '[CONTENT] Partial retry');
    undoFails = true;
    fireEvent.click(screen.getByRole('button', { name: 'Stop generating' }));
    await screen.findByText('Undo unavailable');
    expect(screen.getByText('Retry this undo', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Stop generating' })).toBeInTheDocument();
    undoFails = false;
    fireEvent.click(screen.getByRole('button', { name: 'Stop generating' }));
    await screen.findByRole('button', { name: 'Send message' });
    expect(screen.queryByText('Retry this undo', { selector: 'p' })).not.toBeInTheDocument();
    expect(undos[0]).toEqual(undos[1]);
    await emit(request, ' Late retry reply', true);
    expect(screen.queryByText(/Late retry reply/)).not.toBeInTheDocument();
  });

  it('undoes a temporary turn while preserving previous temporary messages', async () => {
    renderWithProviders(<App />);
    await screen.findByText('Previous reply chat-a');
    fireEvent.click(screen.getByRole('button', { name: 'Start temporary chat' }));
    const old = await send('Earlier temporary question');
    await emit(old, '[CONTENT] Earlier temporary reply\n[STREAM_END]', true);
    await screen.findByText('Earlier temporary reply');
    const stopped = await send('Remove temporary question');
    await emit(stopped, '[CONTENT] Remove temporary reply');
    fireEvent.click(screen.getByRole('button', { name: 'Stop generating' }));
    await screen.findByRole('button', { name: 'Send message' });
    expect(screen.getByText('Earlier temporary question')).toBeInTheDocument();
    expect(screen.getByText('Earlier temporary reply')).toBeInTheDocument();
    expect(screen.queryByText('Remove temporary question', { selector: 'p' })).not.toBeInTheDocument();
    expect(undos[0]).toEqual({ session: 'temporary', turn: stopped.turn });
    await emit(stopped, ' Late temporary reply', true);
    const leaving = await send('Leaving temporary chat');
    fireEvent.click(screen.getByRole('button', { name: 'Exit temporary chat' }));
    await screen.findByText('Previous reply chat-a');
    expect(leaving.signal.aborted).toBe(true);
    expect(undos.at(-1)?.turn).toBe(leaving.turn);
    await emit(leaving, '[CONTENT] Late abandoned temporary reply', true);
    expect(screen.queryByText(/Late abandoned temporary reply/)).not.toBeInTheDocument();
  });
});
