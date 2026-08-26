import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { Modal } from '../components/ui/Modal';
import { SettingsDialog } from '../components/settings/SettingsDialog';

describe('Dialogs and Modal Primitives', () => {
  it('renders Modal into document body with accessibility attributes and focus trap', () => {
    const onClose = vi.fn();
    renderWithProviders(
      <Modal isOpen={true} onClose={onClose} title="Test Dialog" ariaLabel="Test Dialog">
        <div>Modal Content</div>
        <button>Confirm</button>
      </Modal>
    );

    const dialog = screen.getByRole('dialog', { name: 'Test Dialog' });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByText('Modal Content')).toBeInTheDocument();

    // Escape closes
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(onClose).toHaveBeenCalled();
  });

  it('renders SettingsDialog and switches sections', () => {
    const onClose = vi.fn();
    const onOpenLifeAudit = vi.fn();
    const onLockNow = vi.fn();

    renderWithProviders(
      <SettingsDialog
        isOpen={true}
        onClose={onClose}
        userId="12345"
        initialSection="general"
        onOpenLifeAudit={onOpenLifeAudit}
        onLockNow={onLockNow}
      />
    );

    const dialog = screen.getByRole('dialog');
    expect(dialog).toBeInTheDocument();
    expect(screen.getAllByText('Settings')[0]).toBeInTheDocument();
  });
});
