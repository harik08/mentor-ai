import React, { useState, useCallback } from 'react';

export interface MessageActionsProps {
  content: string;
  index: number;
  rating?: 'thumbs_up' | 'thumbs_down';
  isSpeaking?: boolean;
  isStreaming?: boolean;
  onFeedback?: (index: number, rating: 'thumbs_up' | 'thumbs_down') => void;
  onSpeakToggle?: (content: string) => void;
  onRegenerate?: (index: number) => void;
}

export const MessageActions: React.FC<MessageActionsProps> = ({
  content,
  index,
  rating,
  isSpeaking = false,
  isStreaming = false,
  onFeedback,
  onSpeakToggle,
  onRegenerate,
}) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = useCallback(async () => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        await navigator.clipboard.writeText(content);
      } else if (typeof document !== 'undefined' && typeof document.execCommand === 'function') {
        const textarea = document.createElement('textarea');
        textarea.value = content;
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.focus();
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch (err) {
      console.error('Failed to copy message:', err);
    }
  }, [content]);

  return (
    <div className="message-action-row" role="toolbar" aria-label="Message actions">
      {/* Copy Button */}
      <button
        className={`message-action-btn ${copied ? 'is-copied' : ''}`}
        onClick={handleCopy}
        aria-label={copied ? 'Copied to clipboard' : 'Copy message'}
        data-tip={copied ? 'Copied!' : 'Copy'}
      >
        {copied ? (
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="code-copy-check">
            <polyline points="20 6 9 17 4 12" />
          </svg>
        ) : (
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
            <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
          </svg>
        )}
      </button>

      {/* TTS Read Aloud */}
      {onSpeakToggle && (
        <button
          className={`message-action-btn ${isSpeaking ? 'is-active' : ''}`}
          onClick={() => onSpeakToggle(content)}
          aria-label={isSpeaking ? 'Stop reading aloud' : 'Read message aloud'}
          data-tip={isSpeaking ? 'Stop reading' : 'Read aloud'}
        >
          {isSpeaking ? (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" />
            </svg>
          ) : (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
              <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
              <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
            </svg>
          )}
        </button>
      )}

      {/* 👍 Thumbs Up */}
      {onFeedback && (
        <button
          className={`message-action-btn ${rating === 'thumbs_up' ? 'is-active is-positive' : ''}`}
          onClick={() => onFeedback(index, 'thumbs_up')}
          aria-label="Good response"
          aria-pressed={rating === 'thumbs_up'}
          data-tip="Good response"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3" />
          </svg>
        </button>
      )}

      {/* 👎 Thumbs Down */}
      {onFeedback && (
        <button
          className={`message-action-btn ${rating === 'thumbs_down' ? 'is-active is-negative' : ''}`}
          onClick={() => onFeedback(index, 'thumbs_down')}
          aria-label="Bad response"
          aria-pressed={rating === 'thumbs_down'}
          data-tip="Bad response"
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M10 15v4a3 3 0 0 0 3 3l4-9V2H5.72a2 2 0 0 0-2 1.7l-1.38 9a2 2 0 0 0 2 2.3zm7-13h3a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-3" />
          </svg>
        </button>
      )}

      {/* Regenerate */}
      {onRegenerate && (
        <button
          className="message-action-btn"
          onClick={() => onRegenerate(index)}
          disabled={isStreaming}
          aria-label="Regenerate response"
          data-tip={isStreaming ? 'Streaming...' : 'Try again'}
        >
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M21.5 2v6h-6M2.5 22v-6h6" />
            <path d="M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.3" />
          </svg>
        </button>
      )}
    </div>
  );
};
