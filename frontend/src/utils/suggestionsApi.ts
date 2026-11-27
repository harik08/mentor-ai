import { API_BASE } from '../config';
import { ApiError, privateFetch } from './apiClient';
import type { Goal, GoalStatus, Suggestion, SuggestionEdits } from '../types';
import { requestGameRefresh } from './gameApi';

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body) headers.set('Content-Type', 'application/json');
  const response = await privateFetch(`${API_BASE}${path}`, { ...init, headers });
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

const OWNER_ID = 12345;

export const GOALS_CHANGED_EVENT = 'goals:changed';
/** Tell the calendar, status window and anything else listing goals to reload. */
export const notifyGoalsChanged = () => {
  requestGameRefresh();
  if (typeof window !== 'undefined') window.dispatchEvent(new Event(GOALS_CHANGED_EVENT));
};

export const SUGGESTIONS_CHANGED_EVENT = 'suggestions:changed';

export interface AcceptResult { suggestion: Suggestion; goal_id?: number; commitment_id?: number }

export const getSuggestions = async (status = 'pending') => {
  const data = await request<Suggestion[]>(`/api/suggestions?status=${encodeURIComponent(status)}`);
  return Array.isArray(data) ? data : [];
};
export const acceptSuggestion = (id: number, edits: SuggestionEdits = {}) =>
  request<AcceptResult>(`/api/suggestions/${id}/accept`, { method: 'POST', body: JSON.stringify(edits) });
export const dismissSuggestion = (id: number, forever = false) =>
  request<Suggestion>(`/api/suggestions/${id}/dismiss`, { method: 'POST', body: JSON.stringify({ forever }) });
export const snoozeSuggestion = (id: number) =>
  request<Suggestion>(`/api/suggestions/${id}/snooze`, { method: 'POST' });

export interface Opener { text: string; day: string; part: string }
export const getOpener = () => request<Opener>('/api/conversation/opener');

export const getGoals = async () => {
  const data = await request<{ goals?: Goal[] } | Goal[]>(`/api/goals?user_id=${OWNER_ID}`);
  const list = Array.isArray(data) ? data : data?.goals;
  return Array.isArray(list) ? list : [];
};
export interface GoalPatch {
  title?: string; status?: GoalStatus; progress?: number; due_date?: string; category?: string; why?: string;
}
export const createGoal = (goal: { title: string; category?: string; due_date?: string }) =>
  request<unknown>('/api/goals', { method: 'POST', body: JSON.stringify({ user_id: OWNER_ID, category: 'General', ...goal }) });
export const updateGoal = (id: number, patch: GoalPatch) =>
  request<unknown>(`/api/goals/${id}`, { method: 'PUT', body: JSON.stringify(patch) });
export const deleteGoal = (id: number) => request<unknown>(`/api/goals/${id}`, { method: 'DELETE' });

/** Merge incoming suggestions into the list by id (newer data wins), keeping only pending ones. */
export const mergeSuggestions = (current: Suggestion[], incoming: Suggestion[]): Suggestion[] => {
  const byId = new Map(current.map((s) => [s.id, s]));
  for (const item of incoming) if (item && typeof item.id === 'number') byId.set(item.id, item);
  return [...byId.values()].filter((s) => !s.status || s.status === 'pending');
};
