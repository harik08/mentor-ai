import { useEffect, useState } from 'react';
import { API_BASE } from '../config';
import { fetchJsonWithRetry, getErrorMessage } from '../utils/apiClient';
import { Modal } from './ui/Modal';

interface Goal { id: number; title: string; progress: number }
interface Review { needs_review: boolean; goals: Goal[]; version: string }

export function GoalReview() {
  const [review, setReview] = useState<Review | null>(null);
  const [selected, setSelected] = useState<number[]>([]);
  const [suggestions, setSuggestions] = useState<{ id: number; reason: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const close = () => { if (!busy) setReview(null); };
  useEffect(() => {
    let active = true;
    fetchJsonWithRetry<Review>(`${API_BASE}/api/goal-review`).then(data => {
      if (active && data.needs_review) { setReview(data); setSelected(data.goals.map(goal => goal.id)); }
    }).catch(() => undefined);
    return () => { active = false; };
  }, []);
  return <Modal isOpen={!!review} onClose={close} title="Choose what matters now" size="lg">
    <p className="goal-review-intro">You have {review?.goals.length} active goals. Start with a few that matter most now. Nothing changes until you confirm.</p>
    <button className="btn-secondary goal-review-ask" disabled={busy} onClick={async () => {
      setBusy(true); setError('');
      try {
        const result = await fetchJsonWithRetry<{ suggestions: { id: number; reason: string }[]; source: string; message?: string }>(`${API_BASE}/api/goal-review/suggestions`, { method: 'POST' }, { retries: 0 });
        setSuggestions(result.suggestions);
        if (result.source !== 'mentor') setError(result.message || 'Mentor suggestions are unavailable. Choose the goals you want.');
      } catch (failure) { setError(getErrorMessage(failure, 'Could not get suggestions.')); }
      finally { setBusy(false); }
    }}>Ask mentor for suggestions</button>
    {suggestions.length > 0 && <div className="goal-review-suggestions"><p className="goal-review-suggestions-title">Mentor suggestions — decide what fits your life now.</p>{suggestions.map(item => <p key={item.id}><strong>{review?.goals.find(goal => goal.id === item.id)?.title}</strong>: {item.reason}</p>)}<button className="btn-secondary" disabled={busy} onClick={() => setSelected(suggestions.map(item => item.id))}>Select suggested goals</button></div>}
    <label className="goal-review-label" htmlFor="goal-review-search">Find a goal</label><input id="goal-review-search" className="settings-input goal-review-search" placeholder="Type to filter…" value={search} onChange={event => setSearch(event.target.value)} />
    <div className="goal-review-toolbar"><span className="goal-review-count">{selected.length} selected</span><span className="goal-review-toolbar-actions"><button className="goal-review-link" disabled={busy} onClick={() => setSelected(review?.goals.map(goal => goal.id) || [])}>Select all</button><button className="goal-review-link" disabled={busy} onClick={() => setSelected([])}>Clear selection</button></span></div>
    <div className="goal-review-list">{review?.goals.filter(goal => goal.title.toLowerCase().includes(search.toLowerCase())).map(goal => <label key={goal.id} className={`goal-review-item ${selected.includes(goal.id) ? 'is-selected' : ''}`}><input type="checkbox" disabled={busy} checked={selected.includes(goal.id)} onChange={event => setSelected(old => event.target.checked ? [...old, goal.id] : old.filter(id => id !== goal.id))} /><span>{goal.title}</span></label>)}</div>
    {error && <p role="alert" className="goal-review-error">{error}</p>}
    <p className="goal-review-note">Confirming keeps selected goals active and archives the others. Archived goals remain in Insights and can be reactivated.</p>
    <div className="goal-review-footer"><button className="btn-primary" disabled={busy} onClick={async () => {
      if (!review) return;
      setBusy(true); setError('');
      try { await fetchJsonWithRetry(`${API_BASE}/api/goal-review/confirm`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ selected_ids: selected, version: review.version }) }, { retries: 0 }); setReview(null); }
      catch (failure) { setError(getErrorMessage(failure, 'Could not save this review.')); }
      finally { setBusy(false); }
    }}>{busy ? 'Working…' : 'Confirm selection'}</button><button className="btn-secondary" disabled={busy} onClick={close}>Keep everything for now</button></div>
  </Modal>;
}
