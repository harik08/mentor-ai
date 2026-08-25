import React, { useState, useRef, useEffect } from 'react';
import type { SettingsSectionId } from '../settings/SettingsNav';

export interface ChatHeaderProps {
  sessionTitle: string;
  currentSessionHash: string;
  isTemporary: boolean;
  isScrolled: boolean;
  isSidebarCollapsed: boolean;
  isMobile: boolean;
  onToggleSidebar: () => void;
  onNewChat: () => void;
  onRenameSession: () => void;
  onDeleteSession: () => void;
  onToggleTemporary: () => void;
  onOpenSettings: (tab?: SettingsSectionId) => void;
  onOpenCalendar: () => void;
  onOpenPasscodeModal?: () => void;
}

export const ChatHeader: React.FC<ChatHeaderProps> = ({
  sessionTitle,
  currentSessionHash,
  isTemporary,
  isScrolled,
  isSidebarCollapsed,
  isMobile,
  onToggleSidebar,
  onNewChat,
  onRenameSession,
  onDeleteSession,
  onToggleTemporary,
  onOpenSettings,
  onOpenCalendar,
  onOpenPasscodeModal,
}) => {
  const [isTitleMenuOpen, setIsTitleMenuOpen] = useState(false);
  const [isOverflowMenuOpen, setIsOverflowMenuOpen] = useState(false);

  const titleMenuRef = useRef<HTMLDivElement>(null);
  const overflowMenuRef = useRef<HTMLDivElement>(null);

  // Close menus on outside click or Escape
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (titleMenuRef.current && !titleMenuRef.current.contains(e.target as Node)) {
        setIsTitleMenuOpen(false);
      }
      if (overflowMenuRef.current && !overflowMenuRef.current.contains(e.target as Node)) {
        setIsOverflowMenuOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsTitleMenuOpen(false);
        setIsOverflowMenuOpen(false);
      }
    };

    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  const isMainChat = currentSessionHash.startsWith('main_chat_') || currentSessionHash === 'main';

  return (
    <header
      className={`chat-header ${isScrolled ? 'is-scrolled' : ''}`}
      role="banner"
    >
      <div className="chat-header-left">
        {(isMobile || isSidebarCollapsed) && (
          <div className="chat-header-nav-group">
            <button
              className="chat-header-icon-btn sidebar-toggle-btn"
              onClick={onToggleSidebar}
              aria-label={isSidebarCollapsed ? 'Open sidebar' : 'Collapse sidebar'}
              aria-expanded={!isSidebarCollapsed}
              title="Toggle sidebar"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
                <line x1="9" y1="3" x2="9" y2="21" />
              </svg>
            </button>
            <button
              className="chat-header-icon-btn new-chat-header-btn"
              onClick={onNewChat}
              aria-label="New chat"
              title="New chat"
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                <path d="M12 20h9" />
                <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
              </svg>
            </button>
          </div>
        )}

        {/* Title dropdown menu */}
        <div className="chat-header-title-container" ref={titleMenuRef}>
          <button
            className="chat-header-title-btn"
            onClick={() => setIsTitleMenuOpen((prev) => !prev)}
            aria-haspopup="true"
            aria-expanded={isTitleMenuOpen}
            title="Session options"
          >
            <span className="chat-header-title-text">
              {isTemporary ? 'Temporary Chat' : sessionTitle || 'New Mentoring Session'}
            </span>
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              className={`icon icon--mr-1 chat-header-chevron ${isTitleMenuOpen ? 'open' : ''}`}
            >
              <polyline points="6 9 12 15 18 9" />
            </svg>
          </button>

          {isTitleMenuOpen && (
            <div className="dropdown-menu chat-header-title-dropdown" role="menu">
              {!isTemporary && !isMainChat && (
                <button
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => {
                    setIsTitleMenuOpen(false);
                    onRenameSession();
                  }}
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                    <path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
                  </svg>
                  Rename chat
                </button>
              )}

              <button
                className="dropdown-item"
                role="menuitem"
                onClick={() => {
                  setIsTitleMenuOpen(false);
                  onToggleTemporary();
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                  <path d="M2 12h20" />
                  <path d="M20 12v8H4v-8" />
                  <path d="M4 8V4h16v4" />
                </svg>
                {isTemporary ? 'Switch to permanent memory' : 'Switch to temporary chat'}
              </button>

              {!isMainChat && (
                <button
                  className="dropdown-item dropdown-item--danger"
                  role="menuitem"
                  onClick={() => {
                    setIsTitleMenuOpen(false);
                    onDeleteSession();
                  }}
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                    <polyline points="3 6 5 6 21 6" />
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                  </svg>
                  Delete chat
                </button>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="chat-header-right">
        {isTemporary && (
          <span className="temporary-badge">
            Temporary Mode
          </span>
        )}

        {/* Action / Overflow menu */}
        <div className="chat-header-overflow-container" ref={overflowMenuRef}>
          <button
            className="chat-header-icon-btn overflow-btn"
            onClick={() => setIsOverflowMenuOpen((prev) => !prev)}
            aria-haspopup="true"
            aria-expanded={isOverflowMenuOpen}
            aria-label="More actions"
            title="More actions"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
              <circle cx="12" cy="12" r="1" />
              <circle cx="19" cy="12" r="1" />
              <circle cx="5" cy="12" r="1" />
            </svg>
          </button>

          {isOverflowMenuOpen && (
            <div className="dropdown-menu chat-header-overflow-dropdown" role="menu">
              <button
                className="dropdown-item"
                role="menuitem"
                onClick={() => {
                  setIsOverflowMenuOpen(false);
                  onOpenSettings('general');
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                  <path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z" />
                  <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
                </svg>
                Settings
              </button>

              <button
                className="dropdown-item"
                role="menuitem"
                onClick={() => {
                  setIsOverflowMenuOpen(false);
                  onOpenSettings('personalization');
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                  <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                  <circle cx="12" cy="7" r="4" />
                </svg>
                Settings & Memory
              </button>

              <button
                className="dropdown-item"
                role="menuitem"
                onClick={() => {
                  setIsOverflowMenuOpen(false);
                  onOpenSettings('insights');
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                  <circle cx="12" cy="12" r="10" />
                  <path d="M12 2a14.5 14.5 0 0 0 0 20M12 2a14.5 14.5 0 0 1 0 20" />
                </svg>
                Cognitive Mirror & Goals
              </button>

              <button
                className="dropdown-item"
                role="menuitem"
                onClick={() => {
                  setIsOverflowMenuOpen(false);
                  onOpenCalendar();
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                  <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
                  <line x1="16" y1="2" x2="16" y2="6" />
                  <line x1="8" y1="2" x2="8" y2="6" />
                  <line x1="3" y1="10" x2="21" y2="10" />
                </svg>
                Scheduled Check-ins
              </button>

              {onOpenPasscodeModal && (
                <button
                  className="dropdown-item"
                  role="menuitem"
                  onClick={() => {
                    setIsOverflowMenuOpen(false);
                    onOpenPasscodeModal();
                  }}
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                    <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                  </svg>
                  Lock App / Passcode
                </button>
              )}
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
