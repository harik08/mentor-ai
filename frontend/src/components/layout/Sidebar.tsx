import React from 'react';
import type { ChatSession } from '../../types';
import { RoutineLauncher } from '../RoutineLauncher';

interface SidebarProps {
  sessions: ChatSession[];
  currentSessionHash: string;
  isSidebarOpen: boolean;
  routinesUpdateTick: number;
  userId: number;
  onCloseSidebar: () => void;
  onToggleSidebar: () => void;
  onSwitchSession: (hash: string) => void;
  onNewSession: () => void;
  onNewTemporarySession: () => void;
  onDeleteSession: (e: React.MouseEvent, hash: string) => void;
  onOpenMemoryPanel: () => void;
  onOpenLifeAudit?: () => void;
  onToggleCalendar: () => void;
  onTriggerRoutine: (hash: string, session: ChatSession) => void;
}

const formatTime = (timeStr: string) => {
  if (!timeStr) return '';
  try {
    const formatted = timeStr.replace(' ', 'T') + 'Z';
    const date = new Date(formatted);
    if (isNaN(date.getTime())) return timeStr;
    
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    
    if (diffMins < 1) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    
    const diffHours = Math.floor(diffMins / 60);
    if (diffHours < 24) return `${diffHours}h ago`;
    
    return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  } catch {
    return timeStr;
  }
};

const Sidebar: React.FC<SidebarProps> = ({
  sessions,
  currentSessionHash,
  isSidebarOpen,
  routinesUpdateTick,
  userId,
  onCloseSidebar,
  onSwitchSession,
  onNewSession,
  onNewTemporarySession,
  onDeleteSession,
  onOpenMemoryPanel,
  onOpenLifeAudit,
  onToggleCalendar,
  onTriggerRoutine,
}) => {
  return (
    <>
      {/* Mobile Sidebar Overlay */}
      <div 
        className={`sidebar-overlay ${isSidebarOpen ? 'open' : ''}`}
        onClick={onCloseSidebar}
      />

      {/* Sidebar Drawer */}
      <aside className={`sidebar ${isSidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
            <h2>Mentor AI</h2>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button className="icon-btn" onClick={onToggleCalendar} title="Calendar Check-ins">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <rect x="3" y="4" width="18" height="18" rx="2" ry="2"/>
                  <line x1="16" y1="2" x2="16" y2="6"/>
                  <line x1="8" y1="2" x2="8" y2="6"/>
                  <line x1="3" y1="10" x2="21" y2="10"/>
                </svg>
              </button>
            </div>
        </div>

        <button className="new-chat-btn" onClick={onNewSession}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="12" y1="5" x2="12" y2="19"/>
            <line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          New Chat
        </button>

        {/* Temporary Chat Button */}
        <button 
          className={`temp-chat-btn ${currentSessionHash === 'temporary' ? 'active' : ''}`}
          onClick={onNewTemporarySession}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0Z"/>
            <path d="M12 6v6l4 2"/>
          </svg>
          Temporary Chat
        </button>

        {/* User-Defined Routines Launcher */}
        <RoutineLauncher 
          userId={userId} 
          onTriggerRoutine={onTriggerRoutine}
          updateTick={routinesUpdateTick}
        />

        <div className="sessions-list-container">
          {(() => {
            const mainSession = sessions.find(s => s.session_hash.startsWith('main_chat_'));
            const focusSessions = sessions.filter(s => !s.session_hash.startsWith('main_chat_'));
            
            return (
              <>
                {mainSession && (
                  <>
                    <div className="sessions-label" style={{ marginTop: '16px' }}>Home Base</div>
                    <div
                      className={`session-item ${currentSessionHash === mainSession.session_hash ? 'active' : ''}`}
                      onClick={() => onSwitchSession(mainSession.session_hash)}
                    >
                      <div className="session-icon">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
                          <polyline points="9 22 9 12 15 12 15 22"/>
                        </svg>
                      </div>
                      <div className="session-details">
                        <div className="session-item-title">{mainSession.title}</div>
                        <div className="session-time">{formatTime(mainSession.updated_at || mainSession.created_at)}</div>
                      </div>
                    </div>
                    <hr className="sidebar-divider" style={{ borderColor: 'rgba(255,255,255,0.1)', margin: '16px 0' }} />
                  </>
                )}

                {focusSessions.length > 0 && (
                  <div className="sessions-label">Focus Rooms</div>
                )}
                {focusSessions.map((s) => (
                  <div
                    key={s.session_hash}
                    className={`session-item ${currentSessionHash === s.session_hash ? 'active' : ''}`}
                    onClick={() => onSwitchSession(s.session_hash)}
                  >
                    <div className="session-icon">
                      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                      </svg>
                    </div>
                    <div className="session-details">
                      <div className="session-item-title">{s.title}</div>
                      <div className="session-time">{formatTime(s.updated_at || s.created_at)}</div>
                    </div>
                    <button 
                      className="delete-session-btn"
                      onClick={(e) => onDeleteSession(e, s.session_hash)}
                      title="Delete Chat"
                    >
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                        <polyline points="3 6 5 6 21 6"/>
                        <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                        <line x1="10" y1="11" x2="10" y2="17"/>
                        <line x1="14" y1="11" x2="14" y2="17"/>
                      </svg>
                    </button>
                  </div>
                ))}
              </>
            );
          })()}
        </div>

        {/* Memory Settings & Focus Profile Buttons */}
        <div className="sidebar-footer" style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
          {onOpenLifeAudit && (
            <button className="memory-settings-btn" onClick={onOpenLifeAudit}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
                <polyline points="14 2 14 8 20 8"/>
                <line x1="16" y1="13" x2="8" y2="13"/>
                <line x1="16" y1="17" x2="8" y2="17"/>
                <polyline points="10 9 9 9 8 9"/>
              </svg>
              Focus Profile Setup
            </button>
          )}
          <button className="memory-settings-btn" onClick={onOpenMemoryPanel}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="3"/>
              <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/>
            </svg>
            Memory & Settings
          </button>
        </div>
      </aside>
    </>
  );
};

export default React.memo(Sidebar);
