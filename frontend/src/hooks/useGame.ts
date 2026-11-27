import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import type { GameStatus } from '../types/game';
import { GAME_REFRESH_EVENT, getGameStatus, isGameStatus } from '../utils/gameApi';

export const GAME_POLL_MS = 60_000;

export interface GameState {
  status: GameStatus | null;
  loaded: boolean;
  refresh: () => Promise<void>;
  setStatus: (status: GameStatus) => void;
}

/** Loads the game status; refreshes on focus, every ~60s and on `game:refresh`. */
export function useGame(enabled = true): GameState {
  const [status, setStatusState] = useState<GameStatus | null>(null);
  const [loaded, setLoaded] = useState(false);
  const seq = useRef(0);

  const refresh = useCallback(async () => {
    const mine = ++seq.current;
    try {
      const next = await getGameStatus();
      if (mine === seq.current && isGameStatus(next)) setStatusState(next);
    } catch {
      /* keep the last known status; the HUD simply does not update */
    } finally {
      if (mine === seq.current) setLoaded(true);
    }
  }, []);

  const setStatus = useCallback((next: GameStatus) => {
    seq.current += 1;
    setStatusState(next);
  }, []);

  useEffect(() => {
    if (!enabled) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
    const timer = window.setInterval(() => { void refresh(); }, GAME_POLL_MS);
    const onFocus = () => { void refresh(); };
    const onVisible = () => { if (document.visibilityState === 'visible') void refresh(); };
    window.addEventListener('focus', onFocus);
    window.addEventListener(GAME_REFRESH_EVENT, onFocus);
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', onFocus);
      window.removeEventListener(GAME_REFRESH_EVENT, onFocus);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [enabled, refresh]);

  return { status, loaded, refresh, setStatus };
}

export interface GameContextValue extends GameState {
  openStatusWindow: () => void;
}

export const GameContext = createContext<GameContextValue | null>(null);

/** Null outside a GameProvider so isolated components/tests keep working. */
export const useGameContext = () => useContext(GameContext);
