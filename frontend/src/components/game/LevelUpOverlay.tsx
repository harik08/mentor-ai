import React, { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { LevelEmblem } from './LevelEmblem';

export interface LevelUpOverlayProps {
  level: number;
  rank: string;
  onDismiss: () => void;
}

export const LEVEL_UP_AUTO_DISMISS_MS = 6000;

export const LevelUpOverlay: React.FC<LevelUpOverlayProps> = ({ level, rank, onDismiss }) => {
  useEffect(() => {
    const timer = window.setTimeout(onDismiss, LEVEL_UP_AUTO_DISMISS_MS);
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' || event.key === 'Enter') onDismiss();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('keydown', onKey);
    };
  }, [onDismiss]);

  const content = (
    <div className="game-levelup" role="dialog" aria-modal="true" aria-label={`Level up. Level ${level}, ${rank}`} onClick={onDismiss}>
      <div className="game-levelup-beam" aria-hidden="true" />
      <div className="game-levelup-rings" aria-hidden="true"><span /><span /><span /></div>
      <div className="game-levelup-card">
        <span className="game-levelup-kicker">Level up</span>
        <LevelEmblem level={level} size="burst" />
        <span className="game-levelup-rank">{rank}</span>
        <button type="button" className="game-btn game-levelup-btn" onClick={onDismiss} autoFocus>
          Continue
        </button>
      </div>
    </div>
  );
  return typeof document !== 'undefined' ? createPortal(content, document.body) : content;
};
