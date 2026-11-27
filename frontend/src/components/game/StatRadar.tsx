import React from 'react';
import type { GameStat } from '../../types/game';
import { STAT_META, STAT_ORDER } from './statMeta';

const CX = 120;
const CY = 120;
const R = 84;
const LABEL_R = 104;
const RINGS = [0.25, 0.5, 0.75, 1];

const point = (index: number, radius: number): [number, number] => {
  const angle = -Math.PI / 2 + (index * Math.PI * 2) / STAT_ORDER.length;
  return [CX + radius * Math.cos(angle), CY + radius * Math.sin(angle)];
};
const toPoints = (pts: [number, number][]) => pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');

/** Hexagonal radar of the six stat levels. Scale is max(5, highest level). */
export const StatRadar: React.FC<{ stats: GameStat[] }> = ({ stats }) => {
  const levels = STAT_ORDER.map((key) => stats.find((s) => s.key === key)?.level ?? 1);
  const scale = Math.max(5, ...levels);
  const vertices = levels.map((level, i) => point(i, (R * Math.min(level, scale)) / scale));
  const label = `Stat radar: ${STAT_ORDER.map((key, i) => `${STAT_META[key].name} level ${levels[i]}`).join(', ')}`;

  return (
    <svg className="game-radar" viewBox="0 0 240 240" role="img" aria-label={label}>
      {RINGS.map((ring) => (
        <polygon key={ring} className="game-radar-ring" points={toPoints(STAT_ORDER.map((_, i) => point(i, R * ring)))} />
      ))}
      {STAT_ORDER.map((key, i) => {
        const [x, y] = point(i, R);
        return <line key={key} className="game-radar-axis" x1={CX} y1={CY} x2={x.toFixed(1)} y2={y.toFixed(1)} />;
      })}
      <polygon className="game-radar-shape" points={toPoints(vertices)} />
      {STAT_ORDER.map((key, i) => (
        <circle
          key={key}
          className={`game-radar-vertex ${STAT_META[key].colorClass}`}
          cx={vertices[i][0].toFixed(1)}
          cy={vertices[i][1].toFixed(1)}
          r={4}
        />
      ))}
      {STAT_ORDER.map((key, i) => {
        const [x, y] = point(i, LABEL_R);
        return (
          <text
            key={key}
            className={`game-radar-label ${STAT_META[key].colorClass}`}
            x={x.toFixed(1)}
            y={y.toFixed(1)}
            textAnchor="middle"
            dominantBaseline="central"
          >
            {STAT_META[key].abbr}
          </text>
        );
      })}
    </svg>
  );
};
