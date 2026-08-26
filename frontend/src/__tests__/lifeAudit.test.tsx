import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { LifeAuditWizard } from '../components/LifeAuditWizard';

describe('LifeAuditWizard (Focus Profile Setup)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    global.fetch = vi.fn().mockImplementation((url: string | URL | Request) => {
      const urlStr = String(url);
      if (urlStr.includes('/api/audit/status')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({
            audit: {
              sleep_bedtime: '23:00',
              sleep_waketime: '07:00',
              primary_distractions: ['Social Media / Reels'],
              hours_lost_daily: 2.0,
              core_goals: ['Goal 1', 'Goal 2', 'Goal 3'],
              friction_pattern: 'Procrastination and late-night scrolling',
              authority_accepted: true
            }
          })
        });
      }
      if (urlStr.includes('/api/audit/submit')) {
        return Promise.resolve({
          ok: true,
          json: async () => ({ status: 'ok' })
        });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });
  });

  it('renders all 5 step tabs and navigates between steps', async () => {
    const onComplete = vi.fn();
    renderWithProviders(<LifeAuditWizard userId={12345} onComplete={onComplete} isModal={true} />);

    await waitFor(() => {
      expect(screen.getByText(/PERSONALIZE YOUR AI MENTOR/i)).toBeInTheDocument();
    });

    // Step 1 is active
    expect(screen.getByText(/1\. Daily Schedule & Sleep Rhythm/i)).toBeInTheDocument();

    // Click tab 2 (Distractions)
    const tab2 = screen.getByRole('tab', { name: /Distractions/i });
    fireEvent.click(tab2);

    expect(screen.getByText(/2\. Friction & Time Drains/i)).toBeInTheDocument();
  });

  it('allows keyboard selection on Step 4 friction radio options', async () => {
    const onComplete = vi.fn();
    renderWithProviders(<LifeAuditWizard userId={12345} onComplete={onComplete} isModal={true} />);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /Friction/i })).toBeInTheDocument();
    });

    const tab4 = screen.getByRole('tab', { name: /Friction/i });
    fireEvent.click(tab4);

    const radioGroup = screen.getByRole('radiogroup', { name: /Behavioral friction patterns/i });
    expect(radioGroup).toBeInTheDocument();

    const radios = screen.getAllByRole('radio');
    expect(radios.length).toBeGreaterThan(0);

    // Select second option with Enter key
    fireEvent.keyDown(radios[1], { key: 'Enter' });
    expect(radios[1]).toHaveAttribute('aria-checked', 'true');
  });

  it('shows error banner on failed submit and does not call onComplete', async () => {
    global.fetch = vi.fn().mockImplementation((url: string | URL | Request) => {
      const urlStr = String(url);
      if (urlStr.includes('/api/audit/status')) {
        return Promise.resolve({ ok: true, json: async () => ({ audit: null }) });
      }
      if (urlStr.includes('/api/audit/submit')) {
        return Promise.resolve({
          ok: false,
          json: async () => ({ detail: 'Database error' })
        });
      }
      return Promise.resolve({ ok: true, json: async () => ({}) });
    });

    const onComplete = vi.fn();
    renderWithProviders(<LifeAuditWizard userId={12345} onComplete={onComplete} isModal={true} />);

    // Go to step 5
    const tab5 = screen.getByRole('tab', { name: /Style/i });
    fireEvent.click(tab5);

    const submitBtn = screen.getByRole('button', { name: /Save Profile/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeInTheDocument();
    });

    expect(onComplete).not.toHaveBeenCalled();
  });
});
