import React, { useState, useRef, useEffect } from 'react';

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
}) => {
  const [isTitleMenuOpen, setIsTitleMenuOpen] = useState(false);
  const titleMenuRef = useRef<HTMLDivElement>(null);

  // Close title menu on outside click or Escape
  useEffect(() => {
    const handleOutsideClick = (e: MouseEvent) => {
      if (titleMenuRef.current && !titleMenuRef.current.contains(e.target as Node)) {
        setIsTitleMenuOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setIsTitleMenuOpen(false);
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
                  <circle cx="12" cy="12" r="10" />
                  <polyline points="12 6 12 12 14 14" />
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

        {/* Top-Right Temporary Chat Toggle Button */}
        <button
          className={`chat-header-icon-btn temp-chat-toggle-btn ${isTemporary ? 'is-active' : ''}`}
          aria-pressed={isTemporary}
          aria-label={isTemporary ? 'Exit temporary chat' : 'Start temporary chat'}
          title={isTemporary ? 'Temporary chat active — nothing is remembered' : 'Temporary chat — nothing is remembered'}
          onClick={onToggleTemporary}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="icon">
            <circle cx="12" cy="12" r="10" />
            <polyline points="12 6 12 12 14 14" />
          </svg>
        </button>
      </div>
    </header>
  );
};
