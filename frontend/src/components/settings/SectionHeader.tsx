import React from 'react';

/** One header pattern for every settings section: a title plus a muted description. */
export const SectionHeader: React.FC<{ title: string; description?: string }> = ({ title, description }) => (
  <header className="settings-section-header">
    <h3 className="settings-section-title">{title}</h3>
    {description && <p className="settings-section-subtitle">{description}</p>}
  </header>
);

/** A small icon, one sentence and an optional action for lists with nothing in them yet. */
export const EmptyState: React.FC<{ children: React.ReactNode; className?: string }> = ({ children, className = '' }) => (
  <div className={`settings-empty ${className}`}>
    <svg className="settings-empty-icon" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="3" y="4" width="18" height="16" rx="3" />
      <path d="M3 9h18" />
      <path d="M8 14h5" />
    </svg>
    <p className="settings-empty-text">{children}</p>
  </div>
);
