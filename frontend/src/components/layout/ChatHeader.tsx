import React from 'react';
import { GameHud } from '../game/GameHud';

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
  isTemporary,
  isScrolled,
  isSidebarCollapsed,
  isMobile,
  onToggleSidebar,
  onNewChat,
  onToggleTemporary,
}) => {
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
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                <path d="M12 20h9" />
                <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
              </svg>
            </button>
          </div>
        )}

        <div className="chat-header-title-container">
          <span
            className="chat-header-title-text"
            title={isTemporary ? 'Temporary Chat' : sessionTitle || 'New Mentoring Session'}
          >
            {isTemporary ? 'Temporary Chat' : sessionTitle || 'New Mentoring Session'}
          </span>
        </div>
      </div>

      <div className="chat-header-right">
        <GameHud />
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
