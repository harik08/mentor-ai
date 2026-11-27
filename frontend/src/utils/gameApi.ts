import { API_BASE } from '../config';
import { ApiError, privateFetch } from './apiClient';
import type {
  Breakdown, BreakdownResult, GameQuests, GameStatus, LedgerEntry, SideQuest,
} from '../types/game';

const BASE = `${API_BASE}/api/game`;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set('Content-Type', 'application/json');
  const response = await privateFetch(`${BASE}${path}`, { ...init, headers });
  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === 'string') message = data.detail;
    } catch { /* keep the generic message */ }
    throw new ApiError(message, response.status);
  }
  try {
    return (await response.json()) as T;
  } catch {
    return undefined as T;
  }
}

export const isGameStatus = (value: unknown): value is GameStatus =>
  !!value && typeof value === 'object'
  && typeof (value as GameStatus).level === 'number'
  && typeof (value as GameStatus).hp === 'number'
  && typeof (value as GameStatus).max_hp === 'number';

export const getGameStatus = () => request<GameStatus>('/status');
export const getGameQuests = () => request<GameQuests>('/quests');
export const getGameLog = (limit = 50) => request<LedgerEntry[]>(`/log?limit=${limit}`);
export const getBreakdowns = (days = 30) => request<Breakdown[]>(`/breakdowns?days=${days}`);
export const logBreakdown = (note: string, intensity: number) =>
  request<BreakdownResult>('/breakdowns', { method: 'POST', body: JSON.stringify({ note, intensity }) });
export const dismissBreakdown = (id: number) => request<unknown>(`/breakdowns/${id}`, { method: 'DELETE' });
export const ackGame = (level: number, titles: string[]) =>
  request<unknown>('/ack', { method: 'POST', body: JSON.stringify({ level, titles }) });
export const setGamePreferences = (prefs: { mentor_game_voice: boolean }) =>
  request<unknown>('/preferences', { method: 'POST', body: JSON.stringify(prefs) });
export const getSideQuests = (status = 'pending') =>
  request<SideQuest[]>(`/side-quests?status=${encodeURIComponent(status)}`);
export const confirmSideQuest = (id: number) => request<unknown>(`/side-quests/${id}/confirm`, { method: 'POST' });
export const rejectSideQuest = (id: number) => request<unknown>(`/side-quests/${id}`, { method: 'DELETE' });

/** Ask the HUD (and anything else listening) to reload the game status now. */
export const GAME_REFRESH_EVENT = 'game:refresh';
export const requestGameRefresh = () => {
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(GAME_REFRESH_EVENT));
};

/** Toast text for the `game` stream event (a breakdown or side quest the mentor noticed), or null. */
export const gameStreamToast = (data: unknown): string | null => {
  const d = (data && typeof data === 'object' ? data : {}) as { breakdown_logged?: boolean; side_quest_id?: number | null; side_quest_title?: string };
  if (d.side_quest_id) return `Side quest found: ${d.side_quest_title || 'something you did'}. Confirm it in your status window.`;
  if (d.breakdown_logged) return 'Logged a breakdown from what you shared. You can dismiss it in your status window.';
  return null;
};
