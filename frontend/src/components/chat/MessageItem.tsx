import React from 'react';
import type { Message } from '../../types';
import { parseMarkdown } from '../../utils/markdown';

interface MessageItemProps {
  msg: Message;
  index: number;
  currentSessionHash: string;
  rating?: 'thumbs_up' | 'thumbs_down';
  isThoughtOpen: boolean;
  onToggleThought: (index: number) => void;
  onFeedback: (msgIndex: number, rating: 'thumbs_up' | 'thumbs_down') => void;
  isSpeaking: boolean;
  onSpeakToggle: (index: number, content: string) => void;
  onApproveTask: (index: number) => void;
  onDeclineTask: (index: number) => void;
}

const MessageItem = React.memo(function MessageItem({
  msg,
  index,
  currentSessionHash,
  rating,
  isThoughtOpen,
  onToggleThought,
  onFeedback,
  isSpeaking,
  onSpeakToggle,
  onApproveTask,
  onDeclineTask
}: MessageItemProps) {
  return (
    <div className={`message-row ${msg.role}`}>
      <div className="message-bubble">
        {msg.role === 'ai' && msg.thought && (
          <div className="thought-log-container">
            <div 
              className="thought-log-header" 
              onClick={() => onToggleThought(index)}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z"/>
                <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z"/>
              </svg>
              Internal Monologue
              <span className={`thought-log-arrow ${isThoughtOpen ? 'open' : ''}`}>
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                  <path d="m6 9 6 6 6-6"/>
                </svg>
              </span>
            </div>
            {isThoughtOpen && (
              <div className="thought-log-body">
                {msg.thought}
              </div>
            )}
          </div>
        )}
        
        {msg.role === 'ai' && msg.task_proposal && msg.task_status === 'pending' && (
          <div className="task-proposal-card">
            <div className="task-proposal-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
                <line x1="16" y1="2" x2="16" y2="6"></line>
                <line x1="8" y1="2" x2="8" y2="6"></line>
                <line x1="3" y1="10" x2="21" y2="10"></line>
              </svg>
              <span>Schedule Reminder?</span>
            </div>
            <div className="task-proposal-body">
              <strong>{msg.task_proposal.title}</strong>
              <div className="task-proposal-time">
                {new Date(msg.task_proposal.schedule_time).toLocaleString()}
              </div>
            </div>
            <div className="task-proposal-actions">
              <button className="btn-approve" onClick={() => onApproveTask(index)}>Approve</button>
              <button className="btn-decline" onClick={() => onDeclineTask(index)}>Decline</button>
            </div>
          </div>
        )}
        
        {msg.role === 'ai' && msg.task_status === 'scheduled' && (
          <div className="task-proposal-card scheduled-status">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4ade80" strokeWidth="3">
              <polyline points="20 6 9 17 4 12"></polyline>
            </svg>
            <span>Reminder Scheduled for {new Date(msg.task_proposal!.schedule_time).toLocaleString()}</span>
          </div>
        )}

        {parseMarkdown(msg.content)}
        {/* Speaker & Thumbs Up / Thumbs Down Feedback */}
        {msg.role === 'ai' && (
          <div className="feedback-row">
            <button
              className={`feedback-btn speak ${isSpeaking ? 'active-speech' : ''}`}
              onClick={() => onSpeakToggle(index, msg.content)}
              title={isSpeaking ? "Stop speaking" : "Speak response"}
            >
              {isSpeaking ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="speaking-wave-icon">
                  <rect x="6" y="6" width="12" height="12" rx="2" />
                </svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M11 5L6 9H2v6h4l5 4V5z"/>
                  <path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>
                  <path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>
                </svg>
              )}
            </button>
            {currentSessionHash !== 'temporary' && (
              <>
                <button
                  className={`feedback-btn up ${rating === 'thumbs_up' ? 'active' : ''}`}
                  onClick={() => onFeedback(index, 'thumbs_up')}
                  title="Good response"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M7 10v12"/>
                    <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2h0a3.13 3.13 0 0 1 3 3.88Z"/>
                  </svg>
                </button>
                <button
                  className={`feedback-btn down ${rating === 'thumbs_down' ? 'active' : ''}`}
                  onClick={() => onFeedback(index, 'thumbs_down')}
                  title="Bad response"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M17 14V2"/>
                    <path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22h0a3.13 3.13 0 0 1-3-3.88Z"/>
                  </svg>
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
});

export default MessageItem;
