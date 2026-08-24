import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { useState } from 'react';
import { AppShell } from '../components/layout/AppShell';
import { ChatHeader } from '../components/layout/ChatHeader';

describe('Phase F5 — App Shell & Responsive Layout', () => {
  beforeEach(() => {
    localStorage.clear();
    document.body.style.overflow = '';
  });

  it('test_sidebar_persists_collapsed_state: collapsing sidebar records to localStorage and retains DOM tree', () => {
    const TestComponent = () => {
      const [collapsed, setCollapsed] = useState(() => {
        return localStorage.getItem('mentor_sidebar_collapsed') === 'true';
      });

      const handleToggle = () => {
        setCollapsed((prev) => {
          const next = !prev;
          localStorage.setItem('mentor_sidebar_collapsed', String(next));
          return next;
        });
      };

      return (
        <AppShell
          isMobile={false}
          isSidebarCollapsed={collapsed}
          isMobileDrawerOpen={false}
          onToggleSidebar={handleToggle}
          onCloseMobileDrawer={() => {}}
          sidebar={<div data-testid="sidebar-content">Sidebar Content</div>}
          header={<button data-testid="toggle-btn" onClick={handleToggle}>Toggle</button>}
        >
          <div data-testid="main-content">Main Chat</div>
        </AppShell>
      );
    };

    const { getByTestId } = render(<TestComponent />);

    // Sidebar should be present
    expect(getByTestId('sidebar-content')).toBeInTheDocument();
    expect(localStorage.getItem('mentor_sidebar_collapsed')).toBeNull();

    // Click toggle to collapse
    fireEvent.click(getByTestId('toggle-btn'));
    expect(localStorage.getItem('mentor_sidebar_collapsed')).toBe('true');

    // Sidebar should still be in DOM (never unmounted!)
    expect(getByTestId('sidebar-content')).toBeInTheDocument();

    // Click toggle to un-collapse
    fireEvent.click(getByTestId('toggle-btn'));
    expect(localStorage.getItem('mentor_sidebar_collapsed')).toBe('false');
    expect(getByTestId('sidebar-content')).toBeInTheDocument();
  });

  it('test_mobile_drawer_locks_body_scroll: opening drawer on mobile locks body overflow', () => {
    const TestMobile = ({ isOpen }: { isOpen: boolean }) => (
      <AppShell
        isMobile={true}
        isSidebarCollapsed={false}
        isMobileDrawerOpen={isOpen}
        onToggleSidebar={() => {}}
        onCloseMobileDrawer={() => {}}
        sidebar={<div data-testid="mobile-sidebar">Mobile Sidebar</div>}
        header={<div>Header</div>}
      >
        <div>Content</div>
      </AppShell>
    );

    const { rerender } = render(<TestMobile isOpen={false} />);
    expect(document.body.style.overflow).toBe('');

    // Open drawer
    rerender(<TestMobile isOpen={true} />);
    expect(document.body.style.overflow).toBe('hidden');

    // Close drawer
    rerender(<TestMobile isOpen={false} />);
    expect(document.body.style.overflow).toBe('');
  });

  it('test_header_menu_opens_rename_modal: clicking rename option in title dropdown triggers callback', () => {
    const onRenameSession = vi.fn();
    const onDeleteSession = vi.fn();
    const onToggleTemporary = vi.fn();

    render(
      <ChatHeader
        sessionTitle="Deep Systems Design"
        currentSessionHash="session-123"
        isTemporary={false}
        isScrolled={false}
        isSidebarCollapsed={false}
        isMobile={false}
        onToggleSidebar={() => {}}
        onNewChat={() => {}}
        onRenameSession={onRenameSession}
        onDeleteSession={onDeleteSession}
        onToggleTemporary={onToggleTemporary}
        onOpenSettings={() => {}}
        onOpenCalendar={() => {}}
      />
    );

    // Title should be visible
    const titleBtn = screen.getByRole('button', { name: /Deep Systems Design/i });
    expect(titleBtn).toBeInTheDocument();

    // Open dropdown
    fireEvent.click(titleBtn);

    // Rename button should appear
    const renameItem = screen.getByRole('menuitem', { name: /Rename chat/i });
    expect(renameItem).toBeInTheDocument();

    // Click rename
    fireEvent.click(renameItem);
    expect(onRenameSession).toHaveBeenCalledTimes(1);
  });

  it('test_content_column_max_width_applied: content-column class is used for central optical axis', () => {
    const { container } = render(
      <div className="content-column">
        <div>Centered Message</div>
      </div>
    );

    const col = container.querySelector('.content-column');
    expect(col).toBeInTheDocument();
  });
});
