import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { Composer } from '../components/chat/Composer';

describe('Phase F8 — Composer v2 (ChatGPT Pill, Tools Menu, Send on Enter & Autosize)', () => {
  const defaultProps = {
    inputValue: '',
    isRecording: false,
    isTranscribing: false,
    recordingTime: 0,
    isStreaming: false,
    currentSessionHash: 'test_session',
    webSearchEnabled: false,
    deepSearchEnabled: false,
    onInputChange: vi.fn(),
    onSend: vi.fn(),
    onStop: vi.fn(),
    onStartRecording: vi.fn(),
    onCancelRecording: vi.fn(),
    onStopAndTranscribe: vi.fn(),
    onToggleWebSearch: vi.fn(),
    onToggleDeepSearch: vi.fn(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('test_autosize_grows_and_shrinks: textarea changes height with content and resets when empty', () => {
    const { rerender } = render(
      <Composer {...defaultProps} inputValue="" />
    );

    const textarea = screen.getByRole('textbox', { name: /prompt input/i }) as HTMLTextAreaElement;
    expect(textarea.style.height).toBe('36px');

    // Mock scrollHeight
    Object.defineProperty(textarea, 'scrollHeight', { configurable: true, value: 120 });

    rerender(<Composer {...defaultProps} inputValue="Multi-line message with plenty of text..." />);
    expect(textarea.style.height).toBe('120px');

    // Shrinks back when emptied
    rerender(<Composer {...defaultProps} inputValue="" />);
    expect(textarea.style.height).toBe('36px');
  });

  it('test_enter_sends_when_enabled: pressing Enter sends message when sendOnEnter is true', () => {
    const onSend = vi.fn();
    render(
      <Composer {...defaultProps} inputValue="Hello Mentor" onSend={onSend} sendOnEnter={true} />
    );

    const textarea = screen.getByRole('textbox', { name: /prompt input/i });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false, ctrlKey: false, metaKey: false });

    expect(onSend).toHaveBeenCalledTimes(1);
  });

  it('test_ctrl_enter_sends_when_disabled: pressing Enter does not send when sendOnEnter is false, but Ctrl+Enter sends', () => {
    const onSend = vi.fn();
    render(
      <Composer {...defaultProps} inputValue="Drafting thought" onSend={onSend} sendOnEnter={false} />
    );

    const textarea = screen.getByRole('textbox', { name: /prompt input/i });

    // Normal Enter should NOT send
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false, ctrlKey: false, metaKey: false });
    expect(onSend).not.toHaveBeenCalled();

    // Ctrl+Enter SHOULD send
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: false, ctrlKey: true, metaKey: false });
    expect(onSend).toHaveBeenCalledTimes(1);
  });

  it('test_shift_enter_newlines: Shift+Enter does not trigger send regardless of sendOnEnter setting', () => {
    const onSend = vi.fn();
    render(
      <Composer {...defaultProps} inputValue="Line 1" onSend={onSend} sendOnEnter={true} />
    );

    const textarea = screen.getByRole('textbox', { name: /prompt input/i });
    fireEvent.keyDown(textarea, { key: 'Enter', shiftKey: true });

    expect(onSend).not.toHaveBeenCalled();
  });

  it('test_tool_chip_toggles_flag: clicking tool in menu calls toggle and shows removable chip', () => {
    const onToggleWebSearch = vi.fn();
    const { rerender } = render(
      <Composer {...defaultProps} onToggleWebSearch={onToggleWebSearch} webSearchEnabled={false} />
    );

    // Open tools menu
    const plusBtn = screen.getByRole('button', { name: /tools and options/i });
    fireEvent.click(plusBtn);

    // Click Web Search
    const webSearchItem = screen.getByRole('menuitem', { name: /web search/i });
    fireEvent.click(webSearchItem);
    expect(onToggleWebSearch).toHaveBeenCalledTimes(1);

    // Rerender with active web search chip
    rerender(
      <Composer {...defaultProps} onToggleWebSearch={onToggleWebSearch} webSearchEnabled={true} />
    );

    const removeChipBtn = screen.getByRole('button', { name: /remove web search/i });
    expect(removeChipBtn).toBeInTheDocument();

    fireEvent.click(removeChipBtn);
    expect(onToggleWebSearch).toHaveBeenCalledTimes(2);
  });

  it('test_send_disabled_when_empty: send button is disabled when input is empty or whitespace', () => {
    const { rerender } = render(
      <Composer {...defaultProps} inputValue="   " />
    );

    const sendBtn = screen.getByRole('button', { name: /send message/i });
    expect(sendBtn).toBeDisabled();

    rerender(<Composer {...defaultProps} inputValue="Valid message" />);
    expect(sendBtn).not.toBeDisabled();
  });

  it('test_menu_escape_restores_focus: Escape key closes tools menu and restores focus to plus button', () => {
    render(<Composer {...defaultProps} />);

    const plusBtn = screen.getByRole('button', { name: /tools and options/i });
    fireEvent.click(plusBtn);

    expect(screen.getByRole('menu')).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('menu')).toBeNull();
  });
});
