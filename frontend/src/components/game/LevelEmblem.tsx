import React from 'react';

export interface LevelEmblemProps {
  level: number;
  size: 'hud' | 'hero' | 'burst';
}

/** Hexagon level badge: two clip-path layers give the gradient border. */
export const LevelEmblem: React.FC<LevelEmblemProps> = ({ level, size }) => (
  <span className={`game-emblem game-emblem--${size}`}>
    <span className="game-emblem-inner">
      <span className="game-emblem-lv">Lv </span>
      <span className="game-emblem-num">{level}</span>
    </span>
  </span>
);
