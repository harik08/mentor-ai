import { beforeEach, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { renderWithProviders } from './utils/renderWithProviders';
import type { Message } from '../types';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});
let creates: { url: string; body: Record<string, unknown> }[];
let updates: Record<string, unknown>[];
let responseCode: number;
let savedId: number;
let pause: boolean;
let release: (response: Response) => void;
let displayedProposal: Message;
const proposal: Message = {
  id: 10, turn_id: 'turn-a', role: 'ai', content: 'Consider these options.', task_status: 'pending',
  task_proposal: { title: 'Stretch', description: '', schedule_time: '2026-10-08 09:00:00' },
  action_bridge: { suggested_goal_title: 'Learn Python', core_desire: '', category: 'General', timeline: 'long-term', status: 'pending' },
};

beforeEach(() => {
  localStorage.clear(); localStorage.setItem('mentor_authenticated', 'true');
  creates = []; updates = []; responseCode = 200; savedId = 7; pause = false;
  displayedProposal = structuredClone(proposal);
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.includes('/api/auth/session')) return json({ authenticated: true });
    if (url.includes('/api/tasks/check-in/')) {
      creates.push({ url, body: JSON.parse(init?.body as string) });
      return responseCode === 200 ? json({ task_status: 'responded' }) : json({ detail: 'Your response could not be saved' }, responseCode);
    }
    if (init?.method === 'POST' && (url.endsWith('/api/tasks/') || url.endsWith('/api/goals'))) {
      creates.push({ url, body: JSON.parse(init.body as string) });
      if (pause) return new Promise<Response>(resolve => { release = resolve; });
      return responseCode === 200 ? json({ task_id: savedId, goal_id: savedId }) : json({ detail: 'Could not save this action' }, responseCode);
    }
    if (url.endsWith('/api/messages/status')) {
      updates.push(JSON.parse(init?.body as string)); return json({ status: 'ok' });
    }
    if (url.includes('/history')) return json({ history: url.includes('chat-a') ? [displayedProposal] : [{ id: 20, role: 'ai', content: 'Other chat' }] });
    if (url.includes('/api/sessions?')) return json({ sessions: ['chat-a', 'chat-b'].map((hash, index) => ({
      id: index + 1, session_hash: hash, user_id: 12345, title: hash, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    })) });
    return json({});
  }));
});

it('saves reminder completion directly and keeps the card retryable on failure', async () => {
  displayedProposal.task_status = 'pending_checkin';
  displayedProposal.task_proposal = { ...displayedProposal.task_proposal!, task_id: 7, actions: ['Yes, completed', 'Not yet'] };
  responseCode = 400;
  renderWithProviders(<App />);
  // First App render in this file is slow under a parallel full run; same allowance as the action-plan test.
  fireEvent.click(await screen.findByRole('button', { name: 'Yes, completed' }, { timeout: 3000 }));
  await screen.findByText('Your response could not be saved', {}, { timeout: 3000 });
  expect(screen.getByRole('button', { name: 'Yes, completed' })).toBeInTheDocument();
  expect(updates).toHaveLength(0);
  responseCode = 200;
  fireEvent.click(screen.getByRole('button', { name: 'Yes, completed' }));
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Yes, completed' })).not.toBeInTheDocument());
  expect(creates[1]).toMatchObject({ url: expect.stringContaining('/api/tasks/check-in/10'), body: { action: 'Yes, completed' } });
  expect((fetch as ReturnType<typeof vi.fn>).mock.calls.some(([url]) => String(url).includes('/api/chat/stream'))).toBe(false);
});

it('asks for a new time before saving a postponed reminder', async () => {
  displayedProposal.task_status = 'pending_checkin';
  displayedProposal.task_proposal = { ...displayedProposal.task_proposal!, task_id: 7, actions: ['Postpone'] };
  renderWithProviders(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Postpone' }));
  expect(creates).toHaveLength(0);
  fireEvent.change(screen.getByLabelText('New reminder time (India time)'), { target: { value: '2030-01-10T09:00' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save new reminder time' }));
  await waitFor(() => expect(creates).toHaveLength(1));
  expect(creates[0].body).toEqual({ action: 'Postpone', new_schedule_time: '2030-01-10T09:00' });
});

it('adds an approved goal through the real route with its category and timeline', async () => {
  renderWithProviders(<App />);
  fireEvent.click(await screen.findByRole('button', { name: '+ Add to Action Plan' }, { timeout: 3000 }));
  await screen.findByText('Added "Learn Python" to Action Plan Goals!');
  expect(creates[0].url).toMatch(/\/api\/goals$/);
  expect(creates[0].body).toMatchObject({ title: 'Learn Python', category: 'General', timeline: 'long-term', checklist: [] });
  await waitFor(() => expect(updates[0]).toMatchObject({ message_id: 10, session_hash: 'chat-a', action_bridge_status: 'added' }));
});

it('shows a failed reminder approval and retries with the same durable key', async () => {
  responseCode = 500;
  renderWithProviders(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Approve' }));
  await screen.findByText('Could not save this action');
  expect(screen.queryByText(/Reminder Scheduled/)).not.toBeInTheDocument();
  expect(updates).toHaveLength(0);
  responseCode = 200;
  fireEvent.click(screen.getByRole('button', { name: 'Approve' }));
  await screen.findByText(/Reminder Scheduled/);
  expect(creates).toHaveLength(2);
  expect(creates[0].body.action_key).toBe('turn:turn-a:task');
  expect(creates[1].body.action_key).toBe(creates[0].body.action_key);
});

it('does not label a negative write ID as successful', async () => {
  savedId = -1;
  renderWithProviders(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Approve' }));
  await screen.findByText('The action was not confirmed as saved. Please retry.');
  expect(screen.queryByText(/Reminder Scheduled/)).not.toBeInTheDocument();
  expect(updates).toHaveLength(0);
});

it('blocks double clicks and persists a delayed approval to its original chat', async () => {
  pause = true;
  renderWithProviders(<App />);
  const approve = await screen.findByRole('button', { name: 'Approve' });
  fireEvent.click(approve); fireEvent.click(approve);
  await waitFor(() => expect(creates).toHaveLength(1));
  fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }));
  fireEvent.click(await screen.findByRole('button', { name: /chat-b/ }));
  await screen.findByText('Other chat');
  await act(async () => release(json({ task_id: 7 })));
  await waitFor(() => expect(updates[0]).toMatchObject({ message_id: 10, session_hash: 'chat-a', task_status: 'scheduled' }));
  expect(screen.getByText('Other chat')).toBeInTheDocument();
  expect(screen.queryByText(/Reminder Scheduled/)).not.toBeInTheDocument();
});
