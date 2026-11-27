import { privateFetch } from '../../../utils/apiClient';
import React, { useState, useEffect } from 'react';
import { API_BASE } from '../../../config';
import { SectionHeader, EmptyState } from '../SectionHeader';
import { SegmentedControl } from '../../ui/SegmentedControl';
import type { CognitiveProfileData, ReflectionData, GoalData } from '../../../types';

export interface InsightsSectionProps {
  userId: string;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const InsightsSection: React.FC<InsightsSectionProps> = ({
  userId,
  onNotify,
}) => {
  const [activeTab, setActiveTab] = useState<'today' | 'growth' | 'goals'>('today');
  const [profile, setProfile] = useState<CognitiveProfileData | null>(null);
  const [reflection, setReflection] = useState<ReflectionData | null>(null);
  const [goals, setGoals] = useState<GoalData[]>([]);
  const [loading, setLoading] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);

  // New goal input state
  const [newGoalTitle, setNewGoalTitle] = useState('');
  const [newGoalCategory, setNewGoalCategory] = useState<'career' | 'learning' | 'health' | 'personal'>('career');

  useEffect(() => {
    let isMounted = true;
    const run = async () => {
      setLoading(true);
      try {
        const [profileRes, reflectRes, goalsRes] = await Promise.all([
          privateFetch(`${API_BASE}/api/profile/cognitive?user_id=${userId}`),
          privateFetch(`${API_BASE}/api/profile/reflections?user_id=${userId}`),
          privateFetch(`${API_BASE}/api/goals?user_id=${userId}`),
        ]);
        if (isMounted) {
          if (profileRes.ok) setProfile(await profileRes.json());
          if (reflectRes.ok) {
            const reflectData = await reflectRes.json();
            setReflection(Array.isArray(reflectData) ? reflectData[0] || null : reflectData);
          }
          if (goalsRes.ok) setGoals(await goalsRes.json());
        }
      } catch {
        // ignore
      } finally {
        if (isMounted) setLoading(false);
      }
    };
    run();
    return () => {
      isMounted = false;
    };
  }, [userId, refreshTick]);

  const handleCreateGoal = async () => {
    if (!newGoalTitle.trim()) return;
    try {
      const res = await privateFetch(`${API_BASE}/api/goals`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: Number(userId),
          title: newGoalTitle.trim(),
          category: newGoalCategory,
          status: 'active',
          progress: 0,
        }),
      });
      if (res.ok) {
        setNewGoalTitle('');
        setRefreshTick((t) => t + 1);
        onNotify?.({ title: 'Goal Created', desc: 'Focus goal added to plan.', type: 'success' });
      } else {
        throw new Error();
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to create goal.', type: 'error' });
    }
  };

  const handleToggleGoal = async (id: number, currentStatus: GoalData['status']) => {
    const nextStatus = currentStatus === 'active' ? 'completed' : 'active';
    try {
      const res = await privateFetch(`${API_BASE}/api/goals/${id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus, ...(currentStatus === 'archived' ? {} : { progress: nextStatus === 'completed' ? 100 : 50 }) }),
      });
      if (res.ok) {
        setRefreshTick((t) => t + 1);
      }
    } catch {
      // ignore
    }
  };

  const handleDeleteGoal = async (id: number) => {
    try {
      const res = await privateFetch(`${API_BASE}/api/goals/${id}`, { method: 'DELETE' });
      if (res.ok) {
        setRefreshTick((t) => t + 1);
        onNotify?.({ title: 'Goal Removed', desc: 'Focus goal deleted.', type: 'info' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to delete goal.', type: 'error' });
    }
  };

  return (
    <div className="settings-section-pane">
      <SectionHeader title="Cognitive Mirror &amp; Growth" description="Compliance, streaks, and cognitive profile." />

      {/* Sub tabs */}
      <div className="settings-segmented-row">
        <SegmentedControl
          value={activeTab}
          onChange={(val) => setActiveTab(val as 'today' | 'growth' | 'goals')}
          options={[
            { value: 'today', label: 'Cognitive Mirror' },
            { value: 'growth', label: 'Growth Reflections' },
            { value: 'goals', label: 'Goals' },
          ]}
        />
      </div>

      {loading ? (
        <div className="insights-skeleton" role="status" aria-label="Loading insights">
          <span className="insights-skeleton-card" />
          <span className="insights-skeleton-card" />
          <span className="visually-hidden-text">Loading insights...</span>
        </div>
      ) : activeTab === 'today' ? (
        <div className="insights-tab-content">
          <div className="mirror-card">
            <h4 className="mirror-card-title">Mindset & Problem-Solving Orientation</h4>
            <p className="clarity-metric-desc">
              {profile?.mindset || 'AI is observing your chat style to evaluate motivators and focus barriers.'}
            </p>
          </div>

          {profile?.coaching_strategy && (
            <div className="mirror-card">
              <h4 className="mirror-card-title">AI Coaching Playbook</h4>
              <p className="text-xs text-secondary">{profile.coaching_strategy}</p>
            </div>
          )}

          {profile?.capabilities?.strengths && profile.capabilities.strengths.length > 0 && (
            <div className="mirror-card">
              <h4 className="mirror-card-title">Inferred Strengths</h4>
              <ul className="directives-list">
                {profile.capabilities.strengths.map((str, idx) => (
                  <li key={idx} className="directive-item">
                    <span className="directive-bullet" />
                    <span>{str}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      ) : activeTab === 'growth' ? (
        <div className="insights-tab-content">
          <div className="mirror-card">
            <h4 className="mirror-card-title">Recent Session Reflection</h4>
            <p className="reflection-text">
              {reflection?.key_insights || 'No reflection recorded yet. Engage in daily routines to build historical insights.'}
            </p>
          </div>

          {reflection?.mindset_analysis && (
            <div className="mirror-card">
              <h4 className="mirror-card-title">Mindset Analysis</h4>
              <p className="text-xs text-secondary">{reflection.mindset_analysis}</p>
            </div>
          )}
        </div>
      ) : (
        <div className="insights-tab-content">
          {/* Add Goal Bar */}
          <div className="goal-create-bar">
            <input
              type="text"
              className="settings-input"
              placeholder="Add a new goal..."
              value={newGoalTitle}
              onChange={(e) => setNewGoalTitle(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleCreateGoal()}
            />
            <select
              className="settings-select"
              value={newGoalCategory}
              onChange={(e) => setNewGoalCategory(e.target.value as 'career' | 'learning' | 'health' | 'personal')}
            >
              <option value="career">Career</option>
              <option value="learning">Learning</option>
              <option value="health">Health</option>
              <option value="personal">Personal</option>
            </select>
            <button className="btn-primary btn--sm" onClick={handleCreateGoal}>
              + Add Goal
            </button>
          </div>

          {/* Goals List */}
          <div className="goals-items-list">
            {goals.length === 0 ? (
              <EmptyState>No active goals yet. Add a focus goal above.</EmptyState>
            ) : (
              goals.map((goal) => (
                <div key={goal.id} className="goal-item-row">
                  {goal.status === 'archived' ? <button className="btn-secondary btn--sm" onClick={() => handleToggleGoal(goal.id, goal.status)}>Reactivate</button> : <input
                    type="checkbox"
                    className="goal-check"
                    checked={goal.status === 'completed'}
                    onChange={() => handleToggleGoal(goal.id, goal.status)}
                    aria-label={`Mark ${goal.title} as ${goal.status === 'completed' ? 'incomplete' : 'complete'}`}
                  />}
                  <div className="goal-item-info">
                    <span className={`goal-item-title ${goal.status === 'completed' ? 'is-done' : ''}`}>
                      {goal.title}
                    </span>
                    <span className="goal-item-tag"><span className="goal-tag-pill">{goal.category}</span><span className={`goal-tag-pill is-${goal.status}`}>{goal.status}</span></span>
                  </div>
                  <button
                    className="memory-action-icon-btn is-danger"
                    onClick={() => handleDeleteGoal(goal.id)}
                    title="Delete goal"
                    aria-label="Delete goal"
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <polyline points="3 6 5 6 21 6" />
                      <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                    </svg>
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
