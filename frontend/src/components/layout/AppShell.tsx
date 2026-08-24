import React, { useEffect } from 'react';

export interface AppShellProps {
  sidebar: React.ReactNode;
  header: React.ReactNode;
  children: React.ReactNode;
  isSidebarCollapsed: boolean;
  onToggleSidebar: () => void;
  isMobile: boolean;
  isMobileDrawerOpen: boolean;
  onCloseMobileDrawer: () => void;
}

export const AppShell: React.FC<AppShellProps> = ({
  sidebar,
  header,
  children,
  isSidebarCollapsed,
  isMobile,
  isMobileDrawerOpen,
  onCloseMobileDrawer,
}) => {
  // Lock body scroll when mobile drawer is open
  useEffect(() => {
    if (isMobile && isMobileDrawerOpen) {
      const originalOverflow = document.body.style.overflow;
      document.body.style.overflow = 'hidden';
      return () => {
        document.body.style.overflow = originalOverflow;
      };
    }
  }, [isMobile, isMobileDrawerOpen]);

  // Close mobile drawer on Escape
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isMobile && isMobileDrawerOpen) {
        onCloseMobileDrawer();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isMobile, isMobileDrawerOpen, onCloseMobileDrawer]);

  return (
    <div
      className={`app-shell ${isMobile ? 'is-mobile' : 'is-desktop'} ${
        isSidebarCollapsed ? 'sidebar-collapsed' : 'sidebar-expanded'
      }`}
      data-sidebar-collapsed={isSidebarCollapsed}
    >
      {/* ── Desktop Rail / Mobile Drawer ── */}
      {isMobile ? (
        <>
          <div
            className={`mobile-drawer-scrim ${isMobileDrawerOpen ? 'is-open' : ''}`}
            onClick={onCloseMobileDrawer}
            aria-hidden="true"
          />
          <aside
            className={`mobile-drawer-rail ${isMobileDrawerOpen ? 'is-open' : ''}`}
            aria-label="Chat history sidebar"
            aria-hidden={!isMobileDrawerOpen}
          >
            {sidebar}
          </aside>
        </>
      ) : (
        <aside
          className={`sidebar-rail ${isSidebarCollapsed ? 'is-collapsed' : 'is-expanded'}`}
          aria-label="Chat history sidebar"
          aria-hidden={isSidebarCollapsed}
        >
          <div className="sidebar-rail-inner">
            {sidebar}
          </div>
        </aside>
      )}

      {/* ── Main Chat Column ── */}
      <div className="chat-column">
        {header}
        <main className="chat-main-area">
          {children}
        </main>
      </div>
    </div>
  );
};
