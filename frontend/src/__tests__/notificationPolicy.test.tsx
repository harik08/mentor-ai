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

it('loads the saved opt-out and shows no check-in controls', async () => {
  renderWithProviders(<NotificationsSection userId="12345" />);
  const push = screen.getByRole('switch', { name: 'Toggle web push notifications' });
  await waitFor(() => expect(push).toHaveAttribute('aria-checked', 'false'));
  expect(screen.queryByRole('switch', { name: /check-in/i })).not.toBeInTheDocument();
  expect(saved).toEqual([]);
});

it('does not claim success on a failed save', async () => {
  const notify = vi.fn(); fail = true; enabled = true;
  renderWithProviders(<NotificationsSection userId="12345" onNotify={notify} />);
  await waitFor(() => expect(screen.getByRole('switch', { name: 'Toggle web push notifications' })).toHaveAttribute('aria-checked', 'true'));
  fireEvent.change(screen.getByLabelText('Quiet hours start'), { target: { value: '23:00' } });
  await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'error' })));
  expect(notify).not.toHaveBeenCalledWith(expect.objectContaining({ type: 'success' }));
});

it('does not report a successful test push when no device accepted it', async () => {
  const notify = vi.fn();
  renderWithProviders(<NotificationsSection userId="12345" onNotify={notify} />);
  enabled = false;
  await waitFor(() => expect(screen.getByRole('button', { name: 'Send Test Notification' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Send Test Notification' }));
  await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.objectContaining({ title: 'No Push Sent', type: 'info' })));
});
