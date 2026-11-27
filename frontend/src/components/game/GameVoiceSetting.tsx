import React, { useEffect, useState } from 'react';
import { Field } from '../ui/Field';
import { Switch } from '../ui/Switch';
import { useGameContext } from '../../hooks/useGame';
import { getErrorMessage } from '../../utils/apiClient';
import { getGameStatus, isGameStatus, requestGameRefresh, setGamePreferences } from '../../utils/gameApi';

export interface GameVoiceSettingProps {
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

/** "Mentor speaks in game mode" toggle (POST /api/game/preferences). */
export const GameVoiceSetting: React.FC<GameVoiceSettingProps> = ({ onNotify }) => {
  const game = useGameContext();
  const shared = game?.status?.mentor_game_voice;
  const [local, setLocal] = useState<boolean | null>(null);
  const [saving, setSaving] = useState(false);
  const checked = local ?? shared ?? null;

  useEffect(() => {
    if (shared !== undefined) return;
    let ignore = false;
    getGameStatus()
      .then((data) => { if (!ignore && isGameStatus(data)) setLocal(!!data.mentor_game_voice); })
      .catch(() => { /* leave the switch disabled */ });
    return () => { ignore = true; };
  }, [shared]);

  const change = async (next: boolean) => {
    if (saving) return;
    const previous = checked;
    setLocal(next);
    setSaving(true);
    try {
      await setGamePreferences({ mentor_game_voice: next });
      requestGameRefresh();
    } catch (error) {
      setLocal(previous);
      onNotify?.({ title: 'Could not save', desc: getErrorMessage(error, 'Please retry.'), type: 'error' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Field
      label="Mentor speaks in game mode"
      description="Lets the mentor use levels, quests and HP when motivating you. It stays plain and human during hard moments."
      htmlFor="game-voice-switch"
    >
      <Switch
        id="game-voice-switch"
        aria-label="Mentor speaks in game mode"
        checked={checked === true}
        disabled={checked === null || saving}
        onChange={change}
      />
    </Field>
  );
};
