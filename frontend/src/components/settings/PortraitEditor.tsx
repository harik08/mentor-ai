import React, { useEffect, useState } from 'react';
import { API_BASE } from '../../config';
import { fetchJsonWithRetry, getErrorMessage } from '../../utils/apiClient';

type Notify = (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;

interface PortraitResponse {
  portrait: Record<string, string[]>;
  sections: Record<string, string>;
  updated_at: string | null;
}

const toText = (portrait: Record<string, string[]>) =>
  Object.fromEntries(Object.entries(portrait).map(([key, items]) => [key, items.join('\n')]));

/** What the mentor has learned about the owner; one line per item, fully editable. */
export const PortraitEditor: React.FC<{ onNotify?: Notify }> = ({ onNotify }) => {
  const [data, setData] = useState<PortraitResponse | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [learning, setLearning] = useState(false);

  const load = async () => {
    const result = await fetchJsonWithRetry<PortraitResponse>(`${API_BASE}/api/portrait`);
    setData(result);
    setDraft(toText(result.portrait));
    setLoadError('');
  };

  useEffect(() => {
    let ignore = false;
    fetchJsonWithRetry<PortraitResponse>(`${API_BASE}/api/portrait`)
      .then(result => {
        if (ignore) return;
        setData(result);
        setDraft(toText(result.portrait));
      })
      .catch(error => { if (!ignore) setLoadError(getErrorMessage(error, 'Please retry.')); });
    return () => { ignore = true; };
  }, []);

  const save = async () => {
    setSaving(true);
    try {
      const portrait = Object.fromEntries(Object.entries(draft).map(([key, text]) =>
        [key, text.split('\n').map(line => line.trim()).filter(Boolean)]));
      await fetchJsonWithRetry(`${API_BASE}/api/portrait`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ portrait }),
      });
      await load();
      onNotify?.({ title: 'Saved', desc: 'Mentor will use your edits from the next message.', type: 'success' });
    } catch (error) {
      onNotify?.({ title: 'Could not save', desc: getErrorMessage(error, 'Please retry.'), type: 'error' });
    } finally {
      setSaving(false);
    }
  };

  const learnNow = async () => {
    setLearning(true);
    try {
      const result = await fetchJsonWithRetry<{ updated: boolean }>(`${API_BASE}/api/portrait/learn`, { method: 'POST' });
      await load();
      onNotify?.({
        title: result.updated ? 'Updated' : 'Nothing new',
        desc: result.updated ? 'Learned from your recent conversations.' : 'There was nothing new to learn from yet.',
        type: 'info',
      });
    } catch (error) {
      onNotify?.({ title: 'Could not learn right now', desc: getErrorMessage(error, 'Please retry.'), type: 'error' });
    } finally {
      setLearning(false);
    }
  };

  if (loadError) return <p className="text-muted text-xs">Could not load what Mentor knows about you: {loadError}</p>;
  if (!data) return <p className="text-muted text-xs">Loading what Mentor knows about you…</p>;

  return (
    <div className="settings-memories-group">
      <h4 className="settings-subheading">What Mentor knows about you</h4>
      <p className="text-muted text-xs">
        Learned after every conversation and from your 👍/👎. Mentor reads this before every reply.
        Edit anything that is wrong, one item per line.
        {data.updated_at ? ` Last updated ${data.updated_at}.` : ' Nothing learned yet.'}
      </p>
      {Object.entries(data.sections).map(([key, label]) => (
        <label key={key} className="settings-field-block">
          <span className="settings-subheading">{label}</span>
          <textarea
            className="settings-textarea"
            rows={3}
            aria-label={label}
            value={draft[key] ?? ''}
            onChange={event => setDraft(current => ({ ...current, [key]: event.target.value }))}
          />
        </label>
      ))}
      <div className="settings-btn-row">
        <button className="btn-secondary btn--sm" onClick={learnNow} disabled={learning || saving}>
          {learning ? 'Learning…' : 'Learn from recent chats now'}
        </button>
        <button className="btn-primary btn--sm" onClick={save} disabled={saving || learning}>
          {saving ? 'Saving…' : 'Save changes'}
        </button>
      </div>
    </div>
  );
};
