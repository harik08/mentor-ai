import { it, expect, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { PortraitEditor } from '../components/settings/PortraitEditor';

it('shows what Mentor knows and saves edits one item per line', async () => {
  const writes: unknown[] = [];
  const notify = vi.fn();
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'PUT') {
      writes.push(JSON.parse(init.body as string));
      expect(new Headers(init.headers).get('X-Mentor-Request')).toBe('1');
    }
    const data = {
      portrait: { likes: ['Cricket'], dislikes: [] },
      sections: { likes: 'What they like and enjoy', dislikes: 'What they dislike or find unhelpful' },
      updated_at: '2026-11-21 10:00:00',
    };
    return new Response(JSON.stringify(url.endsWith('/api/portrait') ? data : {}), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }));
  renderWithProviders(<PortraitEditor onNotify={notify} />);
  const likes = await screen.findByRole('textbox', { name: 'What they like and enjoy' });
  expect(likes).toHaveValue('Cricket');
  fireEvent.change(screen.getByRole('textbox', { name: 'What they dislike or find unhelpful' }), { target: { value: 'Long lectures\n\n  Generic advice ' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save changes' }));
  await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'success' })));
  expect(writes).toEqual([{ portrait: { likes: ['Cricket'], dislikes: ['Long lectures', 'Generic advice'] } }]);
});
