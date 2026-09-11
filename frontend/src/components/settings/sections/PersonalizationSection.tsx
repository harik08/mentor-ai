import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE } from '../../../config';
import { Field } from '../../ui/Field';
import { MemoryList } from '../MemoryList';
import type { MemoryState } from '../../../types';

export interface PersonalizationSectionProps {
  userId: string;
  onOpenLifeAudit: () => void;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const PersonalizationSection: React.FC<PersonalizationSectionProps> = ({
  userId,
  onOpenLifeAudit,
  onNotify,
}) => {
  const [metaPrompt, setMetaPrompt] = useState('');
  const [savingMeta, setSavingMeta] = useState(false);
  const [memoryState, setMemoryState] = useState<MemoryState | null>(null);
  const [loadingMemories, setLoadingMemories] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);

  const fetchMemories = useCallback(async () => {
    setLoadingMemories(true);
    try {
      const memRes = await fetch(`${API_BASE}/api/memories?user_id=${userId}`);
      if (memRes.ok) {
        const data = await memRes.json();
        setMemoryState(data.memories || data);
        if (data.meta_prompt !== undefined) {
          setMetaPrompt(data.meta_prompt);
        }
      }
    } catch {
      // ignore
    } finally {
      setLoadingMemories(false);
    }
  }, [userId]);

  useEffect(() => {
    let ignore = false;
    const load = async () => {
      try {
        const memRes = await fetch(`${API_BASE}/api/memories?user_id=${userId}`);
        if (memRes.ok) {
          const data = await memRes.json();
          if (!ignore) {
            setMemoryState(data.memories || data);
            if (data.meta_prompt !== undefined) {
              setMetaPrompt(data.meta_prompt);
            }
          }
        }
      } catch {
        // ignore
      } finally {
        if (!ignore) {
          setLoadingMemories(false);
        }
      }
    };
    load();
    return () => {
      ignore = true;
    };
  }, [userId]);

  const handleSaveMeta = async () => {
    setSavingMeta(true);
    try {
      const res = await fetch(`${API_BASE}/api/profile/meta?user_id=${userId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ meta_prompt: metaPrompt }),
      });
      if (res.ok) {
        onNotify?.({ title: 'Saved', desc: 'Custom instructions updated.', type: 'success' });
      } else {
        throw new Error();
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to update custom instructions.', type: 'error' });
    } finally {
      setSavingMeta(false);
    }
  };

  const handleReRunAnalysis = async () => {
    setAnalyzing(true);
    try {
      const res = await fetch(`${API_BASE}/api/profile/cognitive/seed?user_id=${userId}`, { method: 'POST' });
      if (res.ok) {
        onNotify?.({ title: 'Analysis Complete', desc: 'AI profile updated from chat history.', type: 'success' });
        fetchMemories();
      } else {
        throw new Error();
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to complete focus audit analysis.', type: 'error' });
    } finally {
      setAnalyzing(false);
    }
  };

  const totalInteractions =
    (memoryState?.stable?.length || 0) +
    (memoryState?.dynamic?.length || 0) +
    (memoryState?.pattern?.length || 0);

  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Personalization & Memory</h3>
      <p className="settings-section-subtitle">What the mentor knows about you and how it speaks.</p>

      {/* Focus Profile Card */}
      <div className="settings-profile-card">
        <div className="profile-card-header">
          <div>
            <h4 className="profile-card-title">Personal Focus & Alignment</h4>
            <p className="profile-card-desc">
              Your mentor builds an ongoing understanding of your goals, commitments, and cognitive habits.
            </p>
          </div>
          <button className="btn-primary btn--sm" onClick={onOpenLifeAudit}>
            Launch Focus Wizard
          </button>
        </div>
        <div className="profile-card-footer">
          <span className="text-muted text-xs">
            Memories recorded: <strong>{totalInteractions}</strong>
          </span>
          <button
            className="btn-secondary btn--sm"
            onClick={handleReRunAnalysis}
            disabled={analyzing}
          >
            {analyzing ? 'Analyzing...' : 'Re-run Analysis'}
          </button>
        </div>
      </div>

      {/* Custom Instructions */}
      <Field
        label="Custom Instructions"
        description="Provide background context or tone preferences that Mentor AI should always remember."
        inline={false}
      >
        <textarea
          className="settings-textarea"
          rows={4}
          placeholder="e.g. Speak directly, prioritize actionable bullet points, keep answers concise..."
          value={metaPrompt}
          onChange={(e) => setMetaPrompt(e.target.value)}
        />
        <div className="settings-btn-row">
          <button
            className="btn-primary btn--sm"
            onClick={handleSaveMeta}
            disabled={savingMeta}
          >
            {savingMeta ? 'Saving...' : 'Save Instructions'}
          </button>
        </div>
      </Field>

      {/* Memories */}
      <div className="settings-memories-group">
        <h4 className="settings-subheading">Structured Long-term Memory</h4>

        {loadingMemories ? (
          <p className="text-muted text-xs">Loading memories...</p>
        ) : (
          <>
            <MemoryList
              title="Core Context & Stable Beliefs"
              category="stable"
              items={memoryState?.stable || []}
              userId={userId}
              onRefresh={fetchMemories}
              onNotify={onNotify}
            />

            <MemoryList
              title="Current Situation & Dynamic Goals"
              category="dynamic"
              items={memoryState?.dynamic || []}
              userId={userId}
              onRefresh={fetchMemories}
              onNotify={onNotify}
            />

            <MemoryList
              title="Communication & Tactical Rules"
              category="pattern"
              items={memoryState?.pattern || []}
              userId={userId}
              onRefresh={fetchMemories}
              onNotify={onNotify}
            />
          </>
        )}
      </div>
    </div>
  );
};
