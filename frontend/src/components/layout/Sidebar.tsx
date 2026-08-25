import React, { useState, useMemo, useRef, useEffect } from 'react';
import type { ChatSession } from '../../types';
import { RoutineLauncher } from '../RoutineLauncher';
import { ConfirmDialog } from './ConfirmDialog';
import { groupSessionsByDate } from '../../utils/dateGrouping';

export interface SidebarProps {
  sessions: ChatSession[];
  currentSessionHash: string;
  isSidebarOpen?: boolean;
  routinesUpdateTick: number;
  userId: number;
  userName?: string;
  isPasscodeConfigured?: boolean;
  onCloseSidebar?: () => void;
  onToggleSidebar?: () => void;
  onSwitchSession: (hash: string) => void;
  onNewSession: () => void;
  onNewTemporarySession: () => void;
  onDeleteSession: (e: React.MouseEvent, hash: string) => void;
  onRenameSession?: (hash: string, title: string) => void;
  onDuplicateSessionTitle?: (title: string) => void;
  onOpenMemoryPanel: () => void;
  onOpenLifeAudit?: () => void;
  onToggleCalendar: () => void;
  onOpenPasscodeModal?: () => void;
  onTriggerRoutine: (hash: string, session: ChatSession) => void;
}

const Sidebar: React.FC<SidebarProps> = ({
  sessions,
  currentSessionHash,
  routinesUpdateTick,
  userId,
  userName = 'Hari',
  onCloseSidebar,
  onSwitchSession,
  onNewSession,
  onNewTemporarySession,
  onDeleteSession,
  onRenameSession,
  onDuplicateSessionTitle,
  onOpenMemoryPanel,
  onOpenLifeAudit,
  onToggleCalendar,
  onOpenPasscodeModal,
  onTriggerRoutine,
}) => {
  const [searchQuery, setSearchQuery] = useState('');
  const [activeMenuHash, setActiveMenuHash] = useState<string | null>(null);
  const [isAccountMenuOpen, setIsAccountMenuOpen] = useState(false);
  const [deleteConfirmTarget, setDeleteConfirmTarget] = useState<{ hash: string; title: string } | null>(null);

  const menuContainerRef = useRef<HTMLDivElement>(null);
  const accountMenuRef = useRef<HTMLDivElement>(null);

  // Close menus on outside click or Escape
  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (menuContainerRef.current && !menuContainerRef.current.contains(e.target as Node)) {
        setActiveMenuHash(null);
      }
      if (accountMenuRef.current && !accountMenuRef.current.contains(e.target as Node)) {
        setIsAccountMenuOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setActiveMenuHash(null);
        setIsAccountMenuOpen(false);
      }
    };

    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, []);

  // Filter sessions client-side
  const filteredSessions = useMemo(() => {
    const q = searchQuery.toLowerCase().trim();
    if (!q) return sessions;
    return sessions.filter((s) => s.title.toLowerCase().includes(q));
  }, [sessions, searchQuery]);

  // Home Base session (always pinned at top)
  const homeBaseSession = useMemo(() => {
    return filteredSessions.find((s) => s.session_hash.startsWith('main_chat_') || s.session_hash === 'main');
  }, [filteredSessions]);

  // Grouped sessions
  const dateGroups = useMemo(() => {
    return groupSessionsByDate(filteredSessions);
  }, [filteredSessions]);

  const handleDeleteConfirm = () => {
    if (deleteConfirmTarget) {
      const fakeEvent = { stopPropagation: () => {} } as React.MouseEvent;
      onDeleteSession(fakeEvent, deleteConfirmTarget.hash);
      setDeleteConfirmTarget(null);
    }
  };

  return (
    <div className="sidebar">
      {/* ── Sidebar Top Bar: Brand & Calendar ── */}
      <div className="sidebar-header">
        <div className="sidebar-brand">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
            <path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z" />
            <path d="M12 16v-4" /><path d="M12 8h.01" />
          </svg>
          <span>Mentor AI</span>
        </div>
        <div className="sidebar-header-actions">
          <button className="chat-header-icon-btn" onClick={onToggleCalendar} title="Scheduled Check-ins" aria-label="Scheduled Check-ins">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
          </button>
          {onCloseSidebar && (
            <button className="chat-header-icon-btn sidebar-close-mobile-btn" onClick={onCloseSidebar} title="Close sidebar" aria-label="Close sidebar">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          )}
        </div>
      </div>

      {/* ── New Chat & Temp Chat Buttons ── */}
      <div className="sidebar-action-buttons">
        <button className="new-chat-btn" onClick={onNewSession}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
            <line x1="12" y1="5" x2="12" y2="19" />
            <line x1="5" y1="12" x2="19" y2="12" />
          </svg>
          <span>New Chat</span>
        </button>

        <button
          className={`temp-chat-btn ${currentSessionHash === 'temporary' ? 'active' : ''}`}
          onClick={onNewTemporarySession}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
            <path d="M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0Z" />
            <path d="M12 6v6l4 2" />
          </svg>
          <span>Temporary Chat</span>
        </button>
      </div>

      {/* ── Search Filter Input ── */}
      <div className="sidebar-search-container">
        <div className="sidebar-search-wrapper">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="sidebar-search-icon">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            type="text"
            className="sidebar-search-input"
            placeholder="Search chats..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            aria-label="Filter chats"
          />
          {searchQuery && (
            <button
              className="sidebar-search-clear"
              onClick={() => setSearchQuery('')}
              aria-label="Clear search"
            >
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          )}
        </div>
      </div>

      {/* ── User-Defined Routines Launcher ── */}
      <RoutineLauncher
        userId={userId}
        onTriggerRoutine={onTriggerRoutine}
        updateTick={routinesUpdateTick}
      />

      {/* ── Sessions List Container ── */}
      <div className="sessions-list-container" ref={menuContainerRef}>
        {/* Pinned Home Base Session */}
        {homeBaseSession && (
          <div className="sidebar-date-group">
            <div className="sidebar-date-label">Home Base</div>
            <div
              className={`session-item ${currentSessionHash === homeBaseSession.session_hash ? 'active' : ''}`}
              onClick={() => onSwitchSession(homeBaseSession.session_hash)}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => { if (e.key === 'Enter') onSwitchSession(homeBaseSession.session_hash); }}
            >
              <div className="session-icon">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                  <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
                  <polyline points="9 22 9 12 15 12 15 22" />
                </svg>
              </div>
              <div className="session-item-title-wrapper">
                <span className="session-item-title">{homeBaseSession.title}</span>
              </div>
            </div>
            <hr className="sidebar-divider" />
          </div>
        )}

        {/* Empty Search State */}
        {filteredSessions.length === 0 && searchQuery && (
          <div className="sidebar-search-empty">
            No chats match "{searchQuery}"
          </div>
        )}

        {/* Empty Session History State */}
        {filteredSessions.length === 0 && !searchQuery && (
          <div className="sidebar-empty-state">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="sidebar-empty-icon">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
            </svg>
            <p className="sidebar-empty-title">No conversations yet</p>
            <p className="sidebar-empty-desc">Start a chat or ask for advice</p>
            <button className="sidebar-empty-action-btn" onClick={onNewSession}>
              Start a chat
            </button>
          </div>
        )}

        {/* Date Grouped Session List */}
        {dateGroups.map((group) => (
          <div key={group.label} className="sidebar-date-group">
            <div className="sidebar-date-label">{group.label}</div>
            {group.sessions.map((s) => {
              const isMenuOpen = activeMenuHash === s.session_hash;

              return (
                <div
                  key={s.session_hash}
                  className={`session-item ${currentSessionHash === s.session_hash ? 'active' : ''}`}
                  onClick={() => onSwitchSession(s.session_hash)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => { if (e.key === 'Enter') onSwitchSession(s.session_hash); }}
                >
                  <div className="session-icon">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
                    </svg>
                  </div>
                  <div className="session-item-title-wrapper">
                    <span className="session-item-title">{s.title}</span>
                  </div>

                  {/* Row Action Menu Button (⋯) */}
                  <div className="session-row-menu-container" onClick={(e) => e.stopPropagation()}>
                    <button
                      className={`session-menu-trigger ${isMenuOpen ? 'is-active' : ''}`}
                      onClick={() => setActiveMenuHash(isMenuOpen ? null : s.session_hash)}
                      aria-haspopup="true"
                      aria-expanded={isMenuOpen}
                      aria-label="Chat options"
                      title="Chat options"
                    >
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
                        <circle cx="12" cy="12" r="1" />
                        <circle cx="19" cy="12" r="1" />
                        <circle cx="5" cy="12" r="1" />
                      </svg>
                    </button>

                    {isMenuOpen && (
                      <div className="session-row-dropdown" role="menu">
                        {onRenameSession && (
                          <button
                            className="dropdown-item"
                            role="menuitem"
                            onClick={() => {
                              setActiveMenuHash(null);
                              onRenameSession(s.session_hash, s.title);
                            }}
                          >
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                              <path d="M17 3a2.828 2.828 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5L17 3z" />
                            </svg>
                            Rename
                          </button>
                        )}

                        {onDuplicateSessionTitle && (
                          <button
                            className="dropdown-item"
                            role="menuitem"
                            onClick={() => {
                              setActiveMenuHash(null);
                              onDuplicateSessionTitle(s.title);
                            }}
                          >
                            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                              <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
                              <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
                            </svg>
                            Duplicate title
                          </button>
                        )}

                        <button
                          className="dropdown-item dropdown-item--danger"
                          role="menuitem"
                          onClick={() => {
                            setActiveMenuHash(null);
                            setDeleteConfirmTarget({ hash: s.session_hash, title: s.title });
                          }}
                        >
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                            <polyline points="3 6 5 6 21 6" />
                            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                          </svg>
                          Delete
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        ))}
      </div>

      {/* ── Bottom Account Row (ChatGPT parity) ── */}
      <div className="sidebar-footer" ref={accountMenuRef}>
        <button
          className={`sidebar-account-row ${isAccountMenuOpen ? 'is-active' : ''}`}
          onClick={() => setIsAccountMenuOpen((prev) => !prev)}
          aria-haspopup="true"
          aria-expanded={isAccountMenuOpen}
          aria-label="User Account Menu"
        >
          <div className="sidebar-account-left">
            <div className="sidebar-account-avatar">
              {userName.charAt(0).toUpperCase()}
            </div>
            <span className="sidebar-account-name">{userName}</span>
          </div>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon">
            <circle cx="12" cy="12" r="1" />
            <circle cx="19" cy="12" r="1" />
            <circle cx="5" cy="12" r="1" />
          </svg>
        </button>

        {isAccountMenuOpen && (
          <div className="sidebar-account-dropdown" role="menu">
            <button
              className="dropdown-item"
              role="menuitem"
              onClick={() => {
                setIsAccountMenuOpen(false);
                onOpenMemoryPanel();
              }}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                <path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z" />
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z" />
              </svg>
              Settings & Memory
            </button>

            {onOpenLifeAudit && (
              <button
                className="dropdown-item"
                role="menuitem"
                onClick={() => {
                  setIsAccountMenuOpen(false);
                  onOpenLifeAudit();
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                  <circle cx="12" cy="12" r="10" />
                  <path d="M12 2a14.5 14.5 0 0 0 0 20M12 2a14.5 14.5 0 0 1 0 20" />
                </svg>
                Focus Profile Setup
              </button>
            )}

            <button
              className="dropdown-item"
              role="menuitem"
              onClick={() => {
                setIsAccountMenuOpen(false);
                onToggleCalendar();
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
                  setIsAccountMenuOpen(false);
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

      {/* ── Confirm Delete Dialog ── */}
      <ConfirmDialog
        isOpen={deleteConfirmTarget !== null}
        title="Delete chat?"
        message={`Are you sure you want to delete "${deleteConfirmTarget?.title || 'this chat'}"? This will permanently erase all associated memory and conversation history.`}
        confirmLabel="Delete"
        cancelLabel="Cancel"
        isDanger={true}
        onConfirm={handleDeleteConfirm}
        onCancel={() => setDeleteConfirmTarget(null)}
      />
    </div>
  );
};

export default React.memo(Sidebar);
