import React from 'react';

interface LifeAuditPromptBannerProps {
  onStartAudit: () => void;
  onDismiss?: () => void;
}

export const LifeAuditPromptBanner: React.FC<LifeAuditPromptBannerProps> = ({ onStartAudit, onDismiss }) => {
  return (
    <div className="life-audit-prompt-banner">
      <div className="audit-prompt-info">
        <span className="audit-prompt-tag">FOCUS PROFILE</span>
        <span className="audit-prompt-title">Personalize your AI Mentor</span>
        <span className="audit-prompt-desc">
          Share your daily routine, goals, and focus areas so your mentor can tailor its guidance to your lifestyle.
        </span>
      </div>
      <div className="audit-prompt-actions" style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
        <button className="audit-prompt-action-btn" onClick={onStartAudit}>
          Set Up Profile
        </button>
        {onDismiss && (
          <button className="audit-prompt-dismiss-btn" onClick={onDismiss} title="Dismiss for now" style={{ background: 'transparent', border: 'none', color: 'rgba(255,255,255,0.5)', cursor: 'pointer', fontSize: '13px', padding: '6px' }}>
            Later
          </button>
        )}
      </div>
    </div>
  );
};
