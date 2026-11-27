import React, { useCallback, useEffect, useState } from 'react';
import { GameBar } from './GameBar';
import { CheckIcon, DiamondIcon, PauseIcon, PlayIcon, SwordIcon } from './GameIcons';
import { getErrorMessage } from '../../utils/apiClient';
import {
  GOALS_CHANGED_EVENT, acceptSuggestion, createGoal, deleteGoal, dismissSuggestion, getGoals, getSuggestions,
  notifyGoalsChanged, updateGoal, type GoalPatch,
} from '../../utils/suggestionsApi';
import { KIND_ADD, KIND_ADDED, KIND_KICKER } from '../suggestions/SuggestionPrompt';
import type { Goal, GoalStatus, Suggestion } from '../../types';

type Notify = (text: string, kind?: 'error' | 'success' | 'info') => void;
type ConfirmAction = 'complete' | 'abandon' | 'delete';

const CONFIRM_COPY: Record<ConfirmAction, { ask: string; yes: string }> = {
  complete: { ask: 'Mark this goal as completed?', yes: 'Yes, complete it' },
  abandon: { ask: 'Abandon this goal? Its habits stop, and you can restore it later.', yes: 'Yes, abandon it' },
  delete: { ask: 'Delete this goal for good? Its habits are kept.', yes: 'Yes, delete it' },
};

const GROUPS: { status: GoalStatus; title: string }[] = [
  { status: 'active', title: 'Active' },
  { status: 'paused', title: 'Paused' },
  { status: 'completed', title: 'Completed' },
  { status: 'archived', title: 'Abandoned' },
];

const habitCount = (goal: Goal) => (goal.habits ?? []).length;

interface Props { version: string; onNotify?: Notify }

export const GoalsTab: React.FC<Props> = ({ version, onNotify }) => {
  const [goals, setGoals] = useState<Goal[] | null>(null);
  const [proposals, setProposals] = useState<Suggestion[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newDue, setNewDue] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editFields, setEditFields] = useState({ title: '', why: '', due_date: '', category: '' });
  const [confirming, setConfirming] = useState<{ id: number; action: ConfirmAction } | null>(null);
  const [showAbandoned, setShowAbandoned] = useState(false);

  const load = useCallback(async () => {
    try {
      const [list, pending] = await Promise.all([
        getGoals(),
        getSuggestions('pending').catch(() => [] as Suggestion[]),
      ]);
      setGoals(list);
      setProposals(pending);
      setError('');
    } catch (failure) {
      setError(getErrorMessage(failure, 'Could not load goals.'));
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load, version]);

  useEffect(() => {
    const reload = () => { void load(); };
    window.addEventListener(GOALS_CHANGED_EVENT, reload);
    return () => window.removeEventListener(GOALS_CHANGED_EVENT, reload);
  }, [load]);

  const act = async (work: () => Promise<void>, failure: string) => {
    if (busy) return;
    setBusy(true);
    try {
      await work();
    } catch (error_) {
      onNotify?.(getErrorMessage(error_, failure), 'error');
    } finally {
      setBusy(false);
    }
  };

  const patch = (goal: Goal, body: GoalPatch, done: string) => act(async () => {
    await updateGoal(goal.id, body);
    setConfirming(null);
    setEditingId(null);
    onNotify?.(done, 'success');
    notifyGoalsChanged();
  }, 'Could not update that goal.');

  const remove = (goal: Goal) => act(async () => {
    await deleteGoal(goal.id);
    setConfirming(null);
    onNotify?.(`Goal deleted: ${goal.title}`, 'success');
    notifyGoalsChanged();
  }, 'Could not delete that goal.');

  const submitNew = () => act(async () => {
    const title = newTitle.trim();
    if (!title) return;
    await createGoal({ title, due_date: newDue });
    setNewTitle('');
    setNewDue('');
    setAdding(false);
    onNotify?.(`Goal added: ${title}`, 'success');
    notifyGoalsChanged();
  }, 'Could not add that goal.');

  const acceptProposal = (item: Suggestion) => act(async () => {
    await acceptSuggestion(item.id, {});
    setProposals((list) => list.filter((entry) => entry.id !== item.id));
    onNotify?.(`${KIND_ADDED[item.kind]}: ${item.title}`, 'success');
    notifyGoalsChanged();
  }, 'Could not add that.');

  const dismissProposal = (item: Suggestion) => act(async () => {
    await dismissSuggestion(item.id, false);
    setProposals((list) => list.filter((entry) => entry.id !== item.id));
  }, 'Could not dismiss that.');

  const startEdit = (goal: Goal) => {
    setConfirming(null);
    setEditingId(goal.id);
    setEditFields({ title: goal.title, why: goal.why ?? '', due_date: goal.due_date ?? '', category: goal.category ?? '' });
  };

  if (error && !goals) return <p className="game-empty" role="alert">{error}</p>;
  if (!goals) return <p className="game-empty">Loading goals…</p>;

  const renderGoal = (goal: Goal) => {
    const paused = goal.status === 'paused';
    const editing = editingId === goal.id;
    const pending = confirming?.id === goal.id ? confirming.action : null;
    const habits = habitCount(goal);
    const progress = Math.max(0, Math.min(100, Math.round(goal.progress || 0)));
    return (
      <li key={goal.id} className={`game-card game-goal is-${goal.status}`} aria-label={`Goal: ${goal.title}`}>
        <div className="game-card-main">
          <span className="game-boss-head">
            <span className="game-row-title">{goal.title}</span>
            {goal.source === 'mentor' && <span className="game-tag game-tag--mentor">Mentor</span>}
          </span>
          {goal.why ? <span className="game-row-sub">{goal.why}</span> : null}
          {paused && <span className="game-row-sub game-goal-paused">Paused — habits are on hold</span>}
          <span className="game-meta">
            <span className="game-num">{progress}%</span>
            {goal.due_date ? <span className="game-row-sub">due {goal.due_date}</span> : null}
            {goal.category ? <span className="game-row-sub">{goal.category}</span> : null}
            {habits > 0 ? <span className="game-row-sub">{habits} {habits === 1 ? 'habit' : 'habits'}</span> : null}
          </span>
          {goal.status === 'active' || paused ? <GameBar kind="xp" slim value={progress} max={100} label={`${goal.title} progress`} /> : null}

          {editing && (
            <form
              className="game-form game-goal-form"
              aria-label={`Edit goal ${goal.title}`}
              onSubmit={(event) => {
                event.preventDefault();
                if (!editFields.title.trim()) return;
                void patch(goal, { ...editFields, title: editFields.title.trim() }, 'Goal updated');
              }}
            >
              <label className="game-label" htmlFor={`goal-title-${goal.id}`}>Title</label>
              <input id={`goal-title-${goal.id}`} className="game-input" value={editFields.title} maxLength={200} onChange={(event) => setEditFields((f) => ({ ...f, title: event.target.value }))} />
              <label className="game-label" htmlFor={`goal-why-${goal.id}`}>Why it matters</label>
              <textarea id={`goal-why-${goal.id}`} className="game-textarea" rows={2} value={editFields.why} maxLength={500} onChange={(event) => setEditFields((f) => ({ ...f, why: event.target.value }))} />
              <label className="game-label" htmlFor={`goal-due-${goal.id}`}>Due date</label>
              <input id={`goal-due-${goal.id}`} className="game-input" type="date" value={editFields.due_date} onChange={(event) => setEditFields((f) => ({ ...f, due_date: event.target.value }))} />
              <label className="game-label" htmlFor={`goal-cat-${goal.id}`}>Category</label>
              <input id={`goal-cat-${goal.id}`} className="game-input" value={editFields.category} maxLength={60} onChange={(event) => setEditFields((f) => ({ ...f, category: event.target.value }))} />
              <div className="game-form-actions">
                <button type="submit" className="game-btn" disabled={busy || !editFields.title.trim()}>Save</button>
                <button type="button" className="game-btn game-btn--ghost" onClick={() => setEditingId(null)}>Cancel</button>
              </div>
            </form>
          )}

          {pending && (
            <div className="game-goal-confirm" role="group" aria-label={`Confirm ${pending} for ${goal.title}`}>
              <span>{CONFIRM_COPY[pending].ask}</span>
              <div className="game-form-actions">
                <button
                  type="button"
                  className={`game-btn ${pending === 'complete' ? '' : 'game-btn--danger'}`}
                  disabled={busy}
                  onClick={() => {
                    if (pending === 'complete') void patch(goal, { status: 'completed', progress: 100 }, `Goal completed: ${goal.title}`);
                    else if (pending === 'abandon') void patch(goal, { status: 'archived' }, `Goal abandoned: ${goal.title}`);
                    else void remove(goal);
                  }}
                >
                  {CONFIRM_COPY[pending].yes}
                </button>
                <button type="button" className="game-btn game-btn--ghost" onClick={() => setConfirming(null)}>Keep it</button>
              </div>
            </div>
          )}

          {!editing && !pending && (
            <div className="game-goal-actions">
              {goal.status === 'active' && (
                <button type="button" className="game-btn game-btn--ghost game-btn--small" disabled={busy} onClick={() => void patch(goal, { status: 'paused' }, `Goal paused: ${goal.title}`)} aria-label={`Pause ${goal.title}`}>
                  <PauseIcon size={13} />Pause
                </button>
              )}
              {paused && (
                <button type="button" className="game-btn game-btn--small" disabled={busy} onClick={() => void patch(goal, { status: 'active' }, `Goal resumed: ${goal.title}`)} aria-label={`Resume ${goal.title}`}>
                  <PlayIcon size={13} />Resume
                </button>
              )}
              {(goal.status === 'completed' || goal.status === 'archived') && (
                <button type="button" className="game-btn game-btn--ghost game-btn--small" disabled={busy} onClick={() => void patch(goal, { status: 'active' }, `Goal restored: ${goal.title}`)} aria-label={`Restore ${goal.title}`}>
                  <PlayIcon size={13} />{goal.status === 'completed' ? 'Reopen' : 'Restore'}
                </button>
              )}
              <button type="button" className="game-btn game-btn--ghost game-btn--small" disabled={busy} onClick={() => startEdit(goal)} aria-label={`Edit ${goal.title}`}>Edit</button>
              {(goal.status === 'active' || paused) && (
                <button type="button" className="game-btn game-btn--ghost game-btn--small" disabled={busy} onClick={() => setConfirming({ id: goal.id, action: 'complete' })} aria-label={`Complete ${goal.title}`}>
                  <CheckIcon size={13} />Complete
                </button>
              )}
              {(goal.status === 'active' || paused) && (
                <button type="button" className="game-btn game-btn--ghost game-btn--small" disabled={busy} onClick={() => setConfirming({ id: goal.id, action: 'abandon' })} aria-label={`Abandon ${goal.title}`}>Abandon</button>
              )}
              {(goal.status === 'completed' || goal.status === 'archived') && (
                <button type="button" className="game-btn game-btn--danger game-btn--small" disabled={busy} onClick={() => setConfirming({ id: goal.id, action: 'delete' })} aria-label={`Delete ${goal.title}`}>Delete</button>
              )}
            </div>
          )}
        </div>
      </li>
    );
  };

  return (
    <div className="game-pane">
      {proposals.length > 0 && (
        <section className="game-panel" aria-label="Mentor's proposals">
          <div className="game-section-head">
            <h3 className="game-section-title"><DiamondIcon size={14} />Mentor&apos;s proposals</h3>
            <span className="game-section-counter">{proposals.length} waiting</span>
          </div>
          <ul className="game-list">
            {proposals.map((item) => (
              <li key={item.id} className="game-card game-goal">
                <div className="game-card-main">
                  <span className="game-row-sub">{KIND_KICKER[item.kind]}</span>
                  <span className="game-row-title">{item.title}</span>
                  {item.why ? <span className="game-row-sub">{item.why}</span> : null}
                  {item.goal_title ? <span className="game-row-sub">for: {item.goal_title}</span> : null}
                  <div className="game-goal-actions">
                    <button type="button" className="game-btn game-btn--small" disabled={busy} onClick={() => void acceptProposal(item)} aria-label={`${KIND_ADD[item.kind]}: ${item.title}`}>{KIND_ADD[item.kind]}</button>
                    <button type="button" className="game-btn game-btn--ghost game-btn--small" disabled={busy} onClick={() => void dismissProposal(item)} aria-label={`Dismiss proposal ${item.title}`}>Dismiss</button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="game-panel" aria-label="Add a goal">
        {adding ? (
          <form className="game-form" aria-label="Add a goal" onSubmit={(event) => { event.preventDefault(); void submitNew(); }}>
            <label className="game-label" htmlFor="game-new-goal-title">Goal</label>
            <input id="game-new-goal-title" className="game-input" value={newTitle} maxLength={200} autoFocus onChange={(event) => setNewTitle(event.target.value)} />
            <label className="game-label" htmlFor="game-new-goal-due">Due date (optional)</label>
            <input id="game-new-goal-due" className="game-input" type="date" value={newDue} onChange={(event) => setNewDue(event.target.value)} />
            <div className="game-form-actions">
              <button type="submit" className="game-btn" disabled={busy || !newTitle.trim()}>Add goal</button>
              <button type="button" className="game-btn game-btn--ghost" onClick={() => setAdding(false)}>Cancel</button>
            </div>
          </form>
        ) : (
          <button type="button" className="game-btn game-btn--wide game-btn--ghost" onClick={() => setAdding(true)}>
            <SwordIcon size={14} />Add goal
          </button>
        )}
      </section>

      {GROUPS.map(({ status, title }) => {
        const list = goals.filter((goal) => goal.status === status);
        if (status === 'archived') {
          if (list.length === 0) return null;
          return (
            <section key={status} className="game-panel" aria-label={title}>
              <button type="button" className="game-goal-toggle" aria-expanded={showAbandoned} onClick={() => setShowAbandoned((open) => !open)}>
                <span className="game-section-title">{title}</span>
                <span className="game-section-counter">{list.length} {showAbandoned ? '· hide' : '· show'}</span>
              </button>
              {showAbandoned && <ul className="game-list">{list.map(renderGoal)}</ul>}
            </section>
          );
        }
        if (list.length === 0 && status !== 'active') return null;
        return (
          <section key={status} className="game-panel" aria-label={title}>
            <div className="game-section-head">
              <h3 className="game-section-title">{title}</h3>
              {list.length > 0 && <span className="game-section-counter">{list.length}</span>}
            </div>
            {list.length === 0 ? (
              <p className="game-empty"><SwordIcon size={20} />No active goals yet. Add one, or talk to your mentor about what you want.</p>
            ) : (
              <ul className="game-list">{list.map(renderGoal)}</ul>
            )}
          </section>
        );
      })}
    </div>
  );
};

export default GoalsTab;
