import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { DailyCheckinCard } from '../components/DailyCheckinCard';
import { CalendarView } from '../components/Calendar';

describe('Workstream E — Daily Accountability & Life Ticker', () => {
  beforeEach(() => {
    vi.restoreAllMocks();

    global.fetch = vi.fn().mockImplementation((url: string | URL | Request) => {
      const urlStr = String(url);

      if (urlStr.includes('/api/checkin/ticker')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            current_time: '14:30:00',
            current_date: '2026-08-25',
            waketime: '07:30',
            bedtime: '23:30',
            phase: 'afternoon_sprint',
            phase_label: '🚀 Afternoon Execution',
            progress_pct: 45.5,
            seconds_remaining: 32400,
            time_left_label: '9h 0m remaining today',
            total_waking_hours: 16.0,
          }),
        });
      }

      if (urlStr.includes('/api/checkin/submit')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ status: 'success' }),
        });
      }

      if (urlStr.includes('/api/tracker/day')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            date: '2026-08-25',
            items: [],
            counts: { total: 0, done: 0, pending: 0, skipped: 0, missed: 0, unknown: 0 },
            completion_rate: 1.0,
          }),
        });
      }

      return Promise.resolve({ ok: true, json: async () => ({ tasks: [] }) });
    });
  });

  it('renders DailyCheckinCard and submits day rating', async () => {
    const onSubmitted = vi.fn();
    renderWithProviders(
      <DailyCheckinCard
        userId={12345}
        checkinType="evening"
        onSubmitted={onSubmitted}
      />
    );

    expect(screen.getByText(/Evening Close-out & Daily Rating/i)).toBeInTheDocument();
    expect(screen.getByText(/Day Rating:/i)).toBeInTheDocument();

    const submitBtn = screen.getByRole('button', { name: /Complete Check-in/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(onSubmitted).toHaveBeenCalled();
    });

    expect(screen.getByText(/EVENING CHECK-IN RECORDED/i)).toBeInTheDocument();
  });

  it('renders Life Ticker hero with phase, time remaining, and progress ring in CalendarView', async () => {
    renderWithProviders(<CalendarView userId={12345} />);

    await waitFor(() => {
      expect(screen.getByRole('region', { name: /Life Ticker/i })).toBeInTheDocument();
    });

    expect(screen.getByText(/🚀 Afternoon Execution/i)).toBeInTheDocument();
    expect(screen.getByText(/9h 0m remaining today/i)).toBeInTheDocument();
    expect(screen.getByText('46%')).toBeInTheDocument(); // 45.5 rounded
  });
});
