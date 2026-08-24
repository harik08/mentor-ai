import React, { useState, useRef, useEffect } from 'react';

interface ChatInputProps {
  inputValue: string;
  isRecording: boolean;
  isTranscribing: boolean;
  recordingTime: number;
  isStreaming: boolean;
  currentSessionHash: string;
  webSearchEnabled: boolean;
  deepSearchEnabled: boolean;
  onInputChange: (e: React.ChangeEvent<HTMLTextAreaElement>) => void;
  onKeyDown: (e: React.KeyboardEvent<HTMLTextAreaElement>) => void;
  onSend: () => void;
  onStop: () => void;
  onStartRecording: () => void;
  onCancelRecording: () => void;
  onStopAndTranscribe: () => void;
  onToggleWebSearch: () => void;
  onToggleDeepSearch: () => void;
  textareaRef: React.RefObject<HTMLTextAreaElement | null>;
}

const formatRecordingTime = (seconds: number): string => {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
};

const ChatInput: React.FC<ChatInputProps> = ({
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
  textareaRef,
}) => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setIsMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    onInputChange(e);
    e.target.style.height = 'auto';
    e.target.style.height = `${e.target.scrollHeight}px`;
  };

  useEffect(() => {
    if (textareaRef.current) {
      if (inputValue === '') {
        textareaRef.current.style.height = 'auto';
      } else {
        textareaRef.current.style.height = 'auto';
        textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
      }
    }
  }, [inputValue, textareaRef]);

  return (
    <div className="chat-input-container">
      {/* Visual Indicator for Active Search Modes */}
      {(webSearchEnabled || deepSearchEnabled) && (
        <div className="search-indicators" style={{ display: 'flex', gap: '8px', padding: '0 16px 8px', maxWidth: '800px', margin: '0 auto' }}>
          {webSearchEnabled && (
            <span style={{ fontSize: '0.75rem', color: '#10a37f', display: 'flex', alignItems: 'center', gap: '4px', background: 'rgba(16, 163, 127, 0.1)', padding: '4px 8px', borderRadius: '12px' }}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>
              Web Search
            </span>
          )}
          {deepSearchEnabled && (
            <span style={{ fontSize: '0.75rem', color: '#818cf8', display: 'flex', alignItems: 'center', gap: '4px', background: 'rgba(129, 140, 248, 0.1)', padding: '4px 8px', borderRadius: '12px' }}>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.27 6.96 12 12.01 20.73 6.96"/><line x1="12" y1="22.08" x2="12" y2="12"/></svg>
              Deep Research
            </span>
          )}
        </div>
      )}

      <div className="chat-input-wrapper">
        {isRecording ? (
          /* ── Active Recording Bar ── */
          <div className="recording-bar">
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
            <button className="recording-cancel-btn" onClick={onCancelRecording} title="Cancel Recording">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <polyline points="3 6 5 6 21 6"/>
                <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
              </svg>
            </button>
            <button className="recording-stop-btn" onClick={onStopAndTranscribe} title="Stop & Transcribe">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <rect x="6" y="6" width="12" height="12" rx="2" />
              </svg>
              Send
            </button>
          </div>
        ) : isTranscribing ? (
          /* ── Transcribing Loading State ── */
          <div className="transcribing-bar">
            <div className="transcribing-spinner" />
            <span className="transcribing-label">Transcribing your voice<span className="transcribing-dots"></span></span>
          </div>
        ) : (
          /* ── Normal Text Input ── */
          <>
            <div className="input-menu-container" ref={menuRef} style={{ position: 'relative' }}>
              <button
                className={`plus-btn ${(webSearchEnabled || deepSearchEnabled) ? 'active' : ''}`}
                title="More options"
                onClick={() => setIsMenuOpen(!isMenuOpen)}
                disabled={isStreaming || !currentSessionHash}
              >
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <line x1="12" y1="5" x2="12" y2="19"/>
                  <line x1="5" y1="12" x2="19" y2="12"/>
                </svg>
              </button>

              {isMenuOpen && (
                <div className="input-popover-menu" style={{ position: 'absolute', bottom: '100%', left: '0', marginBottom: '8px', background: '#2f2f2f', border: '1px solid rgba(255,255,255,0.1)', borderRadius: '12px', padding: '8px', display: 'flex', flexDirection: 'column', gap: '4px', minWidth: '180px', boxShadow: '0 4px 20px rgba(0,0,0,0.5)', zIndex: 100 }}>
                  <button 
                    onClick={() => { onToggleWebSearch(); setIsMenuOpen(false); }}
                    style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '10px 12px', background: 'transparent', border: 'none', color: '#ececec', borderRadius: '8px', cursor: 'pointer', textAlign: 'left', width: '100%' }}
                    onMouseOver={(e) => e.currentTarget.style.background = 'rgba(255,255,255,0.05)'}
                    onMouseOut={(e) => e.currentTarget.style.background = 'transparent'}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke={webSearchEnabled ? '#10a37f' : 'currentColor'} strokeWidth="2">
                      <circle cx="12" cy="12" r="10" />
                      <line x1="2" y1="12" x2="22" y2="12" />
                      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                    </svg>
                    Web Search
                    {webSearchEnabled && <span style={{ marginLeft: 'auto', color: '#10a37f' }}>✓</span>}
                  </button>
                  <button 
                    onClick={() => { onToggleDeepSearch(); setIsMenuOpen(false); }}
                    style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '10px 12px', background: 'transparent', border: 'none', color: '#ececec', borderRadius: '8px', cursor: 'pointer', textAlign: 'left', width: '100%' }}
                    onMouseOver={(e) => e.currentTarget.style.background = 'rgba(255,255,255,0.05)'}
                    onMouseOut={(e) => e.currentTarget.style.background = 'transparent'}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke={deepSearchEnabled ? '#818cf8' : 'currentColor'} strokeWidth="2">
                      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>
                      <polyline points="3.27 6.96 12 12.01 20.73 6.96"/>
                      <line x1="12" y1="22.08" x2="12" y2="12"/>
                    </svg>
                    Deep Research
                    {deepSearchEnabled && <span style={{ marginLeft: 'auto', color: '#818cf8' }}>✓</span>}
                  </button>
                </div>
              )}
            </div>

            <textarea
              ref={textareaRef}
              className="chat-textarea"
              placeholder={currentSessionHash === 'temporary' ? "Type a message in temporary chat..." : "Send a message..."}
              rows={1}
              value={inputValue}
              onChange={handleInputChange}
              onKeyDown={onKeyDown}
              disabled={isStreaming}
            />
            <button
              className="mic-btn"
              onClick={onStartRecording}
              disabled={isStreaming || !currentSessionHash}
              title="Record voice message"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>
                <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                <line x1="12" y1="19" x2="12" y2="22"/>
                <line x1="8" y1="22" x2="16" y2="22"/>
              </svg>
            </button>

            {isStreaming ? (
              <button
                className="stop-btn"
                onClick={onStop}
                title="Stop generating"
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <rect x="7" y="7" width="10" height="10" rx="1.5" />
                </svg>
              </button>
            ) : (
              <button
                className="send-btn"
                onClick={onSend}
                disabled={!inputValue.trim() || !currentSessionHash}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="22" y1="2" x2="11" y2="13"/>
                  <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                </svg>
              </button>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default React.memo(ChatInput);
