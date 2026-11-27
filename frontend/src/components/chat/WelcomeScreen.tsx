import React from 'react';

interface WelcomeScreenProps {
  userName?: string;
  isTemporary?: boolean;
  /** The mentor's question about today, shown above the starter chips when it loaded. */
  opener?: string;
  onSelectChip: (text: string) => void;
}

export const WelcomeScreen: React.FC<WelcomeScreenProps> = ({
  userName = 'Hari',
  isTemporary = false,
  opener,
  onSelectChip,
}) => {
  const chips = [
    {
      title: 'Talk it through',
      prompt: 'Something is on my mind and I want to talk it through.',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--purple">
          <circle cx="12" cy="12" r="10" />
          <polyline points="12 6 12 12 16 14" />
        </svg>
      ),
    },
    {
      title: 'Who I want to be',
      prompt: 'Help me get closer to the person I want to become. Where should we start?',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--green">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline points="22 4 12 14.01 9 11.01" />
        </svg>
      ),
    },
    {
      title: 'Plan my evening',
      prompt: 'Help me plan this evening so I actually sleep on time.',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--amber">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9m11 13a3 3 0 0 1-6 0" />
        </svg>
      ),
    },
    {
      title: 'Be honest with me',
      prompt: 'From what you know about me, what am I avoiding right now?',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--purple">
          <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
        </svg>
      ),
    },
  ];

  return (
    <div className="welcome-screen" role="region" aria-label="Welcome and conversation starters">
      <div className="welcome-orb" aria-hidden="true" />

      <h1 className="welcome-title">
        {isTemporary ? 'Temporary AI Mentoring' : opener ? `Hi ${userName}` : `What's on your mind, ${userName}?`}
      </h1>

      <p className="welcome-desc">
        {isTemporary
          ? 'This conversation is held in temporary memory. Nothing you say here will be saved to your permanent history.'
          : opener ? 'Answer below, or pick a starter. You can also tap the voice button and just talk.' : 'Type, or tap the voice button and just talk.'}
      </p>

      {!isTemporary && opener && (
        <div className="welcome-opener" role="note" aria-label="Mentor's question for today">
          <span className="welcome-opener-label">Mentor</span>
          <p className="welcome-opener-text">{opener}</p>
        </div>
      )}

      {!isTemporary && (
        <div className="welcome-starter-chips">
          {chips.map((chip, i) => (
            <button
              key={i}
              type="button"
              className="welcome-chip"
              onClick={() => onSelectChip(chip.prompt)}
              aria-label={`Prompt starter: ${chip.title}`}
            >
              {chip.icon}
              <span>{chip.title}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

export default WelcomeScreen;
