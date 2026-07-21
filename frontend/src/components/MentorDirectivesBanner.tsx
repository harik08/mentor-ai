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
      onSendMessage(`I am reporting on directive: "${directiveText}"`);
    }
  };

  if (loading && !mentorStatus) return null;
  if (!mentorStatus) return null;

  const protocolLabels: Record<string, { label: string; className: string; description: string }> = {
    enforcement: {
      label: 'ENFORCEMENT PROTOCOL',
      className: 'protocol-enforcement',
      description: 'High discipline active. Zero excuses tolerated.'
    },
    standard: {
      label: 'STANDARD COACHING',
      className: 'protocol-standard',
      description: 'Active directive tracking.'
    },
    recovery: {
      label: 'RECOVERY PROTOCOL',
      className: 'protocol-recovery',
      description: 'Baseline recovery active.'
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
        <div className="mentor-compliance-score">
          <span className="score-label">COMPLIANCE RATING</span>
          <span className="score-value">{mentorStatus.compliance_score}%</span>
        </div>
      </div>

      {mentorStatus.directives && mentorStatus.directives.length > 0 && (
        <div className="mentor-directives-list">
          <div className="directives-header-text">ACTIVE MENTOR DIRECTIVES FOR TODAY</div>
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
                      Report Progress
                    </button>
                    <button
                      className="directive-btn verify-btn"
                      onClick={() => handleVerify(d.id, 'verified')}
                    >
                      Verified
                    </button>
                    <button
                      className="directive-btn fail-btn"
                      onClick={() => handleVerify(d.id, 'failed')}
                    >
                      Missed
                    </button>
                  </>
                ) : (
                  <span className={`directive-status-badge ${d.status}`}>
                    {d.status.toUpperCase()}
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
