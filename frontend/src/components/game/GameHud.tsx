import React from 'react';
import { useGameContext } from '../../hooks/useGame';
import { GameBar } from './GameBar';
import { LevelEmblem } from './LevelEmblem';

export const HP_LOW_RATIO = 0.3;

/** Compact Lv / XP / HP readout for the chat header. Tapping opens the Status Window. */
export const GameHud: React.FC = () => {
  const game = useGameContext();
  const status = game?.status;
  if (!game || !status) return null;

  const penalty = status.penalty_zone?.active === true;
  const low = status.max_hp > 0 && status.hp / status.max_hp < HP_LOW_RATIO;
  const summary = `Status window. Level ${status.level}, ${status.rank}. XP ${status.xp_into_level} of ${status.xp_to_next}. HP ${status.hp} of ${status.max_hp}${penalty ? '. Penalty zone active' : ''}`;

  return (
    <button
      type="button"
      className={`game-hud ${penalty ? 'is-penalty' : ''}`}
      onClick={game.openStatusWindow}
      aria-label={summary}
      title={`${status.rank} · XP ${status.xp_into_level}/${status.xp_to_next} · HP ${status.hp}/${status.max_hp}`}
    >
      <LevelEmblem level={status.level} size="hud" />
      <span className="game-hud-bars" aria-hidden="true">
        <GameBar kind="xp" slim value={status.xp_into_level} max={status.xp_to_next} label="XP" />
        <GameBar kind="hp" slim value={status.hp} max={status.max_hp} label="HP" low={low || penalty} pulsing={penalty} />
      </span>
    </button>
  );
};
