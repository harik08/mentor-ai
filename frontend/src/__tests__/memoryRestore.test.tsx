import { it, expect, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { PersonalizationSection } from '../components/settings/sections/PersonalizationSection';

it('previews a saved memory version and submits its stale-edit guard only on restore', async () => {
  const notifications = vi.fn();
  const writes: Record<string, unknown>[] = [];
  const memories = { stable: [{ id: 2, content: 'Earlier career', confidence: 1, memory_type: 'stable' }], dynamic: [], pattern: [] };
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    let data: unknown = { memories: { stable: [], dynamic: [], pattern: [] } };
    let status = 200;
    if (url.endsWith('/api/memory-snapshots')) data = { version: 'a'.repeat(64), snapshots: [{ id: 9, created_at: '2026-10-08', memories }] };
    if (url.endsWith('/restore')) {
      writes.push(JSON.parse(init?.body as string));
      expect(new Headers(init?.headers).get('X-Mentor-Request')).toBe('1');
      status = 409;
      data = { detail: 'Memories changed. Refresh the preview before restoring.' };
    }
    return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
  }));
  renderWithProviders(<PersonalizationSection userId="12345" onOpenLifeAudit={() => {}} onNotify={notifications} />);
  fireEvent.click(screen.getByRole('button', { name: 'Browse saved memory versions' }));
  fireEvent.change(await screen.findByRole('combobox', { name: /Saved version/ }), { target: { value: '9' } });
  await screen.findByText('stable: Earlier career');
  expect(writes).toHaveLength(0);
  fireEvent.click(screen.getByRole('button', { name: 'Restore this preview' }));
  await waitFor(() => expect(notifications).toHaveBeenCalledWith(expect.objectContaining({ type: 'error', desc: 'Memories changed. Refresh the preview before restoring.' })));
  expect(writes).toEqual([{ snapshot_id: 9, version: 'a'.repeat(64) }]);
  expect(screen.getByText('stable: Earlier career')).toBeInTheDocument();
});
