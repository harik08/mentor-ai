import React, { useState, useRef, useEffect, useCallback } from 'react';
import { useAutosizeTextarea } from '../../hooks/useAutosizeTextarea';

export interface ComposerProps {
  inputValue: string;
  isRecording: boolean;
  isTranscribing: boolean;
  recordingTime: number;
  isStreaming: boolean;
  currentSessionHash: string;
  webSearchEnabled: boolean;
  deepSearchEnabled: boolean;
  onInputChange: (e: React.ChangeEvent<HTMLTextAreaElement>) => void;
  onKeyDown?: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  onSend: () => void;
  onStop: () => void;
  onStartRecording: () => void;
  onCancelRecording: () => void;
  onStopAndTranscribe: () => void;
  onToggleWebSearch: () => void;
  onToggleDeepSearch: () => void;
  onStartVoiceMode?: () => void;
  textareaRef?: React.RefObject<HTMLTextAreaElement | null>;
  sendOnEnter?: boolean;
}

const formatRecordingTime = (seconds: number): string => {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
};

export const Composer: React.FC<ComposerProps> = ({
  inputValue,
  isRecording,
  isTranscribing,
  recordingTime,
  isStreaming,
  currentSessionHash,
  webSearchEnabled,
  deepSearchEnabled,
  onInputChange,
  onKeyDown,
  onSend,
  onStop,
  onStartRecording,
  onCancelRecording,
  onStopAndTranscribe,
  onToggleWebSearch,
  onToggleDeepSearch,
  onStartVoiceMode,
  textareaRef: externalTextareaRef,
  sendOnEnter,
}) => {
  const internalRef = useRef<HTMLTextAreaElement>(null);
  const activeRef = externalTextareaRef || internalRef;
  const [isToolsOpen, setIsToolsOpen] = useState(false);
  const toolsMenuRef = useRef<HTMLDivElement>(null);
  const plusBtnRef = useRef<HTMLButtonElement>(null);

  // Autosize hook
  useAutosizeTextarea(activeRef, inputValue, 200, 36);

  // Close tools popover on click outside or Escape
  useEffect(() => {
    const handleOutside = (e: MouseEvent) => {
      if (toolsMenuRef.current && !toolsMenuRef.current.contains(e.target as Node)) {
        setIsToolsOpen(false);
      }
    };

    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isToolsOpen) {
        setIsToolsOpen(false);
        plusBtnRef.current?.focus();
      }
    };

    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKey);
    };
  }, [isToolsOpen]);

  const handleKeyDown = useCallback((e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (onKeyDown) {
      onKeyDown(e);
      if (e.defaultPrevented) return;
    }

    const effectiveSendOnEnter = sendOnEnter ?? (localStorage.getItem('mentor_send_on_enter') !== 'false');

    if (e.key === 'Enter') {
      if (e.shiftKey) {
        // Shift+Enter always inserts a newline
        return;
      }

      if (effectiveSendOnEnter) {
        // Normal Enter sends
        if (!e.ctrlKey && !e.metaKey) {
          e.preventDefault();
          if (inputValue.trim() && !isStreaming && currentSessionHash) {
            onSend();
          }
        }
      } else {
        // Send on Enter disabled -> Ctrl/Cmd+Enter sends
        if (e.ctrlKey || e.metaKey) {
          e.preventDefault();
          if (inputValue.trim() && !isStreaming && currentSessionHash) {
            onSend();
          }
        }
      }
    }
  }, [inputValue, isStreaming, currentSessionHash, onSend, onKeyDown, sendOnEnter]);

  const placeholderText = currentSessionHash === 'temporary'
    ? "Temporary chat — this won't be saved"
    : 'Message Mentor AI…';

  return (
    <div className="composer-container">
      {/* ── Active Tool Indicator Chips ── */}
      {(webSearchEnabled || deepSearchEnabled) && (
        <div className="composer-chips-row">
          {webSearchEnabled && (
            <div className="composer-chip composer-chip--web">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <circle cx="12" cy="12" r="10" />
                <line x1="2" y1="12" x2="22" y2="12" />
                <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
              </svg>
              <span>Web Search</span>
              <button
                className="composer-chip-remove"
                onClick={onToggleWebSearch}
                aria-label="Remove Web Search"
                title="Remove Web Search"
              >
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
          )}

          {deepSearchEnabled && (
            <div className="composer-chip composer-chip--deep">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
                <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
                <line x1="12" y1="22.08" x2="12" y2="12" />
              </svg>
              <span>Deep Research</span>
              <button
                className="composer-chip-remove"
                onClick={onToggleDeepSearch}
                aria-label="Remove Deep Research"
                title="Remove Deep Research"
              >
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="18" y1="6" x2="6" y2="18" />
                  <line x1="6" y1="6" x2="18" y2="18" />
                </svg>
              </button>
            </div>
          )}
        </div>
      )}

      {/* ── Main Pill Box ── */}
      <div className="composer-pill">
        {isRecording ? (
          /* Active Voice Recording UI inside pill */
          <div className="composer-recording-bar">
            <div className="recording-indicator">
              <div className="recording-dot" />
              <span className="recording-label">Recording</span>
              <span className="recording-timer">{formatRecordingTime(recordingTime)}</span>
            </div>
            <div className="recording-waveform">
              <div className="waveform-bar" />
              <div className="waveform-bar" />
              <div className="waveform-bar" />
              <div className="waveform-bar" />
              <div className="waveform-bar" />
              <div className="waveform-bar" />
              <div className="waveform-bar" />
            </div>
            <button
              className="recording-cancel-btn"
              onClick={onCancelRecording}
              title="Cancel Recording"
              aria-label="Cancel Recording"
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <polyline points="3 6 5 6 21 6" />
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
              </svg>
            </button>
            <button
              className="recording-stop-btn"
              onClick={onStopAndTranscribe}
              title="Send Voice Message"
              aria-label="Send Voice Message"
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <line x1="22" y1="2" x2="11" y2="13" />
                <polygon points="22 2 15 22 11 13 2 9 22 2" />
              </svg>
              <span>Send</span>
            </button>
          </div>
        ) : isTranscribing ? (
          /* Transcribing Loading State inside pill */
          <div className="composer-transcribing-bar">
            <div className="transcribing-spinner" />
            <span className="transcribing-label">Transcribing your voice...</span>
          </div>
        ) : (
          /* Normal Composer Input */
          <>
            {/* Left + Tools Menu */}
            <div className="composer-tools-container" ref={toolsMenuRef}>
              <button
                ref={plusBtnRef}
                className={`composer-plus-btn ${(webSearchEnabled || deepSearchEnabled) ? 'is-active' : ''}`}
                title="Add tools"
                aria-label="Tools and options"
                aria-haspopup="true"
                aria-expanded={isToolsOpen}
                onClick={() => setIsToolsOpen((prev) => !prev)}
                disabled={isStreaming || !currentSessionHash}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="12" y1="5" x2="12" y2="19" />
                  <line x1="5" y1="12" x2="19" y2="12" />
                </svg>
              </button>

              {isToolsOpen && (
                <div className="composer-popover-menu" role="menu">
                  <button
                    className="composer-popover-item"
                    role="menuitem"
                    onClick={() => {
                      onToggleWebSearch();
                      setIsToolsOpen(false);
                    }}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                      <circle cx="12" cy="12" r="10" />
                      <line x1="2" y1="12" x2="22" y2="12" />
                      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                    </svg>
                    <span>Web Search</span>
                    {webSearchEnabled && <span className="composer-popover-check">✓</span>}
                  </button>

                  <button
                    className="composer-popover-item"
                    role="menuitem"
                    onClick={() => {
                      onToggleDeepSearch();
                      setIsToolsOpen(false);
                    }}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
                      <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
                      <line x1="12" y1="22.08" x2="12" y2="12" />
                    </svg>
                    <span>Deep Research</span>
                    {deepSearchEnabled && <span className="composer-popover-check">✓</span>}
                  </button>

                  <button
                    className="composer-popover-item disabled"
                    role="menuitem"
                    disabled
                    title="Coming soon"
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="icon icon--mr-2">
                      <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                    </svg>
                    <span>Attach file</span>
                    <span className="composer-badge-soon">Soon</span>
                  </button>
                </div>
              )}
            </div>

            {/* Textarea */}
            <textarea
              ref={activeRef}
              className="composer-textarea"
              placeholder={placeholderText}
              rows={1}
              value={inputValue}
              onChange={onInputChange}
              onKeyDown={handleKeyDown}
              aria-label="Prompt input"
            />

            {/* Right cluster: Mic + Morphing Send/Stop */}
            <div className="composer-actions-right">
              <button
                className="composer-action-btn mic"
                onClick={onStartRecording}
                disabled={isStreaming || !currentSessionHash}
                title="Record voice message"
                aria-label="Record voice message"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                  <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                  <line x1="12" y1="19" x2="12" y2="22" />
                  <line x1="8" y1="22" x2="16" y2="22" />
                </svg>
              </button>

              {onStartVoiceMode && !isStreaming && (
                <button
                  className="composer-action-btn composer-voice-btn"
                  onClick={onStartVoiceMode}
                  disabled={!currentSessionHash}
                  title="Talk with your mentor"
                  aria-label="Start voice conversation"
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                    <path d="M3 10v4M7.5 6v12M12 3v18M16.5 7v10M21 10v4" />
                  </svg>
                </button>
              )}

              {/* Morphing Send / Stop button */}
              {isStreaming ? (
                <button
                  className="composer-send-btn is-stop"
                  onClick={onStop}
                  title="Stop and undo this turn"
                  aria-label="Stop generating"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                    <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" />
                  </svg>
                </button>
              ) : (
                <button
                  className={`composer-send-btn ${inputValue.trim() && currentSessionHash ? 'is-ready' : ''}`}
                  onClick={onSend}
                  disabled={!inputValue.trim() || !currentSessionHash}
                  title="Send message"
                  aria-label="Send message"
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <line x1="12" y1="19" x2="12" y2="5" />
                    <polyline points="5 12 12 5 19 12" />
                  </svg>
                </button>
              )}
            </div>
          </>
        )}
      </div>

    </div>
  );
};

export default React.memo(Composer);
