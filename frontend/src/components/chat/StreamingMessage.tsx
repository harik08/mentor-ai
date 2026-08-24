import React, { useState, useEffect, useRef } from 'react';
import { useStream } from '../../context/StreamContext';
import { useStreamSubscription } from '../../hooks/useStreamSubscription';
import { parseMarkdown } from '../../utils/markdown';
import type { Message, ResearchPlan } from '../../types';

const CHARS_PER_MS = 0.09; // ≈ 90 chars/second, frame-rate independent

interface StreamingMessageProps {
  sessionHash: string;
  onStreamComplete: (finalMsg: Message) => void;
  onProceedResearch?: (plan: ResearchPlan, query: string) => void;
  onCancelResearch?: () => void;
  onSpeakToggle?: (content: string) => void;
  isSpeaking?: boolean;
}

export const StreamingMessage: React.FC<StreamingMessageProps> = ({
  sessionHash,
  onStreamComplete,
  onProceedResearch,
  onCancelResearch,
  onSpeakToggle,
  isSpeaking = false,
}) => {
  const streamApi = useStream();
  const stream = useStreamSubscription(sessionHash);

  const [displayedContent, setDisplayedContent] = useState<string>('');
  const [isThoughtOpen, setIsThoughtOpen] = useState<boolean>(true);

  const charIndexRef = useRef<number>(0);
  const lastTimeRef = useRef<number | null>(null);
  const rafIdRef = useRef<number | null>(null);
  const streamRef = useRef(stream);

  useEffect(() => {
    streamRef.current = stream;
  }, [stream]);

  useEffect(() => {
    if (!stream) {
      if (rafIdRef.current) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      return;
    }

    // Check if research plan response (no text typewriter needed)
    if (stream.research_plan) {
      if (rafIdRef.current) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      return;
    }

    const animate = (time: number) => {
      const currentStream = streamRef.current;
      if (!currentStream) return;

      if (lastTimeRef.current === null) {
        lastTimeRef.current = time;
      }

      const elapsedMs = time - lastTimeRef.current;
      lastTimeRef.current = time;

      const raw = currentStream.rawContent || '';
      const pending = raw.length - charIndexRef.current;

      if (currentStream.phase !== 'thinking' && pending > 0) {
        const advance = Math.max(1, Math.min(pending, Math.max(1, Math.round(elapsedMs * CHARS_PER_MS))));
        charIndexRef.current += advance;
        setDisplayedContent(raw.substring(0, charIndexRef.current));
      }

      if (pending <= 0 && currentStream.isNetworkDone) {
        // Stream completed!
        const finalMessage: Message = {
          role: 'ai',
          content: raw,
          thought: currentStream.thought || undefined,
        };
        if (currentStream.task_proposal) {
          finalMessage.task_proposal = currentStream.task_proposal;
          finalMessage.task_status = currentStream.task_proposal.auto_executed ? 'scheduled' : 'pending';
        }
        if (currentStream.action_bridge) {
          finalMessage.action_bridge = {
            ...currentStream.action_bridge,
            status: currentStream.action_bridge.auto_executed ? 'added' : (currentStream.action_bridge.status || 'pending'),
          };
        }

        streamApi.clear(sessionHash);
        onStreamComplete(finalMessage);
        return;
      }

      rafIdRef.current = requestAnimationFrame(animate);
    };

    rafIdRef.current = requestAnimationFrame(animate);

    return () => {
      if (rafIdRef.current) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
    };
  }, [stream, sessionHash, streamApi, onStreamComplete]);

  if (!stream) return null;

  return (
    <div className="message-row ai" role="article" aria-label="Assistant message" aria-live="polite" aria-busy="true">
      <div className="message-bubble">
        {/* Research Plan Approval Card */}
        {stream.research_plan && (
          <div className="research-plan-card">
            <div className="research-plan-header">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
                <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
                <line x1="12" y1="22.08" x2="12" y2="12" />
              </svg>
              <span>Deep Research Plan</span>
            </div>
            <div className="research-plan-body">
              <h4 className="research-plan-title">{stream.research_plan.title}</h4>
              <p className="research-plan-summary">{stream.research_plan.summary}</p>
              <div className="research-plan-queries">
                <span className="research-queries-label">Search Queries:</span>
                <ul className="research-query-list">
                  {stream.research_plan.sub_queries.map((q, i) => (
                    <li key={i}>
                      <span className="query-index">{i + 1}.</span> {q}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
            <div className="research-plan-actions">
              <button
                className="research-proceed-btn"
                onClick={() => {
                  const plan = stream.research_plan!;
                  const query = stream.research_query || '';
                  streamApi.clear(sessionHash);
                  onProceedResearch?.(plan, query);
                }}
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <polygon points="5 3 19 12 5 21 5 3" />
                </svg>
                Proceed with Research
              </button>
              <button
                className="research-cancel-btn"
                onClick={() => {
                  streamApi.clear(sessionHash);
                  onCancelResearch?.();
                }}
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {!stream.research_plan && (
          <>
            {stream.phase === 'thinking' && !stream.thought && (
              <div className="thinking-indicator">
                <svg className="thinking-brain" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" />
                  <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" />
                </svg>
                <span className="thinking-text">Thinking</span>
                <span className="thinking-dots">
                  <span>.</span>
                  <span>.</span>
                  <span>.</span>
                </span>
              </div>
            )}

            {stream.thought && (
              <div className="thought-log-container">
                <div className="thought-log-header" onClick={() => setIsThoughtOpen(!isThoughtOpen)}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" />
                    <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" />
                  </svg>
                  Thought for a moment
                  <span className={`thought-log-arrow ${isThoughtOpen ? 'open' : ''}`}>
                    <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                      <path d="m6 9 6 6 6-6" />
                    </svg>
                  </span>
                </div>
                {isThoughtOpen && <div className="thought-log-body">{stream.thought}</div>}
              </div>
            )}

            {stream.task_proposal && (
              <div className="task-proposal-card">
                <div className="task-proposal-header">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
                    <line x1="16" y1="2" x2="16" y2="6" />
                    <line x1="8" y1="2" x2="8" y2="6" />
                    <line x1="3" y1="10" x2="21" y2="10" />
                  </svg>
                  <span>Schedule Reminder?</span>
                </div>
                <div className="task-proposal-body">
                  <strong>{stream.task_proposal.title}</strong>
                </div>
              </div>
            )}

            {displayedContent && parseMarkdown(displayedContent)}
            {stream.phase === 'streaming' && <span className="typing-cursor" />}

            {displayedContent && (
              <div className="feedback-row">
                <button
                  className={`feedback-btn speak ${isSpeaking ? 'active-speech' : ''}`}
                  onClick={() => onSpeakToggle?.(stream.rawContent)}
                  title={isSpeaking ? 'Stop speaking' : 'Speak response'}
                >
                  {isSpeaking ? (
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="speaking-wave-icon">
                      <rect x="6" y="6" width="12" height="12" rx="2" />
                    </svg>
                  ) : (
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M11 5L6 9H2v6h4l5 4V5z" />
                      <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
                      <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
                    </svg>
                  )}
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
};

export default React.memo(StreamingMessage);
