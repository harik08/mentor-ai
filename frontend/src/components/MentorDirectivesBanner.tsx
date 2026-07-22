import React, { useEffect, useState, useCallback } from 'react';
import { API_BASE } from '../config';
import type { MentorStatus, MentorDirective } from '../types';

interface MentorDirectivesBannerProps {
  userId: number;
  onSendMessage?: (msg: string) => void;
}

export const MentorDirectivesBanner: React.FC<MentorDirectivesBannerProps> = ({ userId, onSendMessage }) => {
  const [mentorStatus, setMentorStatus] = useState<MentorStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [showInfo, setShowInfo] = useState(false);

  const fetchStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/mentor/status?user_id=${userId}`);
      if (res.ok) {
        const data = await res.json();
        setMentorStatus(data);
      }
    } catch (err) {
      console.error('Error fetching mentor status:', err);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    fetchStatus();
    // Poll every 30 seconds to keep directives up to date
    const interval = setInterval(fetchStatus, 30000);
    return () => clearInterval(interval);
  }, [fetchStatus]);

  const handleVerify = async (directiveId: number, status: 'verified' | 'failed') => {
    try {
      const res = await fetch(`${API_BASE}/api/mentor/directives/${directiveId}/verify`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, verification_notes: 'User reported via status banner' })
      });
      if (res.ok) {
        fetchStatus();
      }
    } catch (err) {
      console.error('Error updating directive status:', err);
    }
  };

  const handleReportInChat = (directiveText: string) => {
    if (onSendMessage) {
      onSendMessage(`I am reporting on my action item: "${directiveText}"`);
    }
  };

  if (loading && !mentorStatus) return null;
  if (!mentorStatus) return null;

  // Progressive Disclosure: If there are no directives set for today, hide the top banner to keep UI clean
  const hasDirectives = mentorStatus.directives && mentorStatus.directives.length > 0;
  if (!hasDirectives) return null;

  const protocolLabels: Record<string, { label: string; className: string; description: string }> = {
    enforcement: {
      label: 'High Accountability Mode',
      className: 'protocol-enforcement',
      description: 'Focused momentum & tight tracking active.'
    },
    standard: {
      label: 'Active Coaching Mode',
      className: 'protocol-standard',
      description: 'Daily habit & focus goal tracking.'
    },
    recovery: {
      label: 'Refocus & Recovery Mode',
      className: 'protocol-recovery',
      description: 'Building baseline momentum step by step.'
    }
  };

  const currentProtocol = protocolLabels[mentorStatus.protocol] || protocolLabels.standard;

  return (
    <div className={`mentor-directives-banner ${currentProtocol.className}`}>
      <div className="mentor-banner-header">
        <div className="mentor-protocol-badge">
          <span className="protocol-dot" />
          <span className="protocol-title">{currentProtocol.label}</span>
          <span className="protocol-desc">{currentProtocol.description}</span>
        </div>

        <div className="mentor-compliance-score" onClick={() => setShowInfo(!showInfo)} title="Click for score details">
          <span className="score-label">FOCUS CONSISTENCY</span>
          <span className="score-value">{mentorStatus.compliance_score}%</span>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginLeft: '4px', opacity: 0.7 }}>
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="16" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12.01" y2="8" />
          </svg>
        </div>
      </div>

      {showInfo && (
        <div className="banner-info-popover">
          <p>
            <strong>Focus Consistency Score ({mentorStatus.compliance_score}%):</strong> Represents your completion rate on action items set during mentor check-ins over the past 7 days.
          </p>
        </div>
      )}

      <div className="mentor-directives-list">
        <div className="directives-header-text">TODAY'S ACTION FOCUS</div>
        {mentorStatus.directives.map((d: MentorDirective) => (
          <div key={d.id} className={`directive-item ${d.status}`}>
            <div className="directive-content">
              <span className="directive-bullet">▪</span>
              <span className="directive-text">{d.directive}</span>
            </div>
            <div className="directive-actions">
              {d.status === 'assigned' ? (
                <>
                  <button
                    className="directive-btn report-btn"
                    onClick={() => handleReportInChat(d.directive)}
                    title="Discuss or report progress in chat"
                  >
                    Discuss
                  </button>
                  <button
                    className="directive-btn verify-btn"
                    onClick={() => handleVerify(d.id, 'verified')}
                  >
                    Completed
                  </button>
                  <button
                    className="directive-btn fail-btn"
                    onClick={() => handleVerify(d.id, 'failed')}
                  >
                    Postpone
                  </button>
                </>
              ) : (
                <span className={`directive-status-badge ${d.status}`}>
                  {d.status === 'verified' ? 'DONE' : d.status.toUpperCase()}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
