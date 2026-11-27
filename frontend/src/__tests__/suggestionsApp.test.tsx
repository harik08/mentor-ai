import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { renderWithProviders } from './utils/renderWithProviders';
import type { Suggestion } from '../types';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});
const suggestion: Suggestion = {
  id: 11, kind: 'habit', title: 'Walk after dinner', why: 'You said evenings drag.', category: 'Health',
  due_date: '', time_of_day: '19:30', goal_id: null, goal_title: '', status: 'pending',
  source_quote: '', created_at: '2026-11-28T10:00:00', result_id: null, result_type: null,
};
let chatBodies: Record<string, unknown>[];
let history: { id: number; role: string; content: string }[];
let pendingList: Suggestion[];
let openerText: string | null;
let streamBody: string;

beforeEach(() => {
  localStorage.clear(); localStorage.setItem('mentor_authenticated', 'true');
  chatBodies = []; history = []; pendingList = []; openerText = null;
  streamBody = 'event: token\ndata: "Tell me more."\n\nevent: done\ndata: null\n\n';
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.includes('/api/auth/session')) return json({ authenticated: true });
    if (url.includes('/api/chat/stream')) {
      chatBodies.push(JSON.parse(init?.body as string));
      return new Response(streamBody, { headers: { 'X-Mentor-Stream': 'events' } });
    }
    if (url.includes('/api/conversation/opener')) {
      return openerText ? json({ text: openerText, day: '2026-11-28', part: 'evening' }) : json({ detail: 'nope' }, 500);
    }
    if (url.includes('/api/suggestions')) return json(pendingList);
    if (url.includes('/history')) return json({ history });
    if (url.includes('/api/sessions?')) return json({ sessions: [{ id: 1, session_hash: 'chat', title: 'chat', user_id: 12345 }] });
    return json({});
  }));
});

const send = async (text: string) => {
  fireEvent.change(await screen.findByRole('textbox', { name: 'Prompt input' }), { target: { value: text } });
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }));
};

it('pops up a suggestion from the stream event after the reply, and answers it', async () => {
  streamBody = `event: token\ndata: "Tell me more."\n\nevent: suggestions\ndata: ${JSON.stringify({ suggestions: [suggestion] })}\n\nevent: done\ndata: null\n\n`;
  renderWithProviders(<App />);
  await send('I get so tired in the evenings');
  const card = await screen.findByRole('region', { name: 'Mentor suggestion' }, { timeout: 4000 });
  expect(card).toHaveTextContent('Walk after dinner');
  expect(screen.getByRole('button', { name: 'Add habit' })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Add habit' }));
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Mentor suggestion' })).not.toBeInTheDocument());
  expect((fetch as ReturnType<typeof vi.fn>).mock.calls.some(([url]) => String(url).includes('/api/suggestions/11/accept'))).toBe(true);
});

it('shows pending suggestions fetched when the app loads', async () => {
  history = [{ id: 1, role: 'ai', content: 'Earlier reply' }];
  pendingList = [suggestion];
  renderWithProviders(<App />);
  expect(await screen.findByRole('region', { name: 'Mentor suggestion' }, { timeout: 4000 })).toHaveTextContent('Walk after dinner');
});

it('shows the day opener on the welcome screen and sends it with the first message only', async () => {
  openerText = 'Hey, how did the interview go today?';
  renderWithProviders(<App />);
  expect(await screen.findByText(openerText, {}, { timeout: 4000 })).toBeInTheDocument();
  expect(screen.getByText('Talk it through')).toBeInTheDocument();
  await send('It went well');
  await waitFor(() => expect(chatBodies).toHaveLength(1));
  expect(chatBodies[0]).toMatchObject({ message: 'It went well', opener: openerText });
  // The opener reads as the first mentor message in the transcript.
  expect(await screen.findByText(openerText)).toBeInTheDocument();
  await screen.findByText('Tell me more.');
  history = [{ id: 1, role: 'ai', content: openerText }];
  await send('A second thing');
  await waitFor(() => expect(chatBodies).toHaveLength(2));
  expect(chatBodies[1]).not.toHaveProperty('opener');
});

it('falls back to the generic title when no opener loads', async () => {
  renderWithProviders(<App />);
  expect(await screen.findByText(/What's on your mind/)).toBeInTheDocument();
  await send('hello');
  await waitFor(() => expect(chatBodies).toHaveLength(1));
  expect(chatBodies[0]).not.toHaveProperty('opener');
});
