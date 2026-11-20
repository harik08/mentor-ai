import { privateFetch } from '../utils/apiClient';
import React, { useState } from 'react';
import { API_BASE } from '../config';

export interface DailyCheckinCardProps {
  userId: string | number;
  checkinType: 'morning' | 'midday' | 'evening';
  onSubmitted?: () => void;
  onDismiss?: () => void;
}

export const DailyCheckinCard: React.FC<DailyCheckinCardProps> = ({
  userId,
  checkinType,
  onSubmitted,
  onDismiss,
}) => {
  const [score, setScore] = useState(8);
  const [win, setWin] = useState('');
  const [blocker, setBlocker] = useState('');
  const [tomorrowPriority, setTomorrowPriority] = useState('');
  const [energy, setEnergy] = useState(4);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  const titles = {
    morning: '🌅 Morning Kickoff & Energy Check',
    midday: '☀️ Midday Alignment & Momentum Check',
    evening: '🌙 Evening Close-out & Daily Rating',
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await privateFetch(`${API_BASE}/api/checkin/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: Number(userId),
          checkin_type: checkinType,
          day_score: score,
          primary_win: win,
          primary_blocker: blocker,
          tomorrow_top_priority: tomorrowPriority,
          energy_level: energy,
        }),
      });
      if (res.ok) {
        setSubmitted(true);
        onSubmitted?.();
      }
    } catch (err) {
      console.error('Failed to submit check-in:', err);
    } finally {
      setSubmitting(false);
    }
  };

  if (submitted) {
    return (
      <div className="daily-checkin-card is-complete">
        <span className="checkin-complete-icon">✨</span>
        <div>
          <h4>{checkinType.toUpperCase()} CHECK-IN RECORDED</h4>
          <p className="text-muted text-xs">Your mentor has logged today's accountability score ({score}/10).</p>
        </div>
      </div>
    );
  }

  return (
    <div className="daily-checkin-card" role="region" aria-label="Daily Check-in">
      <div className="checkin-card-header">
        <h4 className="checkin-card-title">{titles[checkinType]}</h4>
        {onDismiss && (
          <button className="checkin-dismiss-btn" onClick={onDismiss} aria-label="Dismiss check-in">
            ✕
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="checkin-form">
        <div className="checkin-field-row">
          <label htmlFor="checkin-score">
            Day Rating: <strong>{score} / 10</strong>
          </label>
          <input
            id="checkin-score"
            type="range"
            min={1}
            max={10}
            value={score}
            onChange={(e) => setScore(Number(e.target.value))}
            className="audit-slider"
          />
        </div>

        <div className="checkin-field-group">
          <label htmlFor="checkin-win">Primary Win or Progress Today</label>
          <input
            id="checkin-win"
            type="text"
            placeholder="What moved the needle forward?"
            value={win}
            onChange={(e) => setWin(e.target.value)}
            className="audit-input"
          />
        </div>

        <div className="checkin-field-group">
          <label htmlFor="checkin-blocker">Primary Bottleneck or Distraction (Optional)</label>
          <input
            id="checkin-blocker"
            type="text"
            placeholder="What drained your energy or focus?"
            value={blocker}
            onChange={(e) => setBlocker(e.target.value)}
            className="audit-input"
          />
        </div>

        {checkinType === 'evening' && (
          <div className="checkin-field-group">
            <label htmlFor="checkin-tomorrow">#1 Must-Do Priority for Tomorrow</label>
            <input
              id="checkin-tomorrow"
              type="text"
              placeholder="What will you conquer first thing tomorrow?"
              value={tomorrowPriority}
              onChange={(e) => setTomorrowPriority(e.target.value)}
              className="audit-input"
            />
          </div>
        )}

        <div className="checkin-card-footer">
          <div className="checkin-energy-selector">
            <label htmlFor="checkin-energy">Energy: </label>
            <select
              id="checkin-energy"
              value={energy}
              onChange={(e) => setEnergy(Number(e.target.value))}
              className="audit-input"
              style={{ width: 'auto', display: 'inline-block', padding: '4px 8px', fontSize: '0.8rem' }}
            >
              <option value={1}>1 - Exhausted</option>
              <option value={2}>2 - Low</option>
              <option value={3}>3 - Moderate</option>
              <option value={4}>4 - High</option>
              <option value={5}>5 - Peak</option>
            </select>
          </div>
          <button type="submit" className="btn-primary btn--sm" disabled={submitting}>
            {submitting ? 'Recording...' : 'Complete Check-in'}
          </button>
        </div>
      </form>
    </div>
  );
};
