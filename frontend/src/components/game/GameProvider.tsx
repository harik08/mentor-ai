import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { GameContext, useGame, type GameContextValue } from '../../hooks/useGame';
import { ackGame } from '../../utils/gameApi';
import { LevelUpOverlay } from './LevelUpOverlay';
import { StatusWindow } from './StatusWindow';

export interface GameProviderProps {
  children: React.ReactNode;
  notify?: (text: string, kind?: 'error' | 'success' | 'info') => void;
}

export const GameProvider: React.FC<GameProviderProps> = ({ children, notify }) => {
  const game = useGame();
  const { status, refresh } = game;
  const [windowOpen, setWindowOpen] = useState(false);
  const [overlayLevel, setOverlayLevel] = useState<{ level: number; rank: string } | null>(null);
  const statusRef = useRef(status);
  const handled = useRef(new Set<string>());
  const toasted = useRef(new Set<string>());
  useEffect(() => { statusRef.current = status; }, [status]);

  const openStatusWindow = useCallback(() => setWindowOpen(true), []);

  // Level-ups: show the newest one, ack on dismissal.
  useEffect(() => {
    const pending = status?.pending_level_ups ?? [];
    if (!pending.length || overlayLevel) return;
    const top = pending.reduce((a, b) => (b.level > a.level ? b : a));
    const key = `lv:${top.level}`;
    if (handled.current.has(key)) return;
    handled.current.add(key);
    setOverlayLevel({ level: top.level, rank: top.rank });
  }, [status, overlayLevel]);

  // New titles: toast once; ack immediately unless a level-up moment will ack them.
  useEffect(() => {
    if (!status) return;
    const fresh = (status.new_titles ?? []).filter((t) => !toasted.current.has(t.key));
    fresh.forEach((t) => {
      toasted.current.add(t.key);
      notify?.(`New title: ${t.name}`, 'success');
    });
    if (fresh.length && !(status.pending_level_ups ?? []).length) {
      void ackGame(status.level, fresh.map((t) => t.key)).then(() => refresh()).catch(() => {
        fresh.forEach((t) => toasted.current.delete(t.key));
      });
    }
  }, [status, notify, refresh]);

  const dismissOverlay = useCallback(() => {
    const shown = overlayLevel;
    if (!shown) return;
    setOverlayLevel(null);
    const current = statusRef.current;
    const titles = (current?.new_titles ?? []).map((t) => t.key);
    void ackGame(shown.level, titles).then(() => refresh()).catch(() => {
      handled.current.delete(`lv:${shown.level}`);
    });
  }, [overlayLevel, refresh]);

  const value = useMemo<GameContextValue>(() => ({ ...game, openStatusWindow }), [game, openStatusWindow]);

  return (
    <GameContext.Provider value={value}>
      {children}
      {overlayLevel && <LevelUpOverlay level={overlayLevel.level} rank={overlayLevel.rank} onDismiss={dismissOverlay} />}
      {windowOpen && status && (
        <StatusWindow
          status={status}
          onClose={() => setWindowOpen(false)}
          onStatus={game.setStatus}
          onNotify={notify}
        />
      )}
    </GameContext.Provider>
  );
};
