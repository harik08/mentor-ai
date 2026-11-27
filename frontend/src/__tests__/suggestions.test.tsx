import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { SuggestionPrompt } from '../components/suggestions/SuggestionPrompt';
import { mergeSuggestions } from '../utils/suggestionsApi';
import type { Suggestion } from '../types';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});

const make = (over: Partial<Suggestion> = {}): Suggestion => ({
  id: 1, kind: 'goal', title: 'Run a 10k', why: 'You said you want to get fitter.', category: 'Health',
  due_date: '', time_of_day: '', goal_id: null, goal_title: '', status: 'pending',
  source_quote: '', created_at: '2026-11-28T10:00:00', result_id: null, result_type: null, ...over,
});

interface Call { method: string; path: string; body?: Record<string, unknown> }
let calls: Call[];
let failNext = false;

beforeEach(() => {
  calls = []; failNext = false;
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    calls.push({ method: (init?.method || 'GET').toUpperCase(), path: url.pathname, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (failNext) return json({ detail: 'Server said no' }, 500);
    return json({ suggestion: make({ status: 'accepted' }), goal_id: 5 });
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const setup = (list: Suggestion[]) => {
  const onResolved = vi.fn();
  const onNotify = vi.fn();
  render(<SuggestionPrompt suggestions={list} onResolved={onResolved} onNotify={onNotify} />);
  return { onResolved, onNotify };
};

describe('SuggestionPrompt', () => {
  it('shows the kicker, title, why and the goal a habit serves, with a counter', () => {
    setup([make({ id: 2, kind: 'habit', title: 'Run 20 minutes', goal_id: 9, goal_title: 'Run a 10k' }), make({ id: 3 })]);
    expect(screen.getByRole('region', { name: 'Mentor suggestion' })).toBeInTheDocument();
    expect(screen.getByText('Daily habit?')).toBeInTheDocument();
    expect(screen.getByText('Run 20 minutes')).toBeInTheDocument();
    expect(screen.getByText('You said you want to get fitter.')).toBeInTheDocument();
    expect(screen.getByText('for: Run a 10k')).toBeInTheDocument();
    expect(screen.getByText('1 of 2')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Add habit' })).toBeInTheDocument();
  });

  it('accepts as is, toasts, and announces goals:changed', async () => {
    const changed = vi.fn();
    window.addEventListener('goals:changed', changed);
    const { onResolved, onNotify } = setup([make()]);
    fireEvent.click(screen.getByRole('button', { name: 'Add goal' }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledWith(1));
    expect(calls[0]).toMatchObject({ method: 'POST', path: '/api/suggestions/1/accept', body: {} });
    expect(onNotify).toHaveBeenCalledWith('Goal added: Run a 10k', 'success');
    expect(changed).toHaveBeenCalled();
    window.removeEventListener('goals:changed', changed);
  });

  it('lets the owner edit title, kind and due date before adding', async () => {
    const { onResolved, onNotify } = setup([make()]);
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }));
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Run a half marathon' } });
    fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'task' } });
    fireEvent.change(screen.getByLabelText('Due date'), { target: { value: '2027-03-01' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save & add' }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledWith(1));
    expect(calls[0].body).toEqual({ title: 'Run a half marathon', kind: 'task', due_date: '2027-03-01' });
    expect(onNotify).toHaveBeenCalledWith('To-do added: Run a half marathon', 'success');
  });

  it('shows a time field for habits instead of a due date', () => {
    setup([make({ kind: 'habit', time_of_day: '07:00' })]);
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }));
    expect(screen.getByLabelText('Time')).toHaveValue('07:00');
    expect(screen.queryByLabelText('Due date')).toBeNull();
  });

  it('snoozes with Not now', async () => {
    const { onResolved } = setup([make()]);
    fireEvent.click(screen.getByRole('button', { name: 'Not now' }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledWith(1));
    expect(calls[0]).toMatchObject({ method: 'POST', path: '/api/suggestions/1/snooze' });
  });

  it('dismisses forever from the quiet link and plainly from the close button', async () => {
    const { onResolved } = setup([make()]);
    fireEvent.click(screen.getByRole('button', { name: "Don't suggest this" }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledTimes(1));
    expect(calls[0]).toMatchObject({ path: '/api/suggestions/1/dismiss', body: { forever: true } });
    fireEvent.click(screen.getByRole('button', { name: 'Close suggestion' }));
    await waitFor(() => expect(onResolved).toHaveBeenCalledTimes(2));
    expect(calls[1]).toMatchObject({ path: '/api/suggestions/1/dismiss', body: { forever: false } });
  });

  it('keeps the card and shows an error when the server fails', async () => {
    failNext = true;
    const { onResolved, onNotify } = setup([make()]);
    fireEvent.click(screen.getByRole('button', { name: 'Add goal' }));
    await waitFor(() => expect(onNotify).toHaveBeenCalledWith('Server said no', 'error'));
    expect(onResolved).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Add goal' })).toBeEnabled();
  });
});

describe('mergeSuggestions', () => {
  it('merges by id and drops anything no longer pending', () => {
    const merged = mergeSuggestions([make({ id: 1 }), make({ id: 2 })], [make({ id: 2, title: 'New' }), make({ id: 3 }), make({ id: 1, status: 'accepted' })]);
    expect(merged.map((s) => s.id)).toEqual([2, 3]);
    expect(merged[0].title).toBe('New');
  });
});
