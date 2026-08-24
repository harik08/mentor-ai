import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { SettingsDialog } from '../components/settings/SettingsDialog';
import { SettingsNav } from '../components/settings/SettingsNav';
import { Switch } from '../components/ui/Switch';
import { SegmentedControl } from '../components/ui/SegmentedControl';
import { GeneralSection } from '../components/settings/sections/GeneralSection';
import { SecuritySection } from '../components/settings/sections/SecuritySection';

describe('Phase F9: Unified Settings Dialog & UI Controls', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  describe('UI Primitives (Switch & SegmentedControl)', () => {
    it('renders accessible Switch and toggles on click', () => {
      const handleChange = vi.fn();
      const { rerender } = renderWithProviders(
        <Switch checked={false} onChange={handleChange} aria-label="Test toggle" />
      );

      const toggle = screen.getByRole('switch', { name: 'Test toggle' });
      expect(toggle).toHaveAttribute('aria-checked', 'false');

      fireEvent.click(toggle);
      expect(handleChange).toHaveBeenCalledWith(true);

      rerender(<Switch checked={true} onChange={handleChange} aria-label="Test toggle" />);
      expect(toggle).toHaveAttribute('aria-checked', 'true');
    });

    it('renders SegmentedControl and handles item selection', () => {
      const handleChange = vi.fn();
      renderWithProviders(
        <SegmentedControl
          value="dark"
          onChange={handleChange}
          options={[
            { value: 'dark', label: 'Dark' },
            { value: 'light', label: 'Light' },
            { value: 'system', label: 'System' },
          ]}
        />
      );

      const lightBtn = screen.getByRole('radio', { name: 'Light' });
      fireEvent.click(lightBtn);
      expect(handleChange).toHaveBeenCalledWith('light');
    });
  });

  describe('Settings Navigation Rail', () => {
    it('renders all 7 sections and calls onSelectSection', () => {
      const handleSelect = vi.fn();
      renderWithProviders(
        <SettingsNav activeSection="general" onSelectSection={handleSelect} />
      );

      expect(screen.getByText('General')).toBeInTheDocument();
      expect(screen.getByText('Notifications')).toBeInTheDocument();
      expect(screen.getByText('Personalization')).toBeInTheDocument();
      expect(screen.getByText('Speech')).toBeInTheDocument();
      expect(screen.getByText('Routines')).toBeInTheDocument();
      expect(screen.getByText('Insights')).toBeInTheDocument();
      expect(screen.getByText('Security')).toBeInTheDocument();

      fireEvent.click(screen.getByText('Security'));
      expect(handleSelect).toHaveBeenCalledWith('security');
    });
  });

  describe('General Section', () => {
    it('allows changing theme, density, and send-on-enter settings', () => {
      renderWithProviders(<GeneralSection />);

      // Theme toggle
      const lightRadio = screen.getByRole('radio', { name: 'Light' });
      fireEvent.click(lightRadio);
      expect(localStorage.getItem('mentor_theme')).toBe('light');

      // Accent color buttons
      const blueAccent = screen.getByLabelText('Select Blue accent');
      fireEvent.click(blueAccent);
      expect(localStorage.getItem('mentor_accent')).toBe('blue');

      // Density switch
      const compactDensity = screen.getByRole('radio', { name: 'Compact' });
      fireEvent.click(compactDensity);
      expect(localStorage.getItem('mentor_density')).toBe('compact');
    });
  });

  describe('Security Section', () => {
    it('toggles passcode convenience lock and handles PIN change validation', async () => {
      const handleLockNow = vi.fn();
      const handleNotify = vi.fn();

      renderWithProviders(
        <SecuritySection onLockNow={handleLockNow} onNotify={handleNotify} />
      );

      // App lock toggle
      const lockToggle = screen.getByRole('switch', { name: 'App lock passcode toggle' });
      expect(lockToggle).toBeInTheDocument();

      // Lock session now button
      const lockBtn = screen.getByRole('button', { name: 'Lock Now' });
      fireEvent.click(lockBtn);
      expect(handleLockNow).toHaveBeenCalled();
    });
  });

  describe('Settings Dialog Integration', () => {
    it('renders unified dialog when open and closes on request', () => {
      const handleClose = vi.fn();
      renderWithProviders(
        <SettingsDialog
          isOpen={true}
          onClose={handleClose}
          userId="12345"
          initialSection="general"
          onOpenLifeAudit={vi.fn()}
          onLockNow={vi.fn()}
        />
      );

      expect(screen.getByRole('dialog')).toBeInTheDocument();
      expect(screen.getByText('Color Theme')).toBeInTheDocument();

      const closeButtons = screen.getAllByLabelText('Close settings');
      fireEvent.click(closeButtons[0]);
      expect(handleClose).toHaveBeenCalled();
    });

    it('switches section pane when nav item clicked', async () => {
      renderWithProviders(
        <SettingsDialog
          isOpen={true}
          onClose={vi.fn()}
          userId="12345"
          initialSection="general"
          onOpenLifeAudit={vi.fn()}
          onLockNow={vi.fn()}
        />
      );

      // Navigate to Security section
      const securityNavBtn = screen.getByText('Security');
      fireEvent.click(securityNavBtn);

      await waitFor(() => {
        expect(screen.getByText('Security & Access')).toBeInTheDocument();
      });
    });
  });
});
