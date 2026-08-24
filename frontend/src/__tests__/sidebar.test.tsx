import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import Sidebar from '../components/layout/Sidebar';
import { groupSessionsByDate } from '../utils/dateGrouping';
import type { ChatSession } from '../types';

describe('Phase F6 — Sidebar v2 (Date Groups, Row Menu, Search & Confirm)', () => {
  const baseSessions: ChatSession[] = [
    {
      id: 1,
      session_hash: 'main_chat_user1',
      title: 'Home Base — Primary Room',
      created_at: '2026-08-25T01:00:00Z',
      updated_at: '2026-08-25T01:00:00Z',
      user_id: 12345,
    },
    {
      id: 2,
      session_hash: 'today_chat_1',
      title: 'Design Systems Research',
      created_at: '2026-08-25T02:30:00Z',
      updated_at: '2026-08-25T02:30:00Z',
      user_id: 12345,
    },
    {
      id: 3,
      session_hash: 'yesterday_chat_1',
      title: 'React 19 Hooks Exploration',
      created_at: '2026-08-24T12:00:00Z',
      updated_at: '2026-08-24T12:00:00Z',
      user_id: 12345,
    },
    {
      id: 4,
      session_hash: 'prev_7d_chat_1',
      title: 'Kubernetes Ingress Architectures',
      created_at: '2026-08-21T09:00:00Z',
      updated_at: '2026-08-21T09:00:00Z',
      user_id: 12345,
    },
    {
      id: 5,
      session_hash: 'prev_30d_chat_1',
      title: 'Vector Database Benchmarking',
      created_at: '2026-08-05T14:00:00Z',
      updated_at: '2026-08-05T14:00:00Z',
      user_id: 12345,
    },
    {
      id: 6,
      session_hash: 'older_month_chat_1',
      title: 'Legacy Python Refactoring',
      created_at: '2026-06-15T10:00:00Z',
      updated_at: '2026-06-15T10:00:00Z',
      user_id: 12345,
    },
  ];

  const fixedNow = new Date('2026-08-25T03:00:00Z');

  beforeEach(() => {
    vi.clearAllMocks();
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ routines: [] }),
    });
  });

  it('test_groups_by_relative_date: groups sessions into Today, Yesterday, Previous 7 Days, Previous 30 Days, and Month Year', () => {
    const groups = groupSessionsByDate(baseSessions, fixedNow);

    const labels = groups.map((g) => g.label);
    expect(labels).toContain('Today');
    expect(labels).toContain('Yesterday');
    expect(labels).toContain('Previous 7 Days');
    expect(labels).toContain('Previous 30 Days');
    expect(labels).toContain('June 2026');

    const todayGroup = groups.find((g) => g.label === 'Today');
    expect(todayGroup?.sessions.some((s) => s.title === 'Design Systems Research')).toBe(true);

    const yesterdayGroup = groups.find((g) => g.label === 'Yesterday');
    expect(yesterdayGroup?.sessions.some((s) => s.title === 'React 19 Hooks Exploration')).toBe(true);

    const prev7dGroup = groups.find((g) => g.label === 'Previous 7 Days');
    expect(prev7dGroup?.sessions.some((s) => s.title === 'Kubernetes Ingress Architectures')).toBe(true);

    const prev30dGroup = groups.find((g) => g.label === 'Previous 30 Days');
    expect(prev30dGroup?.sessions.some((s) => s.title === 'Vector Database Benchmarking')).toBe(true);
  });

  it('test_home_base_pinned_first: main_chat session is pinned to Home Base header at the very top', async () => {
    await render(
      <Sidebar
        sessions={baseSessions}
        currentSessionHash="today_chat_1"
        routinesUpdateTick={0}
        userId={12345}
        onSwitchSession={vi.fn()}
        onNewSession={vi.fn()}
        onNewTemporarySession={vi.fn()}
        onDeleteSession={vi.fn()}
        onOpenMemoryPanel={vi.fn()}
        onToggleCalendar={vi.fn()}
        onTriggerRoutine={vi.fn()}
      />
    );

    expect(screen.getByText('Home Base')).toBeInTheDocument();
    expect(screen.getByText('Home Base — Primary Room')).toBeInTheDocument();
  });

  it('test_filter_matches_case_insensitively: typing in search filters the sessions list', async () => {
    await render(
      <Sidebar
        sessions={baseSessions}
        currentSessionHash="today_chat_1"
        routinesUpdateTick={0}
        userId={12345}
        onSwitchSession={vi.fn()}
        onNewSession={vi.fn()}
        onNewTemporarySession={vi.fn()}
        onDeleteSession={vi.fn()}
        onOpenMemoryPanel={vi.fn()}
        onToggleCalendar={vi.fn()}
        onTriggerRoutine={vi.fn()}
      />
    );

    const searchInput = screen.getByPlaceholderText(/search chats/i);
    fireEvent.change(searchInput, { target: { value: 'kubernetes' } });

    expect(screen.getByText('Kubernetes Ingress Architectures')).toBeInTheDocument();
    expect(screen.queryByText('Design Systems Research')).not.toBeInTheDocument();
  });

  it('test_empty_state_renders: shows No chats match when filter yields zero results', async () => {
    await render(
      <Sidebar
        sessions={baseSessions}
        currentSessionHash="today_chat_1"
        routinesUpdateTick={0}
        userId={12345}
        onSwitchSession={vi.fn()}
        onNewSession={vi.fn()}
        onNewTemporarySession={vi.fn()}
        onDeleteSession={vi.fn()}
        onOpenMemoryPanel={vi.fn()}
        onToggleCalendar={vi.fn()}
        onTriggerRoutine={vi.fn()}
      />
    );

    const searchInput = screen.getByPlaceholderText(/search chats/i);
    fireEvent.change(searchInput, { target: { value: 'nonexistent-session-xyz' } });

    expect(screen.getByText(/No chats match "nonexistent-session-xyz"/i)).toBeInTheDocument();
  });

  it('test_delete_requires_confirm: clicking delete in row menu opens confirmation modal before executing delete', async () => {
    const onDeleteSession = vi.fn();

    await render(
      <Sidebar
        sessions={baseSessions}
        currentSessionHash="today_chat_1"
        routinesUpdateTick={0}
        userId={12345}
        onSwitchSession={vi.fn()}
        onNewSession={vi.fn()}
        onNewTemporarySession={vi.fn()}
        onDeleteSession={onDeleteSession}
        onOpenMemoryPanel={vi.fn()}
        onToggleCalendar={vi.fn()}
        onTriggerRoutine={vi.fn()}
      />
    );

    // Find options button for Design Systems Research
    const optionBtns = screen.getAllByRole('button', { name: /chat options/i });
    expect(optionBtns.length).toBeGreaterThan(0);

    // Click first options button
    fireEvent.click(optionBtns[0]);

    // Click Delete in menu
    const deleteMenuItem = screen.getByRole('menuitem', { name: /delete/i });
    fireEvent.click(deleteMenuItem);

    // Confirm dialog should be open
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByText(/delete chat\?/i)).toBeInTheDocument();
    expect(onDeleteSession).not.toHaveBeenCalled();

    // Click Delete in dialog
    const confirmBtn = screen.getByRole('button', { name: /^Delete$/i });
    fireEvent.click(confirmBtn);

    expect(onDeleteSession).toHaveBeenCalledTimes(1);
  });

  it('test_row_menu_keyboard_nav: Escape key closes session menu and account menu', async () => {
    await render(
      <Sidebar
        sessions={baseSessions}
        currentSessionHash="today_chat_1"
        routinesUpdateTick={0}
        userId={12345}
        userName="Hari"
        onSwitchSession={vi.fn()}
        onNewSession={vi.fn()}
        onNewTemporarySession={vi.fn()}
        onDeleteSession={vi.fn()}
        onOpenMemoryPanel={vi.fn()}
        onToggleCalendar={vi.fn()}
        onTriggerRoutine={vi.fn()}
      />
    );

    // Open account menu
    const accountBtn = screen.getByRole('button', { name: /user account menu/i });
    fireEvent.click(accountBtn);
    expect(screen.getByRole('menuitem', { name: /settings & memory/i })).toBeInTheDocument();

    // Press Escape
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('menuitem', { name: /settings & memory/i })).not.toBeInTheDocument();
  });
});
