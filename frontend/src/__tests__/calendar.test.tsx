import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { CalendarDialog, CalendarView } from '../components/Calendar';

describe('Calendar & Daily Task Tracker', () => {
  beforeEach(() => {
    vi.restoreAllMocks();

    // Mock global fetch for tracker, tasks, and goals
    global.fetch = vi.fn().mockImplementation((url: string, _options?: RequestInit) => {
      const urlStr = String(url);

      if (urlStr.includes('/api/tracker/day')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            date: '2026-08-25',
            items: [
              {
                instance_id: 101,
                commitment_id: 1,
                title: 'Morning Deep Work',
                description: 'Focus on core system architecture',
                due_time: '09:00',
                status: 'pending',
                kind: 'habit',
                source: 'user',
                streak: 4,
                longest_streak: 7,
                goal_title: 'System Mastery',
              },
              {
                instance_id: 102,
                commitment_id: 2,
                title: 'Evening Run',
                description: '5km cardio',
                due_time: '18:00',
                status: 'done',
                kind: 'habit',
                source: 'user',
                streak: 2,
                longest_streak: 5,
              },
            ],
            counts: {
              total: 2,
              done: 1,
              pending: 1,
              skipped: 0,
              missed: 0,
              unknown: 0,
            },
            completion_rate: 0.5,
          }),
        } as Response);
      }

      if (urlStr.includes('/api/tracker/instances/') && urlStr.includes('/status')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ status: 'ok' }),
        } as Response);
      }

      if (urlStr.includes('/api/tasks/')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            tasks: [
              {
                id: 1,
                title: 'AI Evening Check-in',
                description: 'Review day progress',
                schedule_time: '2026-08-25 20:00:00',
                is_completed: 0,
              },
            ],
          }),
        } as Response);
      }

      if (urlStr.includes('/api/goals')) {
        return Promise.resolve({
          ok: true,
          json: async () => [
            {
              id: 1,
              title: 'System Mastery',
              category: 'learning',
              status: 'active',
              progress: 40,
            },
          ],
        } as Response);
      }

      return Promise.resolve({
        ok: true,
        json: async () => ({ status: 'ok' }),
      } as Response);
    });
  });

  it('renders daily task tracker with date strip, pending and completed tasks', async () => {
    renderWithProviders(<CalendarView userId={12345} />);

    // Wait for items to load
    await waitFor(() => {
      expect(screen.getByText('Morning Deep Work')).toBeInTheDocument();
      expect(screen.getByText('Evening Run')).toBeInTheDocument();
    });

    // Check streak and goal tags
    expect(screen.getByText('🔥 4d')).toBeInTheDocument();
    expect(screen.getByText('🎯 Goal: System Mastery')).toBeInTheDocument();
    expect(screen.getByText('1 of 2 completed (50%)')).toBeInTheDocument();
  });

  it('toggles task status to done on check click', async () => {
    renderWithProviders(<CalendarView userId={12345} />);

    await waitFor(() => {
      expect(screen.getByText('Morning Deep Work')).toBeInTheDocument();
    });

    const completeBtn = screen.getByLabelText('Complete Morning Deep Work');
    fireEvent.click(completeBtn);

    expect(global.fetch).toHaveBeenCalledWith(
      expect.stringContaining('/api/tracker/instances/101/status'),
      expect.objectContaining({
        method: 'POST',
        body: JSON.stringify({ status: 'done' }),
      })
    );
  });

  it('switches between Daily Tasks and Scheduled Reminders tabs', async () => {
    renderWithProviders(<CalendarView userId={12345} />);

    await waitFor(() => {
      expect(screen.getByText('Daily Tasks & Habits')).toBeInTheDocument();
    });

    // Switch to Scheduled tab
    const scheduledTab = screen.getByRole('button', { name: /Scheduled Reminders/i });
    fireEvent.click(scheduledTab);

    await waitFor(() => {
      expect(screen.getByText('AI Evening Check-in')).toBeInTheDocument();
      expect(screen.getByText('Upcoming AI Mentor Reminders')).toBeInTheDocument();
    });
  });

  it('opens and renders inside CalendarDialog modal', () => {
    const handleClose = vi.fn();
    renderWithProviders(
      <CalendarDialog isOpen={true} onClose={handleClose} userId={12345} />
    );

    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText('Daily Task & Calendar Hub')).toBeInTheDocument();
  });
});
