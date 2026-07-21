import React from 'react';

interface LifeAuditPromptBannerProps {
  onStartAudit: () => void;
}

export const LifeAuditPromptBanner: React.FC<LifeAuditPromptBannerProps> = ({ onStartAudit }) => {
  return (
    <div className="life-audit-prompt-banner">
      <div className="audit-prompt-info">
        <span className="audit-prompt-tag">LIFE AUDIT AVAILABLE</span>
        <span className="audit-prompt-title">Complete your baseline assessment</span>
        <span className="audit-prompt-desc">
          Grant Mentor AI deep context on your sleep schedule, primary distractions, and 90-day non-negotiable goals.
        </span>
      </div>
      <button className="audit-prompt-action-btn" onClick={onStartAudit}>
        Start Assessment
      </button>
    </div>
  );
};
