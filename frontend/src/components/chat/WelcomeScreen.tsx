import React from 'react';

interface WelcomeScreenProps {
  userName?: string;
  isTemporary?: boolean;
  onSelectChip: (text: string) => void;
}

export const WelcomeScreen: React.FC<WelcomeScreenProps> = ({
  userName = 'Hari',
  isTemporary = false,
  onSelectChip,
}) => {
  const chips = [
    {
      title: "Structure today's focus",
      prompt: 'Help me structure my main focus goals for today.',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--purple">
          <circle cx="12" cy="12" r="10" />
          <polyline points="12 6 12 12 16 14" />
        </svg>
      ),
    },
    {
      title: 'Review focus goals',
      prompt: "Let's review my active goals and habits.",
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--green">
          <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
          <polyline points="22 4 12 14.01 9 11.01" />
        </svg>
      ),
    },
    {
      title: 'Set evening check-in',
      prompt: 'Remind me to check in tonight at 8 PM for an evening review.',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--amber">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9m11 13a3 3 0 0 1-6 0" />
        </svg>
      ),
    },
    {
      title: 'Brainstorm priorities',
      prompt: 'Brainstorm strategic priorities and potential blockers for this week.',
      icon: (
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="status-icon--purple">
          <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
        </svg>
      ),
    },
  ];

  return (
    <div className="welcome-screen" role="region" aria-label="Welcome and conversation starters">
      <div className="welcome-logo" aria-hidden="true">
        <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z" />
          <path d="M12 16v-4" />
          <path d="M12 8h.01" />
        </svg>
      </div>

      <h1 className="welcome-title">
        {isTemporary ? 'Temporary AI Mentoring' : `What's on your mind, ${userName}?`}
      </h1>

      <p className="welcome-desc">
        {isTemporary
          ? 'This conversation is held in temporary memory. Nothing you say here will be saved to your permanent history.'
          : 'Ask questions, brainstorm ideas, reflect on decisions, or review your focus goals.'}
      </p>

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
