import { beforeEach, expect, it, vi } from 'vitest';
import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import App from '../App';
import { renderWithProviders } from './utils/renderWithProviders';

const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { 'Content-Type': 'application/json' },
});
let pages: number[];
let fail: boolean;
let pause: boolean;
let release: (response: Response) => void;
const older = { history: [{ id: 1, role: 'user', content: 'Archived question', archived: true }], has_more: false };

beforeEach(() => {
  localStorage.clear(); localStorage.setItem('mentor_authenticated', 'true');
  pages = []; fail = false; pause = false;
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.includes('/api/auth/session')) return Promise.resolve({ ok: true, json: async () => ({ authenticated: true }) } as Response);
    if (url.includes('/history')) {
      if (url.includes('before_id=')) {
        pages.push(Number(new URL(url, 'http://localhost').searchParams.get('before_id')));
        if (pause) return new Promise<Response>(resolve => { release = resolve; });
        if (fail) return json({ detail: 'Older history unavailable' }, 400);
        return json(older);
      }
      return url.includes('chat-a') ? json({ history: [{ id: 2, role: 'ai', content: 'Recent answer' }], has_more: true, next_before_id: 2 })
        : json({ history: [{ id: 3, role: 'ai', content: 'Other chat answer' }], has_more: false });
    }
    if (url.includes('/api/sessions?')) return json({ sessions: ['chat-a', 'chat-b'].map((hash, i) => ({
      id: i + 1, session_hash: hash, user_id: 12345, title: hash, created_at: new Date().toISOString(), updated_at: new Date().toISOString(),
    })) });
    return json({});
  }));
});

it('prepends archived messages chronologically and stops at the oldest page', async () => {
  renderWithProviders(<App />);
  await screen.findByText('Recent answer');
  fireEvent.click(await screen.findByRole('button', { name: 'Load older messages' }));
  await screen.findByText('Archived question');
  expect(pages).toEqual([2]);
  expect(screen.queryByRole('button', { name: 'Load older messages' })).not.toBeInTheDocument();
  const articles = screen.getAllByRole('article');
  expect(articles[0]).toHaveTextContent('Archived question');
  expect(articles[1]).toHaveTextContent('Recent answer');
});

it('keeps a failed page retryable without losing the current messages', async () => {
  fail = true;
  renderWithProviders(<App />);
  fireEvent.click(await screen.findByRole('button', { name: 'Load older messages' }));
  await screen.findByText('Older history unavailable');
  expect(screen.getByText('Recent answer')).toBeInTheDocument();
  fail = false;
  fireEvent.click(screen.getByRole('button', { name: 'Load older messages' }));
  await screen.findByText('Archived question');
  expect(pages).toEqual([2, 2]);
});

it('blocks overlapping page loads and ignores a page arriving after switching chats', async () => {
  pause = true;
  renderWithProviders(<App />);
  const button = await screen.findByRole('button', { name: 'Load older messages' });
  fireEvent.click(button); fireEvent.click(button);
  await waitFor(() => expect(pages).toEqual([2]));
  expect(screen.getByRole('button', { name: 'Loading older messages…' })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'Collapse sidebar' }));
  fireEvent.click(await screen.findByRole('button', { name: /chat-b/ }));
  await screen.findByText('Other chat answer');
  await act(async () => release(json(older)));
  expect(screen.queryByText('Archived question')).not.toBeInTheDocument();
  expect(screen.getByText('Other chat answer')).toBeInTheDocument();
});
