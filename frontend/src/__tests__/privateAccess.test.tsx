import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { PasscodeGate } from '../components/PasscodeGate';
import { GoalReview } from '../components/GoalReview';
import { renderWithProviders } from './utils/renderWithProviders';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
beforeEach(() => { localStorage.clear(); vi.restoreAllMocks(); });

it('a forged browser flag cannot unlock the app or start private data requests', async () => {
  localStorage.setItem('mentor_authenticated', 'true');
  const fetch = vi.fn(async () => json({ authenticated: false }));
  vi.stubGlobal('fetch', fetch);
  renderWithProviders(<App />);
  await screen.findByRole('button', { name: 'Sign in' });
  expect(fetch.mock.calls).toHaveLength(1);
  expect(screen.queryByRole('textbox', { name: 'Prompt input' })).not.toBeInTheDocument();
});

it('login uses the server with the cookie and cross-site guard, and keeps failures visible', async () => {
  const success = vi.fn();
  const fetch = vi.fn(async () => json({ detail: 'Incorrect password.' }, 401));
  vi.stubGlobal('fetch', fetch);
  renderWithProviders(<PasscodeGate onSuccess={success} />);
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'a-password' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  await screen.findByRole('alert');
  expect(success).not.toHaveBeenCalled();
  const init = (fetch.mock.calls as unknown as [string, RequestInit][])[0][1];
  expect(new Headers(init.headers).get('X-Mentor-Request')).toBe('1');
  expect(init.credentials).toBe('include');
  fetch.mockImplementation(async () => json({ authenticated: true }));
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
  await waitFor(() => expect(success).toHaveBeenCalledOnce());
});

it('goal suggestions stay proposals until the owner confirms the selected IDs', async () => {
  const confirms: unknown[] = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/suggestions')) return json({ suggestions: [{ id: 2, reason: 'A recent commitment.' }], source: 'mentor' });
    if (url.endsWith('/confirm')) { confirms.push(JSON.parse(init?.body as string)); return json({ status: 'reviewed' }); }
    return json({ needs_review: true, version: 'a'.repeat(64), goals: Array.from({ length: 12 }, (_, index) => ({ id: index + 1, title: `Focus ${index + 1}`, progress: 0 })) });
  }));
  renderWithProviders(<GoalReview />);
  await screen.findByRole('dialog');
  fireEvent.click(screen.getByRole('button', { name: 'Ask mentor for suggestions' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Select suggested goals' }));
  expect(confirms).toHaveLength(0);
  fireEvent.click(screen.getByRole('button', { name: 'Confirm selection' }));
  await waitFor(() => expect(confirms).toEqual([{ selected_ids: [2], version: 'a'.repeat(64) }]));
});
