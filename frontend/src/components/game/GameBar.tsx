import React from 'react';

export interface GameBarProps {
  kind: 'xp' | 'hp' | 'stat' | 'boss';
  value: number;
  max: number;
  label: string;
  low?: boolean;
  pulsing?: boolean;
  slim?: boolean;
  /** Per-stat colour (game-bar--str, ...). */
  stat?: string;
  /** Wrap in a tick-mark overlay (every 10%). */
  ticks?: boolean;
}

/** A native <progress> so the fill needs no inline style. */
export const GameBar: React.FC<GameBarProps> = ({ kind, value, max, label, low, pulsing, slim, stat, ticks }) => {
  const safeMax = Math.max(1, max);
  const safeValue = Math.min(Math.max(0, value), safeMax);
  const classes = ['game-bar', `game-bar--${kind}`];
  if (stat) classes.push(`game-bar--${stat}`);
  if (low) classes.push('is-low');
  if (pulsing) classes.push('is-pulsing');
  if (slim) classes.push('is-slim');
  const bar = <progress className={classes.join(' ')} value={safeValue} max={safeMax} aria-label={label} />;
  return ticks ? <span className="game-bar-wrap">{bar}</span> : bar;
};
