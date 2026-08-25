import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent, screen } from '@testing-library/react';
import { useHotkeys, parseHotkeyCombo } from '../hooks/useHotkeys';

const TestComponent = ({ onAction, onEscape }: { onAction: (name: string) => void; onEscape?: () => void }) => {
  useHotkeys({
    'mod+k': () => onAction('command_palette'),
    'mod+shift+o': () => onAction('new_chat'),
    'mod+shift+s': () => onAction('toggle_sidebar'),
    'mod+,': () => onAction('open_settings'),
    'mod+/': () => onAction('open_shortcuts'),
    'esc': () => onEscape?.(),
    'shift+esc': () => onAction('focus_composer'),
  });

  return (
    <div>
      <input data-testid="test-input" placeholder="type here" />
      <textarea data-testid="test-textarea" placeholder="textarea here" />
      <button data-testid="test-btn">Click me</button>
    </div>
  );
};

describe('Phase F11 — Hotkeys Hook & Global Shortcuts (useHotkeys)', () => {
  it('test_parse_hotkey_combo: parses modifiers and keys properly', () => {
    const eModK = new KeyboardEvent('keydown', { key: 'k', metaKey: true });
    expect(parseHotkeyCombo(eModK)).toBe('mod+k');

    const eShiftO = new KeyboardEvent('keydown', { key: 'o', ctrlKey: true, shiftKey: true });
    expect(parseHotkeyCombo(eShiftO)).toBe('mod+shift+o');

    const eEsc = new KeyboardEvent('keydown', { key: 'Escape' });
    expect(parseHotkeyCombo(eEsc)).toBe('esc');
  });

  it('test_triggers_mod_k_for_command_palette', () => {
    const onAction = vi.fn();
    render(<TestComponent onAction={onAction} />);

    fireEvent.keyDown(window, { key: 'k', ctrlKey: true });
    expect(onAction).toHaveBeenCalledWith('command_palette');
  });

  it('test_triggers_mod_shift_o_for_new_chat', () => {
    const onAction = vi.fn();
    render(<TestComponent onAction={onAction} />);

    fireEvent.keyDown(window, { key: 'o', ctrlKey: true, shiftKey: true });
    expect(onAction).toHaveBeenCalledWith('new_chat');
  });

  it('test_triggers_mod_comma_for_settings', () => {
    const onAction = vi.fn();
    render(<TestComponent onAction={onAction} />);

    fireEvent.keyDown(window, { key: ',', metaKey: true });
    expect(onAction).toHaveBeenCalledWith('open_settings');
  });

  it('test_triggers_mod_slash_for_shortcuts', () => {
    const onAction = vi.fn();
    render(<TestComponent onAction={onAction} />);

    fireEvent.keyDown(window, { key: '/', ctrlKey: true });
    expect(onAction).toHaveBeenCalledWith('open_shortcuts');
  });

  it('test_escape_key_fires_even_when_inside_input', () => {
    const onAction = vi.fn();
    const onEscape = vi.fn();
    render(<TestComponent onAction={onAction} onEscape={onEscape} />);

    const input = screen.getByTestId('test-input');
    input.focus();
    fireEvent.keyDown(input, { key: 'Escape' });

    expect(onEscape).toHaveBeenCalledTimes(1);
  });

  it('test_ignores_plain_keys_while_typing', () => {
    const onAction = vi.fn();
    render(<TestComponent onAction={onAction} />);

    const input = screen.getByTestId('test-input');
    input.focus();
    fireEvent.keyDown(input, { key: 'k' }); // no ctrl/meta modifier

    expect(onAction).not.toHaveBeenCalled();
  });
});
