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
    // eslint-disable-next-line react-hooks/set-state-in-effect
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

  const [isDismissed, setIsDismissed] = useState(false);
  const [hasSeenIntro, setHasSeenIntro] = useState(() => {
    return localStorage.getItem('hasSeenMentorIntro') === 'true';
  });

  const handleDismissBanner = () => {
    setIsDismissed(true);
  };

  const handleDismissIntro = () => {
    setHasSeenIntro(true);
    localStorage.setItem('hasSeenMentorIntro', 'true');
  };

  if (loading && !mentorStatus) return null;
  if (!mentorStatus) return null;
  if (isDismissed) return null;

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
      {!hasSeenIntro && (
        <div className="banner-info-popover glass-panel" style={{ marginBottom: '12px', border: '1px solid var(--accent-color)' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
            <div>
              <strong style={{ display: 'block', marginBottom: '4px', color: 'var(--accent-color)' }}>{currentProtocol.label}</strong>
              <p style={{ fontSize: '13px', margin: 0, color: 'var(--text-secondary)' }}>
                Your AI mentor is actively helping you stay accountable by tracking goals, habits, reminders, and follow-ups.
              </p>
            </div>
            <button onClick={handleDismissIntro} style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', cursor: 'pointer' }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
            </button>
          </div>
        </div>
      )}

      <div className="mentor-banner-header">
        <div className="mentor-protocol-badge">
          <div className="protocol-indicator"></div>
          <div className="protocol-info">
            <span className="protocol-title">{currentProtocol.label}</span>
            <span className="protocol-desc">{currentProtocol.description}</span>
          </div>
        </div>

        <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <div className="mentor-compliance-score" onClick={() => setShowInfo(!showInfo)} title="Click for score details">
            <div className="score-details">
              <span className="score-label">CONSISTENCY</span>
              <span className="score-value">{mentorStatus.compliance_score}%</span>
            </div>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="score-icon">
              <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
              <polyline points="22 4 12 14.01 9 11.01" />
            </svg>
          </div>
          <button onClick={handleDismissBanner} title="Dismiss coaching banner" style={{ background: 'rgba(255,255,255,0.05)', border: 'none', borderRadius: '8px', width: '32px', height: '32px', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text-secondary)', cursor: 'pointer' }}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
          </button>
        </div>
      </div>

      {showInfo && (
        <div className="banner-info-popover glass-panel">
          <p>
            <strong>Focus Consistency Score ({mentorStatus.compliance_score}%):</strong> Represents your completion rate on action items set during mentor check-ins over the past 7 days.
          </p>
        </div>
      )}

      <div className="mentor-directives-list">
        <div className="directives-header-text">ACTIVE DIRECTIVES</div>
        <div className="directives-grid">
          {mentorStatus.directives.map((d: MentorDirective) => (
            <div key={d.id} className={`directive-card ${d.status}`}>
              <div className="directive-content">
                <div className="directive-icon">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <circle cx="12" cy="12" r="10" />
                    <circle cx="12" cy="12" r="4" />
                  </svg>
                </div>
                <span className="directive-text">{d.directive}</span>
              </div>
              <div className="directive-actions">
                {d.status === 'assigned' ? (
                  <>
                    <button className="directive-btn report-btn" onClick={() => handleReportInChat(d.directive)} title="Discuss">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>
                    </button>
                    <button className="directive-btn verify-btn" onClick={() => handleVerify(d.id, 'verified')} title="Completed">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="20 6 9 17 4 12" /></svg>
                    </button>
                    <button className="directive-btn fail-btn" onClick={() => handleVerify(d.id, 'failed')} title="Postpone">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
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
    </div>
  );
};
