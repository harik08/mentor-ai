import React, { useEffect, useState } from 'react';
import { getErrorMessage } from '../../utils/apiClient';
import { acceptSuggestion, dismissSuggestion, notifyGoalsChanged, snoozeSuggestion } from '../../utils/suggestionsApi';
import type { Suggestion, SuggestionEdits, SuggestionKind } from '../../types';

export type SuggestionNotify = (text: string, kind?: 'error' | 'success' | 'info') => void;

export const KIND_KICKER: Record<SuggestionKind, string> = { goal: 'New goal?', habit: 'Daily habit?', task: 'To-do?' };
export const KIND_ADD: Record<SuggestionKind, string> = { goal: 'Add goal', habit: 'Add habit', task: 'Add to-do' };
export const KIND_ADDED: Record<SuggestionKind, string> = { goal: 'Goal added', habit: 'Habit added', task: 'To-do added' };
const KIND_LABEL: Record<SuggestionKind, string> = { goal: 'Goal', habit: 'Daily habit', task: 'To-do' };

interface Props {
  suggestions: Suggestion[];
  /** Called once a suggestion has been answered (accepted, dismissed or snoozed) on the server. */
  onResolved: (id: number) => void;
  onNotify?: SuggestionNotify;
}

export const SuggestionPrompt: React.FC<Props> = ({ suggestions, onResolved, onNotify }) => {
  const current = suggestions[0];
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState('');
  const [kind, setKind] = useState<SuggestionKind>('goal');
  const [dueDate, setDueDate] = useState('');
  const [timeOfDay, setTimeOfDay] = useState('');
  const currentId = current?.id;

  // Each new card starts closed with its own field values.
  useEffect(() => {
    if (!current) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setEditing(false);
    setTitle(current.title);
    setKind(current.kind);
    setDueDate(current.due_date || '');
    setTimeOfDay(current.time_of_day || '');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [currentId]);

  if (!current) return null;

  const run = async (work: () => Promise<void>, failure: string) => {
    if (busy) return;
    setBusy(true);
    try {
      await work();
    } catch (error) {
      onNotify?.(getErrorMessage(error, failure), 'error');
    } finally {
      setBusy(false);
    }
  };

  const accept = (withEdits: boolean) => run(async () => {
    const edits: SuggestionEdits = {};
    let finalKind = current.kind;
    let finalTitle = current.title;
    if (withEdits) {
      finalTitle = title.trim() || current.title;
      finalKind = kind;
      edits.title = finalTitle;
      edits.kind = kind;
      if (kind !== 'habit') edits.due_date = dueDate;
      if (kind === 'habit') edits.time_of_day = timeOfDay;
    }
    await acceptSuggestion(current.id, edits);
    onNotify?.(`${KIND_ADDED[finalKind]}: ${finalTitle}`, 'success');
    notifyGoalsChanged();
    onResolved(current.id);
  }, 'Could not add that. Please try again.');

  const snooze = () => run(async () => {
    await snoozeSuggestion(current.id);
    onResolved(current.id);
  }, 'Could not snooze that.');

  const dismiss = (forever: boolean) => run(async () => {
    await dismissSuggestion(current.id, forever);
    onResolved(current.id);
  }, 'Could not dismiss that.');

  const showDue = kind !== 'habit';

  return (
    <section className="suggestion-card" role="region" aria-label="Mentor suggestion" aria-live="polite">
      <div className="suggestion-head">
        <span className="suggestion-kicker">{KIND_KICKER[current.kind]}</span>
        {suggestions.length > 1 && (
          <span className="suggestion-count">1 of {suggestions.length}</span>
        )}
        <button type="button" className="suggestion-close" onClick={() => void dismiss(false)} disabled={busy} aria-label="Close suggestion">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" /></svg>
        </button>
      </div>

      <h3 className="suggestion-title">{current.title}</h3>
      {current.why && <p className="suggestion-why">{current.why}</p>}
      {current.goal_title && <p className="suggestion-goal">for: {current.goal_title}</p>}

      {editing && (
        <form className="suggestion-form" onSubmit={(event) => { event.preventDefault(); void accept(true); }}>
          <label className="suggestion-field">
            <span>Title</span>
            <input type="text" value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} required />
          </label>
          <label className="suggestion-field">
            <span>Type</span>
            <select value={kind} onChange={(event) => setKind(event.target.value as SuggestionKind)}>
              {(Object.keys(KIND_LABEL) as SuggestionKind[]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
            </select>
          </label>
          {showDue ? (
            <label className="suggestion-field">
              <span>Due date</span>
              <input type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} />
            </label>
          ) : (
            <label className="suggestion-field">
              <span>Time</span>
              <input type="time" value={timeOfDay} onChange={(event) => setTimeOfDay(event.target.value)} />
            </label>
          )}
          <div className="suggestion-actions">
            <button type="submit" className="btn-primary" disabled={busy || !title.trim()}>Save &amp; add</button>
            <button type="button" className="btn-ghost" onClick={() => setEditing(false)} disabled={busy}>Cancel</button>
          </div>
        </form>
      )}

      {!editing && (
        <div className="suggestion-actions">
          <button type="button" className="btn-primary" onClick={() => void accept(false)} disabled={busy}>{KIND_ADD[current.kind]}</button>
          <button type="button" className="btn-secondary" onClick={() => setEditing(true)} disabled={busy}>Edit</button>
          <button type="button" className="btn-ghost" onClick={() => void snooze()} disabled={busy}>Not now</button>
        </div>
      )}
      <button type="button" className="suggestion-never" onClick={() => void dismiss(true)} disabled={busy}>Don&apos;t suggest this</button>
    </section>
  );
};

export default SuggestionPrompt;
