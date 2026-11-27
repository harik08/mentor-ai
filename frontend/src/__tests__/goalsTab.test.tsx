import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { GoalsTab } from '../components/game/GoalsTab';
import type { Goal, Suggestion } from '../types';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});
const goal = (over: Partial<Goal> = {}): Goal => ({
  id: 1, title: 'Run a 10k', category: 'Health', status: 'active', due_date: '2027-01-01', progress: 40,
  checklist: [], created_at: '2026-11-01', why: 'Feel stronger', source: 'user', paused_at: null,
  habits: [{ id: 3, title: 'Run', kind: 'habit', is_active: true }], ...over,
});
const proposal: Suggestion = {
  id: 7, kind: 'goal', title: 'Read more', why: 'You mentioned it.', category: 'General', due_date: '', time_of_day: '',
  goal_id: null, goal_title: '', status: 'pending', source_quote: '', created_at: '', result_id: null, result_type: null,
};

interface Call { method: string; path: string; body?: Record<string, unknown> }
let calls: Call[];
let goals: Goal[];
let proposals: Suggestion[];

beforeEach(() => {
  calls = []; proposals = [];
  goals = [goal(), goal({ id: 2, title: 'Mentor goal', source: 'mentor', habits: [] }), goal({ id: 3, title: 'Old idea', status: 'archived' })];
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    const method = (init?.method || 'GET').toUpperCase();
    calls.push({ method, path: url.pathname, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (method === 'GET' && url.pathname === '/api/goals') return json({ goals });
    const edited = /^\/api\/goals\/(\d+)$/.exec(url.pathname);
    if (method === 'PUT' && edited) goals = goals.map((g) => (g.id === Number(edited[1]) ? { ...g, ...JSON.parse(String(init?.body)) } : g));
    if (method === 'GET' && url.pathname === '/api/suggestions') return json(proposals);
    const answered = /^\/api\/suggestions\/(\d+)\//.exec(url.pathname);
    if (answered) proposals = proposals.filter((item) => item.id !== Number(answered[1]));
    return json({ ok: true });
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const renderTab = () => {
  const onNotify = vi.fn();
  render(<GoalsTab version="v" onNotify={onNotify} />);
  return onNotify;
};
const puts = () => calls.filter((c) => c.method === 'PUT');

describe('Goals tab', () => {
  it('groups goals and shows why, habit count, mentor badge and a collapsed Abandoned group', async () => {
    renderTab();
    const active = await screen.findByRole('region', { name: 'Active' });
    expect(within(active).getByText('Run a 10k')).toBeInTheDocument();
    expect(within(active).getAllByText('Feel stronger').length).toBeGreaterThan(0);
    expect(within(active).getByText('1 habit')).toBeInTheDocument();
    expect(within(active).getByText('Mentor')).toBeInTheDocument();
    expect(screen.queryByText('Old idea')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Abandoned/ }));
    expect(screen.getByText('Old idea')).toBeInTheDocument();
  });

  it('pauses and resumes through PUT /api/goals/{id}', async () => {
    const notify = renderTab();
    fireEvent.click(await screen.findByRole('button', { name: 'Pause Run a 10k' }));
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(puts()[0]).toMatchObject({ path: '/api/goals/1', body: { status: 'paused' } });
    expect(notify).toHaveBeenCalledWith('Goal paused: Run a 10k', 'success');
    await waitFor(() => expect(screen.getByText('Paused — habits are on hold')).toBeInTheDocument());
    fireEvent.click(screen.getByRole('button', { name: 'Resume Run a 10k' }));
    await waitFor(() => expect(puts()).toHaveLength(2));
    expect(puts()[1].body).toEqual({ status: 'active' });
  });

  it('edits title, why, due date and category', async () => {
    renderTab();
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Run a 10k' }));
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Run a 5k' } });
    fireEvent.change(screen.getByLabelText('Why it matters'), { target: { value: 'Energy' } });
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2027-02-02' } });
    fireEvent.change(screen.getByLabelText('Category'), { target: { value: 'Fitness' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(puts()[0]).toMatchObject({ path: '/api/goals/1', body: { title: 'Run a 5k', why: 'Energy', due_date: '2027-02-02', category: 'Fitness' } });
  });

  it('asks before abandoning, and then archives', async () => {
    renderTab();
    fireEvent.click(await screen.findByRole('button', { name: 'Abandon Run a 10k' }));
    expect(puts()).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Yes, abandon it' }));
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(puts()[0]).toMatchObject({ path: '/api/goals/1', body: { status: 'archived' } });
  });

  it('completes after confirmation and deletes an abandoned goal after confirmation', async () => {
    renderTab();
    fireEvent.click(await screen.findByRole('button', { name: 'Complete Run a 10k' }));
    fireEvent.click(screen.getByRole('button', { name: 'Yes, complete it' }));
    await waitFor(() => expect(puts()).toHaveLength(1));
    expect(puts()[0].body).toEqual({ status: 'completed', progress: 100 });
    fireEvent.click(screen.getByRole('button', { name: /Abandoned/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Delete Old idea' }));
    fireEvent.click(screen.getByRole('button', { name: 'Yes, delete it' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/api/goals/3')).toBe(true));
  });

  it('adds a goal from the inline form', async () => {
    renderTab();
    await screen.findByRole('region', { name: 'Active' });
    fireEvent.click(screen.getAllByRole('button', { name: 'Add goal' })[0]);
    fireEvent.change(screen.getByLabelText('Goal'), { target: { value: 'Learn guitar' } });
    fireEvent.click(screen.getAllByRole('button', { name: 'Add goal' }).at(-1)!);
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/api/goals')).toBe(true));
    expect(calls.find((c) => c.method === 'POST')!.body).toMatchObject({ title: 'Learn guitar' });
  });

  it('lists mentor proposals and accepts or dismisses them', async () => {
    proposals = [proposal, { ...proposal, id: 8, kind: 'task', title: 'Call mum' }];
    renderTab();
    const section = await screen.findByRole('region', { name: "Mentor's proposals" });
    fireEvent.click(within(section).getByRole('button', { name: 'Add goal: Read more' }));
    await waitFor(() => expect(calls.some((c) => c.path === '/api/suggestions/7/accept')).toBe(true));
    fireEvent.click(await within(section).findByRole('button', { name: 'Dismiss proposal Call mum' }));
    await waitFor(() => expect(calls.find((c) => c.path === '/api/suggestions/8/dismiss')?.body).toEqual({ forever: false }));
    await waitFor(() => expect(screen.queryByRole('region', { name: "Mentor's proposals" })).toBeNull());
  });
});
