import React from 'react';

interface ShortcutsDialogProps {
  isOpen: boolean;
  onClose: () => void;
}

export const ShortcutsDialog: React.FC<ShortcutsDialogProps> = ({ isOpen, onClose }) => {
  if (!isOpen) return null;

  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad|iPod/.test(navigator.userAgent);
  const modKey = isMac ? '⌘' : 'Ctrl';

  const shortcuts = [
    { keys: [`${modKey}`, 'K'], label: 'Open command palette' },
    { keys: [`${modKey}`, 'Shift', 'O'], label: 'New chat' },
    { keys: [`${modKey}`, 'Shift', 'S'], label: 'Toggle sidebar' },
    { keys: [`${modKey}`, ','], label: 'Open settings' },
    { keys: [`${modKey}`, '/'], label: 'Keyboard shortcuts' },
    { keys: ['Esc'], label: 'Close overlay / Stop generating' },
    { keys: ['Shift', 'Esc'], label: 'Focus composer' },
    { keys: ['↑'], label: 'Edit last message (in empty composer)' },
  ];

  return (
    <div className="modal-overlay" onClick={onClose} role="dialog" aria-modal="true" aria-label="Keyboard shortcuts">
      <div className="shortcuts-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="shortcuts-header">
          <h2 className="shortcuts-title">Keyboard shortcuts</h2>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Close keyboard shortcuts dialog"
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="shortcuts-grid">
          {shortcuts.map((item, idx) => (
            <div key={idx} className="shortcut-row">
              <span className="shortcut-label">{item.label}</span>
              <div className="shortcut-keys">
                {item.keys.map((k, kIdx) => (
                  <kbd key={kIdx} className="shortcut-kbd">{k}</kbd>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default ShortcutsDialog;
