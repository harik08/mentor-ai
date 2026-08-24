import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { Markdown } from '../components/chat/Markdown';
import MessageItem from '../components/chat/MessageItem';
import type { Message } from '../types';

describe('Phase F7 — Message v2 (Markdown, CodeBlock, Hover Actions & Security)', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('test_renders_gfm_table_and_headings: renders headings, lists, blockquotes, and GFM tables', () => {
    const md = `
# Main Header
## Sub Header
- List Item 1
- List Item 2

> This is a quote

| Column A | Column B |
| -------- | -------- |
| Data 1   | Data 2   |
`;
    render(<Markdown content={md} />);

    expect(screen.getByRole('heading', { level: 1, name: /Main Header/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 2, name: /Sub Header/i })).toBeInTheDocument();
    expect(screen.getByText('List Item 1')).toBeInTheDocument();
    expect(screen.getByText('List Item 2')).toBeInTheDocument();
    expect(screen.getByText('This is a quote')).toBeInTheDocument();

    // GFM Table
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('Column A')).toBeInTheDocument();
    expect(screen.getByText('Data 1')).toBeInTheDocument();
  });

  it('test_escapes_raw_html: security check ensures raw HTML tags are escaped and not rendered as active elements', () => {
    const malicious = `
Here is an image: <img src="x" onerror="alert(1)" alt="exploit" />
<script>window.pwned = true;</script>
`;
    const { container } = render(<Markdown content={malicious} />);

    // Must NOT contain an <img> element with the malicious attributes
    const img = container.querySelector('img[onerror]');
    expect(img).toBeNull();

    // Must NOT execute or render script elements
    const script = container.querySelector('script');
    expect(script).toBeNull();

    // Escaped text should be present
    expect(container.textContent).toContain('<img src="x" onerror="alert(1)" alt="exploit" />');
  });

  it('test_code_block_copy_writes_clipboard: code block shows language and writes to clipboard on copy click', async () => {
    const writeTextMock = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, {
      clipboard: {
        writeText: writeTextMock,
      },
    });

    const codeSnippet = `\`\`\`python
def calculate_velocity(distance, time):
    return distance / time
\`\`\``;

    render(<Markdown content={codeSnippet} />);

    expect(screen.getByText('python')).toBeInTheDocument();
    expect(screen.getByText(/calculate_velocity/)).toBeInTheDocument();

    const copyBtn = screen.getByRole('button', { name: /copy code/i });
    expect(copyBtn).toBeInTheDocument();

    await fireEvent.click(copyBtn);
    expect(writeTextMock).toHaveBeenCalledWith('def calculate_velocity(distance, time):\n    return distance / time');
  });

  it('test_thought_disclosure_toggles: expanding reasoning thought toggles disclosure', () => {
    const onToggleThought = vi.fn();
    const assistantMsg: Message = {
      role: 'ai',
      content: 'Here is your solution.',
      thought: 'Evaluating time complexity and memory constraints.',
    };

    render(
      <MessageItem
        msg={assistantMsg}
        index={0}
        currentSessionHash="chat_1"
        isThoughtOpen={false}
        onToggleThought={onToggleThought}
        onFeedback={vi.fn()}
        isSpeaking={false}
        onSpeakToggle={vi.fn()}
        onApproveTask={vi.fn()}
        onDeclineTask={vi.fn()}
      />
    );

    const toggleBtn = screen.getByRole('button', { name: /thought for a moment/i });
    expect(toggleBtn).toBeInTheDocument();

    fireEvent.click(toggleBtn);
    expect(onToggleThought).toHaveBeenCalledWith(0);
  });

  it('test_task_proposal_approve_calls_handler: clicking approve on task proposal invokes callback', () => {
    const onApproveTask = vi.fn();
    const msgWithTask: Message = {
      role: 'ai',
      content: 'Should we schedule this reminder?',
      task_proposal: {
        title: 'Review System Architecture PR',
        description: 'Review architecture docs and implementation details',
        schedule_time: '2026-08-25T18:00:00Z',
        auto_executed: false,
      },
      task_status: 'pending',
    };

    render(
      <MessageItem
        msg={msgWithTask}
        index={1}
        currentSessionHash="chat_1"
        isThoughtOpen={false}
        onToggleThought={vi.fn()}
        onFeedback={vi.fn()}
        isSpeaking={false}
        onSpeakToggle={vi.fn()}
        onApproveTask={onApproveTask}
        onDeclineTask={vi.fn()}
      />
    );

    expect(screen.getByText('Review System Architecture PR')).toBeInTheDocument();
    const approveBtn = screen.getByRole('button', { name: /approve/i });
    fireEvent.click(approveBtn);

    expect(onApproveTask).toHaveBeenCalledWith(1);
  });

  it('test_long_token_does_not_overflow: renders long unbroken tokens with markdown-content container', () => {
    const longUrl = 'https://example.com/very/long/path/with/deep/query/parameters/and/tokens/'.repeat(5);
    const { container } = render(<Markdown content={longUrl} />);

    const markdownDiv = container.querySelector('.markdown-content');
    expect(markdownDiv).toBeInTheDocument();
    expect(markdownDiv?.textContent).toContain('https://example.com');
  });
});
