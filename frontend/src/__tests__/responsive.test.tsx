import { describe, it, expect, vi } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { AppShell } from '../components/layout/AppShell';

describe('Phase F12 — Responsive & Mobile Layout', () => {
  it('test_mobile_shows_drawer_not_rail: renders drawer and scrim on mobile viewport', () => {
    const onCloseMobileDrawer = vi.fn();
    const onToggleSidebar = vi.fn();

    render(
      <AppShell
        isMobile={true}
        isSidebarCollapsed={false}
        isMobileDrawerOpen={true}
        onToggleSidebar={onToggleSidebar}
        onCloseMobileDrawer={onCloseMobileDrawer}
        sidebar={<div data-testid="sidebar-content">Sidebar in Drawer</div>}
        header={<div data-testid="header-content">Header</div>}
      >
        <div data-testid="main-content">Chat Messages</div>
      </AppShell>
    );

    // Assert that drawer scrim is visible on mobile
    const scrim = document.querySelector('.mobile-drawer-scrim');
    expect(scrim).toBeInTheDocument();
    expect(scrim).toHaveClass('is-open');

    // Clicking scrim closes mobile drawer
    if (scrim) {
      fireEvent.click(scrim);
      expect(onCloseMobileDrawer).toHaveBeenCalledTimes(1);
    }
  });

  it('test_desktop_shows_persistent_rail_without_overlay', () => {
    const onCloseMobileDrawer = vi.fn();
    const onToggleSidebar = vi.fn();

    render(
      <AppShell
        isMobile={false}
        isSidebarCollapsed={false}
        isMobileDrawerOpen={false}
        onToggleSidebar={onToggleSidebar}
        onCloseMobileDrawer={onCloseMobileDrawer}
        sidebar={<div data-testid="sidebar-content">Desktop Sidebar Rail</div>}
        header={<div data-testid="header-content">Header</div>}
      >
        <div data-testid="main-content">Chat Messages</div>
      </AppShell>
    );

    const scrim = document.querySelector('.mobile-drawer-scrim');
    expect(scrim).not.toBeInTheDocument();
    expect(screen.getByTestId('sidebar-content')).toBeInTheDocument();
  });
});
