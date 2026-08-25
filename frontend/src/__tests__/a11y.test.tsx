import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { CommandPalette } from '../components/layout/CommandPalette';
import { ShortcutsDialog } from '../components/layout/ShortcutsDialog';

describe('Phase F11 — Accessibility & Modal Helpers (a11y)', () => {
  it('test_command_palette_renders_and_navigates_items', () => {
    const onSelectSession = vi.fn();
    const onNewChat = vi.fn();
    const onNewTemporaryChat = vi.fn();
    const onOpenSettings = vi.fn();
    const onClose = vi.fn();

    render(
      <CommandPalette
        isOpen={true}
        onClose={onClose}
        sessions={[
          { id: 1, user_id: 12345, session_hash: 'sess1', title: 'Unique Project Discussion', created_at: '2026-08-25T10:00:00Z', updated_at: '2026-08-25T10:00:00Z' },
        ]}
        onSelectSession={onSelectSession}
        onNewChat={onNewChat}
        onNewTemporaryChat={onNewTemporaryChat}
        onOpenSettings={onOpenSettings}
      />
    );

    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/search commands/i)).toBeInTheDocument();

    // Filter by query
    const input = screen.getByPlaceholderText(/search commands/i);
    fireEvent.change(input, { target: { value: 'Unique Project' } });

    expect(screen.getByText('Unique Project Discussion')).toBeInTheDocument();

    // Press Enter to select the top filtered command
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(onSelectSession).toHaveBeenCalledWith('sess1');
    expect(onClose).toHaveBeenCalled();
  });

  it('test_shortcuts_dialog_renders_and_closes', () => {
    const onClose = vi.fn();
    render(<ShortcutsDialog isOpen={true} onClose={onClose} />);

    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Keyboard shortcuts' })).toBeInTheDocument();
    expect(screen.getByText('Open command palette')).toBeInTheDocument();

    const closeBtn = screen.getByLabelText('Close keyboard shortcuts dialog');
    fireEvent.click(closeBtn);
    expect(onClose).toHaveBeenCalled();
  });
});
