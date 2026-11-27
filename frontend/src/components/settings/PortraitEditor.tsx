import React, { useEffect, useState } from 'react';
import { API_BASE } from '../../config';
import { fetchJsonWithRetry, getErrorMessage } from '../../utils/apiClient';
import { formatDisplayDate } from './formatDisplayDate';

type Notify = (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;

interface PortraitResponse {
  portrait: Record<string, string[]>;
  sections: Record<string, string>;
  updated_at: string | null;
}

/** The learner writes about "them"; the owner reads about "you". */
const TITLES: Record<string, string> = {
  who_you_are: 'Who you are', values: 'What matters to you', likes: 'What you like', dislikes: 'What you dislike',
  how_you_talk: 'How you talk', how_to_talk_to_you: 'How to talk to you', who_you_want_to_become: 'Who you want to become',
  growth_edges: 'Strengths and patterns', whats_going_on: 'What is going on now', important_people: 'Important people',
  what_works: 'What works with you', what_doesnt_work: 'What does not work',
};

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

  if (loadError) return <p className="settings-loading is-error">Could not load what Mentor knows about you: {loadError}</p>;
  if (!data) return <p className="settings-loading"><span className="settings-spinner" aria-hidden="true" />Loading what Mentor knows about you…</p>;

  return (
    <div className="portrait-editor">
      <h4 className="settings-subheading">What Mentor knows about you</h4>
      <p className="settings-field-desc">
        Learned from your conversations and 👍/👎. Open a section to correct it, one item per line.
        {data.updated_at ? ` Updated ${formatDisplayDate(data.updated_at)}.` : ' Nothing learned yet.'}
      </p>
      {Object.entries(data.sections).map(([key, label]) => {
        const hint = label.split(': ')[1];
        const title = TITLES[key] ?? label.split(': ')[0];
        const count = (draft[key] ?? '').split('\n').filter(line => line.trim()).length;
        return (
          <details key={key} className="settings-fold">
            <summary>
              <span>{title}</span>
              <span className={`settings-fold-count${count ? ' has-items' : ''}`}>{count}</span>
            </summary>
            <div className="settings-fold-body">
              {hint && <span className="settings-field-desc">{hint}</span>}
              <textarea
                className="settings-textarea"
                rows={6}
                aria-label={label}
                value={draft[key] ?? ''}
                onChange={event => setDraft(current => ({ ...current, [key]: event.target.value }))}
              />
            </div>
          </details>
        );
      })}
      <div className="portrait-save">
        <button className="btn-primary btn--sm" onClick={save} disabled={saving || learning}>
          {saving ? 'Saving…' : 'Save changes'}
        </button>
        <button className="btn-secondary btn--sm" onClick={learnNow} disabled={learning || saving}>
          {learning ? 'Learning…' : 'Learn now'}
        </button>
      </div>
    </div>
  );
};
