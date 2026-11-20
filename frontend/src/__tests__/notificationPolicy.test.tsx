import { beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, screen, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { NotificationsSection } from '../components/settings/sections/NotificationsSection';

vi.mock('../utils/push', () => ({
  getNotificationPermissionStatus: () => 'granted',
  subscribeUserToPush: vi.fn().mockResolvedValue(true),
}));

let paused: boolean;
let enabled: boolean;
let fail: boolean;
let saved: Record<string, unknown>[];
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });

beforeEach(() => {
  paused = true; enabled = false; fail = false; saved = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.includes('/api/settings/notifications')) {
      if (init?.method === 'PUT') {
        const payload = JSON.parse(init.body as string); saved.push(payload);
        if (fail) return json({ detail: 'Could not save' }, 500);
        if ('proactive_paused' in payload) paused = payload.proactive_paused;
        if ('push_enabled' in payload) enabled = payload.push_enabled;
        return json({ status: 'ok' });
      }
      return json({ quiet_start: '22:00', quiet_end: '08:00', max_per_day: 1, push_enabled: enabled, proactive_paused: paused });
    }
    return json([]);
  }));
});

it('loads saved opt-out and pause, then saves only the changed preference', async () => {
  const notify = vi.fn();
  const view = renderWithProviders(<NotificationsSection userId="12345" onNotify={notify} />);
  const pause = screen.getByRole('switch', { name: 'Pause proactive check-ins' });
  await waitFor(() => expect(pause).toHaveAttribute('aria-checked', 'true'));
  expect(screen.getByRole('switch', { name: 'Toggle web push notifications' })).toHaveAttribute('aria-checked', 'false');
  fireEvent.click(pause);
  await waitFor(() => expect(saved).toEqual([{ user_id: 12345, proactive_paused: false }]));
  expect(enabled).toBe(false);
  view.unmount();
  renderWithProviders(<NotificationsSection userId="12345" />);
  await waitFor(() => expect(screen.getByRole('switch', { name: 'Pause proactive check-ins' })).toHaveAttribute('aria-checked', 'false'));
});

it('does not claim success on a failed save and restores the saved pause state', async () => {
  const notify = vi.fn(); fail = true;
  renderWithProviders(<NotificationsSection userId="12345" onNotify={notify} />);
  const pause = screen.getByRole('switch', { name: 'Pause proactive check-ins' });
  await waitFor(() => expect(pause).toHaveAttribute('aria-checked', 'true'));
  fireEvent.click(pause);
  await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'error' })));
  await waitFor(() => expect(pause).toHaveAttribute('aria-checked', 'true'));
  expect(notify).not.toHaveBeenCalledWith(expect.objectContaining({ type: 'success' }));
});


it('does not report a successful test push when no device accepted it', async () => {
  const notify = vi.fn();
  renderWithProviders(<NotificationsSection userId="12345" onNotify={notify} />);
  await waitFor(() => expect(screen.getByRole('switch', { name: 'Pause proactive check-ins' })).toHaveAttribute('aria-checked', 'true'));
  fireEvent.click(screen.getByRole('button', { name: 'Send Test Notification' }));
  await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.objectContaining({ title: 'No Push Sent', type: 'info' })));
});
