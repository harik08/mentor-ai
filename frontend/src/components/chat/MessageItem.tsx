import React, { useCallback, useState } from 'react';
import type { Message } from '../../types';
import { Markdown } from './Markdown';
import { MessageActions } from './MessageActions';
import { formatWhen } from './formatWhen';

export interface MessageItemProps {
  msg: Message;
  index: number;
  currentSessionHash: string;
  rating?: 'thumbs_up' | 'thumbs_down';
  isThoughtOpen: boolean;
  isStreaming?: boolean;
  onToggleThought: (index: number) => void;
  onFeedback: (msgIndex: number, rating: 'thumbs_up' | 'thumbs_down') => void;
  isSpeaking: boolean;
  onSpeakToggle: (index: number, content: string) => void;
  onApproveTask: (index: number) => void;
  onDeclineTask: (index: number) => void;
  onAddToCalendar?: (index: number) => void;
  onApproveActionBridge?: (index: number) => void;
  onDeclineActionBridge?: (index: number) => void;
  onActionClick?: (action: string, msgIndex: number, newScheduleTime?: string) => void;
  onRegenerate?: (index: number) => void;
  onEditUserMessage?: (content: string) => void;
}

const MessageItem: React.FC<MessageItemProps> = ({
  msg,
  index,
  currentSessionHash,
  rating,
  isThoughtOpen,
  isStreaming = false,
  onToggleThought,
  onFeedback,
  isSpeaking,
  onSpeakToggle,
  onApproveTask,
  onDeclineTask,
  onAddToCalendar,
  onApproveActionBridge,
  onDeclineActionBridge,
  onActionClick,
  onRegenerate,
  onEditUserMessage,
}) => {
  const [userCopied, setUserCopied] = useState(false);
  const [postponing, setPostponing] = useState(false);
  const [newReminderTime, setNewReminderTime] = useState('');

  let displayContent = msg.content;
  let proactiveBadgeText = '';

  const PROACTIVE_LABELS: Record<string, string> = {
    daily_briefing: 'DAILY BRIEFING',
    midday_check: 'DIRECTIVE CHECK',
    silence_t1: 'CHECK-IN',
    silence_t2: 'SILENCE INTERCEPT',
    silence_t3: 'SILENCE INTERCEPT',
    silence_t4: 'ESCALATION',
    emotional_followup: 'EMOTIONAL CHECK-IN',
    overdue_instance: 'OVERDUE',
    repeated_failure: 'PATTERN ALERT',
    deadline_approaching: 'DEADLINE',
  };

  if (msg.role === 'ai') {
    if (msg.proactive_type && PROACTIVE_LABELS[msg.proactive_type]) {
      proactiveBadgeText = PROACTIVE_LABELS[msg.proactive_type];
    } else if (displayContent.startsWith('[PROACTIVE MENTOR BRIEFING]')) {
      proactiveBadgeText = 'PROACTIVE BRIEFING';
      displayContent = displayContent.replace('[PROACTIVE MENTOR BRIEFING]', '').trim();
    } else if (displayContent.startsWith('[PROACTIVE DIRECTIVE CHECK]')) {
      proactiveBadgeText = 'DIRECTIVE CHECK';
      displayContent = displayContent.replace('[PROACTIVE DIRECTIVE CHECK]', '').trim();
    } else if (displayContent.startsWith('[ANTI-GHOSTING INTERCEPT]')) {
      proactiveBadgeText = 'ANTI-GHOSTING INTERCEPT';
      displayContent = displayContent.replace('[ANTI-GHOSTING INTERCEPT]', '').trim();
    } else if (displayContent.startsWith('[PROACTIVE EMOTIONAL FOLLOW-UP]')) {
      proactiveBadgeText = 'EMOTIONAL CHECK-IN';
      displayContent = displayContent.replace('[PROACTIVE EMOTIONAL FOLLOW-UP]', '').trim();
    }

    displayContent = displayContent.replace(/^\[[A-Z0-9_\s-]+\]\s*/, '');
  }

  const handleCopyUser = useCallback(async () => {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(msg.content);
      } else {
        const textarea = document.createElement('textarea');
        textarea.value = msg.content;
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.focus();
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
      }
      setUserCopied(true);
      setTimeout(() => setUserCopied(false), 1500);
    } catch (err) {
      console.error('Failed to copy user message:', err);
    }
  }, [msg.content]);

  // User Message
  if (msg.role === 'user') {
    return (
      <div
        className="message-row user"
        role="article"
        aria-label="Your message"
      >
        <div className="user-message-container">
          <div className="message-bubble">
            <Markdown content={msg.content} />
          </div>

          <div className="user-action-row" role="toolbar" aria-label="User message actions">
            <button
              className={`message-action-btn ${userCopied ? 'is-copied' : ''}`}
              onClick={handleCopyUser}
              aria-label={userCopied ? 'Copied to clipboard' : 'Copy message'}
              data-tip={userCopied ? 'Copied!' : 'Copy'}
            >
              {userCopied ? (
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="code-copy-check">
                  <polyline points="20 6 9 17 4 12" />
                </svg>
              ) : (
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
                  <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
                </svg>
              )}
            </button>

            {onEditUserMessage && (
              <button
                className="message-action-btn"
                onClick={() => onEditUserMessage(msg.content)}
                aria-label="Edit message"
                data-tip="Edit message"
              >
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M12 20h9" />
                  <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" />
                </svg>
              </button>
            )}
          </div>
        </div>
      </div>
    );
  }

  // Assistant Message
  return (
    <div
      className="message-row ai"
      role="article"
      aria-label="Assistant message"
    >
      <div className="ai-message-container">
        {/* Proactive Intervention Badge */}
        {proactiveBadgeText && (
          <div className="proactive-intervention-badge">
            <span className="proactive-badge-dot" />
            <span className="proactive-badge-text">{proactiveBadgeText}</span>
          </div>
        )}

        {/* Reasoning / Internal Monologue Disclosure */}
        {msg.thought && (
          <div className="thought-disclosure-container">
            <button
              className="thought-toggle-btn"
              onClick={() => onToggleThought(index)}
              aria-expanded={isThoughtOpen}
            >
              <svg
                width="12"
                height="12"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
                className={`thought-toggle-chevron ${isThoughtOpen ? 'is-open' : ''}`}
              >
                <polyline points="9 18 15 12 9 6" />
              </svg>
              <span>Thought for a moment</span>
            </button>

            <div className={`thought-animated-wrapper ${isThoughtOpen ? 'is-open' : ''}`}>
              <div className="thought-animated-inner">
                <div className="thought-body-box">
                  {msg.thought}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Task Proposal Card */}
        {msg.task_proposal && msg.task_status === 'pending' && (
          <div className="task-proposal-card">
            <div className="task-proposal-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
                <line x1="16" y1="2" x2="16" y2="6" />
                <line x1="8" y1="2" x2="8" y2="6" />
                <line x1="3" y1="10" x2="21" y2="10" />
              </svg>
              <span className="task-proposal-title">
                {msg.task_proposal.cron_expression ? 'Set Recurring Habit?' : 'Schedule Reminder?'}
              </span>
            </div>
            <div className="task-proposal-body">
              <strong>{msg.task_proposal.title}</strong>
              <div className="task-proposal-time">
                {msg.task_proposal.cron_expression
                  ? `Recurring Habit (${msg.task_proposal.cron_expression}) starting ${formatWhen(msg.task_proposal.schedule_time)}`
                  : formatWhen(msg.task_proposal.schedule_time)}
              </div>
            </div>
            <div className="task-proposal-actions">
              {onAddToCalendar && <button className="btn-primary" onClick={() => onAddToCalendar(index)}>Add to phone calendar</button>}
              <button className={onAddToCalendar ? 'btn-secondary' : 'btn-primary'} onClick={() => onApproveTask(index)}>Approve</button>
              <button className="btn-secondary" onClick={() => onDeclineTask(index)}>Decline</button>
            </div>
            {msg.task_proposal.execution_error && <p role="alert">{msg.task_proposal.execution_error}</p>}
          </div>
        )}

        {/* Task Follow-Up Check-in Card */}
        {msg.task_proposal && msg.task_status === 'pending_checkin' && (
          <div className="task-proposal-card">
            <div className="task-proposal-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <span className="task-proposal-title">Follow Up: {msg.task_proposal.title}</span>
            </div>
            <div className="task-proposal-body">
              <strong>Did you complete this task?</strong>
            </div>
            <div className="task-proposal-actions">
              {msg.task_proposal.actions ? (
                msg.task_proposal.actions.map((action, actionIdx) => (
                  <button
                    key={actionIdx}
                    className="btn-secondary"
                    onClick={() => action === 'Postpone' ? setPostponing(true) : onActionClick?.(action, index)}
                  >
                    {action}
                  </button>
                ))
              ) : (
                <>
                  <button className="btn-primary" onClick={() => onActionClick?.('Yes, completed', index)}>Yes</button>
                  <button className="btn-secondary" onClick={() => onActionClick?.('Not yet', index)}>Not yet</button>
                  <button className="btn-secondary" onClick={() => setPostponing(true)}>Postpone</button>
                </>
              )}
            </div>
            {postponing && <form onSubmit={event => { event.preventDefault(); if (newReminderTime) onActionClick?.('Postpone', index, newReminderTime); }}>
              <label>New reminder time (India time)<input type="datetime-local" required value={newReminderTime} onChange={event => setNewReminderTime(event.target.value)} /></label>
              <button className="btn-primary" type="submit">Save new reminder time</button>
              <button className="btn-secondary" type="button" onClick={() => setPostponing(false)}>Cancel</button>
            </form>}
          </div>
        )}

        {/* Scheduled Status Banner */}
        {msg.task_status === 'scheduled' && (
          <div className="task-proposal-card scheduled-status">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" className="status-icon--green">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <span>
              {msg.task_proposal?.cron_expression
                ? `Recurring Habit Active (${msg.task_proposal.cron_expression})`
                : `Reminder Scheduled for ${msg.task_proposal?.schedule_time ? formatWhen(msg.task_proposal.schedule_time) : ''}`}
            </span>
            {onAddToCalendar && msg.task_proposal?.schedule_time && <button className="btn-secondary btn--sm" onClick={() => onAddToCalendar(index)}>Add to phone calendar</button>}
          </div>
        )}

        {msg.task_status === 'calendar' && (
          <div className="task-proposal-card scheduled-status">
            <span>Calendar event created for “{msg.task_proposal?.title}”. Open the downloaded file to add it.</span>
            {onAddToCalendar && <button className="btn-secondary btn--sm" onClick={() => onAddToCalendar(index)}>Download again</button>}
          </div>
        )}

        {/* Action Bridge Card */}
        {msg.action_bridge && msg.action_bridge.status === 'pending' && (
          <div className="action-bridge-card">
            <div className="action-bridge-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="status-icon--purple">
                <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
              </svg>
              <span className="action-bridge-title">Suggested Goal</span>
            </div>
            <div className="action-bridge-body">
              {msg.action_bridge.core_desire && <div className="action-bridge-desire">"{msg.action_bridge.core_desire}"</div>}
              <div className="action-bridge-goal">
                <strong>Suggested Goal:</strong> {msg.action_bridge.suggested_goal_title}
              </div>
            </div>
            <div className="action-bridge-actions">
              <button className="btn-primary" onClick={() => onApproveActionBridge && onApproveActionBridge(index)}>
                + Add to Action Plan
              </button>
              <button className="btn-secondary" onClick={() => onDeclineActionBridge && onDeclineActionBridge(index)}>
                Dismiss
              </button>
            </div>
            {msg.action_bridge.execution_error && <p role="alert">{msg.action_bridge.execution_error}</p>}
          </div>
        )}

        {/* Action Bridge Added Status */}
        {msg.action_bridge && msg.action_bridge.status === 'added' && (
          <div className="action-bridge-card added-status">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" className="status-icon--green">
              <polyline points="20 6 9 17 4 12" />
            </svg>
            <span>Added "{msg.action_bridge.suggested_goal_title}" to Action Plan Goals!</span>
          </div>
        )}

        {/* Markdown Content */}
        <div className="message-bubble">
          <Markdown content={displayContent} />
        </div>

        {/* Message Actions Row */}
        {currentSessionHash !== 'temporary' && (
          <MessageActions
            content={displayContent}
            index={index}
            rating={rating}
            isSpeaking={isSpeaking}
            isStreaming={isStreaming}
            onFeedback={onFeedback}
            onSpeakToggle={(text) => onSpeakToggle(index, text)}
            onRegenerate={onRegenerate}
          />
        )}
      </div>
    </div>
  );
};

export default React.memo(MessageItem, (prevProps, nextProps) => {
  return (
    prevProps.msg.content === nextProps.msg.content &&
    prevProps.msg.task_status === nextProps.msg.task_status &&
    prevProps.msg.action_bridge?.status === nextProps.msg.action_bridge?.status &&
    prevProps.rating === nextProps.rating &&
    prevProps.isThoughtOpen === nextProps.isThoughtOpen &&
    prevProps.isSpeaking === nextProps.isSpeaking &&
    prevProps.currentSessionHash === nextProps.currentSessionHash &&
    prevProps.index === nextProps.index &&
    prevProps.isStreaming === nextProps.isStreaming
  );
});
