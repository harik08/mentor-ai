import React, { useState, useEffect, useRef, useMemo } from 'react';
import type { ChatSession } from '../../types';
import type { SettingsSectionId } from '../settings/SettingsNav';

export interface CommandItem {
  id: string;
  category: 'Actions' | 'Chats' | 'Settings' | 'Routines';
  label: string;
  sublabel?: string;
  icon?: React.ReactNode;
  perform: () => void;
}

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  sessions: ChatSession[];
  onSelectSession: (hash: string) => void;
  onNewChat: () => void;
  onNewTemporaryChat: () => void;
  onOpenSettings: (section: SettingsSectionId) => void;
  onTriggerRoutine?: (routineId: string) => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  sessions,
  onSelectSession,
  onNewChat,
  onNewTemporaryChat,
  onOpenSettings,
}) => {
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLDivElement>(null);

  // Generate all candidate commands
  const allCommands = useMemo<CommandItem[]>(() => {
    const list: CommandItem[] = [
      {
        id: 'new-chat',
        category: 'Actions',
        label: 'New chat',
        sublabel: 'Start a fresh permanent session',
        perform: () => {
          onNewChat();
          onClose();
        },
      },
      {
        id: 'temp-chat',
        category: 'Actions',
        label: 'Temporary chat',
        sublabel: 'Start a session without saved history',
        perform: () => {
          onNewTemporaryChat();
          onClose();
        },
      },
      {
        id: 'settings-general',
        category: 'Settings',
        label: 'Settings: General',
        sublabel: 'Theme, accent, density, data controls',
        perform: () => {
          onOpenSettings('general');
          onClose();
        },
      },
      {
        id: 'settings-notifications',
        category: 'Settings',
        label: 'Settings: Notifications',
        sublabel: 'Reminders and quiet hours',
        perform: () => {
          onOpenSettings('notifications');
          onClose();
        },
      },
      {
        id: 'settings-personalization',
        category: 'Settings',
        label: 'Settings: Personalization',
        sublabel: 'Custom instructions, memories, cognitive profile',
        perform: () => {
          onOpenSettings('personalization');
          onClose();
        },
      },
      {
        id: 'settings-speech',
        category: 'Settings',
        label: 'Settings: Speech',
        sublabel: 'Voice selection, TTS options',
        perform: () => {
          onOpenSettings('speech');
          onClose();
        },
      },
      {
        id: 'settings-routines',
        category: 'Settings',
        label: 'Settings: Routines',
        sublabel: 'Active habits, schedule triggers',
        perform: () => {
          onOpenSettings('routines');
          onClose();
        },
      },
      {
        id: 'settings-insights',
        category: 'Settings',
        label: 'Settings: Insights & Cognitive Mirror',
        sublabel: 'Daily reflection, growth radar, focus goals',
        perform: () => {
          onOpenSettings('insights');
          onClose();
        },
      },
      {
        id: 'settings-security',
        category: 'Settings',
        label: 'Settings: Security',
        sublabel: 'Passcode lock and device sign-out',
        perform: () => {
          onOpenSettings('security');
          onClose();
        },
      },
    ];

    // Add recent sessions
    sessions.forEach((s) => {
      list.push({
        id: `chat-${s.session_hash}`,
        category: 'Chats',
        label: s.title || 'Untitled chat',
        sublabel: s.updated_at ? new Date(s.updated_at).toLocaleDateString() : undefined,
        perform: () => {
          onSelectSession(s.session_hash);
          onClose();
        },
      });
    });

    return list;
  }, [sessions, onNewChat, onNewTemporaryChat, onOpenSettings, onSelectSession, onClose]);

  // Filter commands by query
  const filteredCommands = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return allCommands;
    return allCommands.filter(
      (c) =>
        c.label.toLowerCase().includes(q) ||
        (c.sublabel && c.sublabel.toLowerCase().includes(q)) ||
        c.category.toLowerCase().includes(q)
    );
  }, [allCommands, query]);

  // Clamp selected index within valid range
  const activeIndex = Math.min(selectedIndex, Math.max(0, filteredCommands.length - 1));

  useEffect(() => {
    if (isOpen) {
      const timer = setTimeout(() => {
        inputRef.current?.focus();
      }, 50);
      return () => clearTimeout(timer);
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % Math.max(1, filteredCommands.length));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + filteredCommands.length) % Math.max(1, filteredCommands.length));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (filteredCommands[activeIndex]) {
        filteredCommands[activeIndex].perform();
      }
    } else if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    }
  };

  return (
    <div className="modal-overlay command-palette-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="Command palette">
      <div className="command-palette-dialog" onClick={(e) => e.stopPropagation()} onKeyDown={handleKeyDown}>
        <div className="command-palette-header">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            ref={inputRef}
            type="text"
            className="command-palette-input"
            placeholder="Search commands, sessions, or settings..."
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            onKeyDown={handleKeyDown}
            aria-label="Search command palette"
          />
          <kbd className="command-palette-esc" aria-hidden="true">Esc</kbd>
        </div>

        <div className="command-palette-list" ref={listRef} role="listbox">
          {filteredCommands.length === 0 ? (
            <div className="command-palette-empty">
              <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true">
                <circle cx="11" cy="11" r="8" />
                <line x1="21" y1="21" x2="16.65" y2="16.65" />
              </svg>
              <span>No matching commands found.</span>
            </div>
          ) : (
            filteredCommands.map((cmd, index) => {
              const isSelected = index === activeIndex;
              return (
                <div
                  key={cmd.id}
                  role="option"
                  aria-selected={isSelected}
                  className={`command-palette-item ${isSelected ? 'selected' : ''}`}
                  onClick={() => cmd.perform()}
                  onMouseEnter={() => setSelectedIndex(index)}
                >
                  <div className="command-palette-item-content">
                    <span className="command-palette-item-label">{cmd.label}</span>
                    {cmd.sublabel && <span className="command-palette-item-sublabel">{cmd.sublabel}</span>}
                  </div>
                  <span className="command-palette-item-category">{cmd.category}</span>
                </div>
              );
            })
          )}
        </div>

        <div className="command-palette-footer" aria-hidden="true">
          <span><kbd>↑</kbd><kbd>↓</kbd> navigate</span>
          <span><kbd>Enter</kbd> select</span>
          <span><kbd>Esc</kbd> close</span>
        </div>
      </div>
    </div>
  );
};

export default CommandPalette;
