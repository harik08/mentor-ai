import { privateFetch } from '../utils/apiClient';
import React, { useState, useEffect, useRef } from 'react';
import { AlertTriangle, Clock, Rocket, Sprout, Target, X, Zap } from './AreaIcons';
import { API_BASE } from '../config';

interface LifeAuditWizardProps {
  userId: number;
  onComplete: () => void;
  onClose?: () => void;
  isModal?: boolean;
}

export const LifeAuditWizard: React.FC<LifeAuditWizardProps> = ({ userId, onComplete, onClose, isModal = false }) => {
  const [step, setStep] = useState(1);
  const [bedtime, setBedtime] = useState('23:30');
  const [waketime, setWaketime] = useState('07:30');
  const [distractions, setDistractions] = useState<string[]>(['Social Media / Reels']);
  const [customDistraction, setCustomDistraction] = useState('');
  const [hoursLost, setHoursLost] = useState<number>(2.0);
  const [goal1, setGoal1] = useState('');
  const [goal2, setGoal2] = useState('');
  const [goal3, setGoal3] = useState('');
  const [frictionPattern, setFrictionPattern] = useState('Procrastination and late-night scrolling');
  const [coachingStyle, setCoachingStyle] = useState<'encouraging' | 'accountable'>('accountable');
  const [submitting, setSubmitting] = useState(false);
  const [loadingProfile, setLoadingProfile] = useState(true);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const containerRef = useRef<HTMLDivElement>(null);

  // Pre-load existing Focus Profile / Life Audit data if user is revisiting/editing
  useEffect(() => {
    let isMounted = true;
    const fetchExistingAudit = async () => {
      try {
        const res = await privateFetch(`${API_BASE}/api/audit/status?user_id=${userId}`);
        if (res.ok) {
          const data = await res.json();
          if (data.audit && isMounted) {
            const a = data.audit;
            if (a.sleep_bedtime) setBedtime(a.sleep_bedtime);
            if (a.sleep_waketime) setWaketime(a.sleep_waketime);
            if (Array.isArray(a.primary_distractions)) setDistractions(a.primary_distractions);
            if (typeof a.hours_lost_daily === 'number') setHoursLost(a.hours_lost_daily);
            if (Array.isArray(a.core_goals)) {
              if (a.core_goals[0]) setGoal1(a.core_goals[0]);
              if (a.core_goals[1]) setGoal2(a.core_goals[1]);
              if (a.core_goals[2]) setGoal3(a.core_goals[2]);
            }
            if (a.friction_pattern) setFrictionPattern(a.friction_pattern);
            if (typeof a.authority_accepted === 'boolean') {
              setCoachingStyle(a.authority_accepted ? 'accountable' : 'encouraging');
            }
          }
        }
      } catch (err) {
        console.error('Error preloading Focus Profile data:', err);
      } finally {
        if (isMounted) setLoadingProfile(false);
      }
    };
    fetchExistingAudit();
    return () => { isMounted = false; };
  }, [userId]);

  // Handle Escape key to close
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && onClose) {
        onClose();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const distractionOptions = [
    'Social Media / Reels',
    'Gaming / Esports',
    'YouTube / Streaming',
    'Late Night Phone Browsing',
    'Junk Food / Poor Nutrition',
    'Overthinking / Paralysis'
  ];

  const frictionOptions = [
    'Procrastination and late-night scrolling',
    'Starting strong then quitting after 3 days',
    'Feeling overwhelmed by large, complex tasks',
    'Lack of daily accountability and structure',
    'Low energy and inconsistent sleep schedule'
  ];

  const stepTabs = [
    { num: 1, label: 'Schedule', Icon: Clock },
    { num: 2, label: 'Distractions', Icon: Target },
    { num: 3, label: 'Goals', Icon: Rocket },
    { num: 4, label: 'Friction', Icon: Zap },
    { num: 5, label: 'Style', Icon: Sprout }
  ];

  const toggleDistraction = (item: string) => {
    if (distractions.includes(item)) {
      setDistractions(distractions.filter(d => d !== item));
    } else {
      setDistractions([...distractions, item]);
    }
  };

  const addCustomDistraction = () => {
    if (customDistraction.trim() && !distractions.includes(customDistraction.trim())) {
      setDistractions([...distractions, customDistraction.trim()]);
      setCustomDistraction('');
    }
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const core_goals = [goal1, goal2, goal3].filter(g => g.trim().length > 0);
      const payload = {
        user_id: userId,
        sleep_bedtime: bedtime,
        sleep_waketime: waketime,
        primary_distractions: distractions,
        hours_lost_daily: hoursLost,
        core_goals,
        friction_pattern: frictionPattern,
        authority_accepted: coachingStyle === 'accountable'
      };

      const res = await privateFetch(`${API_BASE}/api/audit/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (res.ok) {
        onComplete();
      } else {
        const errData = await res.json().catch(() => ({ detail: 'Failed to save focus profile' }));
        setSubmitError(errData.detail || 'Could not save profile. Please try again.');
      }
    } catch (err) {
      console.error('Error submitting Focus Profile:', err);
      setSubmitError('Network error connecting to backend. Please check your connection.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSkipStep = () => {
    if (step < 5) {
      setStep(step + 1);
    } else {
      handleSubmit();
    }
  };

  const handleBackStep = () => {
    if (step > 1) {
      setStep(step - 1);
    } else if (onClose) {
      onClose();
    }
  };

  return (
    <div className={`life-audit-overlay ${isModal ? 'is-modal' : ''}`} role="dialog" aria-modal="true" aria-label="Personalize Your AI Mentor">
      <div className="life-audit-container" ref={containerRef}>
        <div className="audit-wizard-header">
          <div className="audit-step-header-row">
            <div className="audit-step-indicator">
              STEP {step} OF 5
            </div>
            {onClose && (
              <button className="audit-close-btn" onClick={onClose} title="Close & skip setup" aria-label="Close setup">
                <X size={14} aria-hidden="true" />Close
              </button>
            )}
          </div>
          <h2 className="audit-wizard-title">PERSONALIZE YOUR AI MENTOR</h2>
          <p className="audit-wizard-subtitle">
            Customize your schedule, priorities, and coaching preferences. All fields are optional and can be updated anytime.
          </p>

          {/* Interactive Step Navigation Tabs */}
          <div className="audit-step-tabs" role="tablist" aria-label="Setup steps">
            {stepTabs.map((t) => (
              <button
                key={t.num}
                type="button"
                role="tab"
                id={`audit-tab-${t.num}`}
                aria-selected={step === t.num}
                aria-controls={`audit-step-pane-${t.num}`}
                className={`audit-tab-chip ${step === t.num ? 'active' : ''}`}
                onClick={() => setStep(t.num)}
                title={`Jump to ${t.label}`}
              >
                <t.Icon size={14} aria-hidden="true" />
                <span className="tab-label">{t.label}</span>
              </button>
            ))}
          </div>
        </div>

        <div
          className="audit-wizard-progress-bar"
          role="progressbar"
          aria-valuenow={step}
          aria-valuemin={1}
          aria-valuemax={5}
          aria-label="Setup progress"
        >
          <div className="audit-progress-fill" style={{ width: `${(step / 5) * 100}%` }} />
        </div>

        <div className="audit-wizard-body" id={`audit-step-pane-${step}`} role="tabpanel" aria-labelledby={`audit-tab-${step}`}>
          {submitError && (
            <div className="audit-error-banner" role="alert">
              <AlertTriangle size={16} aria-hidden="true" />{submitError}
            </div>
          )}

          {loadingProfile ? (
            <div className="audit-loading-pane" role="status">
              Loading profile data…
            </div>
          ) : (
            <>
              {/* STEP 1: Sleep & Energy Baseline */}
              {step === 1 && (
                <div className="audit-step-pane">
                  <h3>1. Daily Schedule & Sleep Rhythm</h3>
                  <p className="step-desc">Protecting your sleep and wake schedule builds consistent energy.</p>
                  
                  <div className="audit-time-row">
                    <div className="time-field">
                      <label htmlFor="audit-bedtime-input">Target Bedtime</label>
                      <input 
                        id="audit-bedtime-input"
                        type="time" 
                        value={bedtime} 
                        onChange={(e) => setBedtime(e.target.value)}
                        className="audit-input"
                      />
                    </div>
                    <div className="time-field">
                      <label htmlFor="audit-waketime-input">Target Wake Time</label>
                      <input 
                        id="audit-waketime-input"
                        type="time" 
                        value={waketime} 
                        onChange={(e) => setWaketime(e.target.value)}
                        className="audit-input"
                      />
                    </div>
                  </div>
                </div>
              )}

              {/* STEP 2: Time Sink / Distractions */}
              {step === 2 && (
                <div className="audit-step-pane">
                  <h3>2. Friction & Time Drains</h3>
                  <p className="step-desc">Select the primary distractions that steal your focus during the day:</p>

                  <div className="audit-options-grid">
                    {distractionOptions.map(opt => (
                      <button
                        type="button"
                        key={opt}
                        className={`audit-chip ${distractions.includes(opt) ? 'selected' : ''}`}
                        onClick={() => toggleDistraction(opt)}
                        aria-pressed={distractions.includes(opt)}
                      >
                        {opt}
                      </button>
                    ))}
                  </div>

                  <div className="custom-input-group">
                    <input
                      type="text"
                      placeholder="Add custom distraction..."
                      value={customDistraction}
                      onChange={(e) => setCustomDistraction(e.target.value)}
                      onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addCustomDistraction(); } }}
                      className="audit-input"
                      aria-label="Add custom distraction"
                    />
                    <button type="button" onClick={addCustomDistraction} className="audit-add-btn">Add</button>
                  </div>

                  <div className="hours-lost-slider">
                    <label htmlFor="audit-hours-lost">
                      Estimated hours lost to friction daily: <strong>{hoursLost}h</strong>
                    </label>
                    <input
                      id="audit-hours-lost"
                      type="range"
                      min="0.5"
                      max="8"
                      step="0.5"
                      value={hoursLost}
                      onChange={(e) => setHoursLost(parseFloat(e.target.value))}
                      className="audit-slider"
                    />
                  </div>
                </div>
              )}

              {/* STEP 3: Core 3 Goals */}
              {step === 3 && (
                <div className="audit-step-pane">
                  <h3>3. Top 3 Priority Goals</h3>
                  <p className="step-desc">What 3 major outcomes are you striving towards over the next 90 days?</p>

                  <div className="goals-inputs">
                    <div className="goal-input-field">
                      <label htmlFor="audit-goal-1">Priority 1</label>
                      <input
                        id="audit-goal-1"
                        type="text"
                        placeholder="e.g. Complete React Frontend Migration"
                        value={goal1}
                        onChange={(e) => setGoal1(e.target.value)}
                        className="audit-input"
                      />
                    </div>
                    <div className="goal-input-field">
                      <label htmlFor="audit-goal-2">Priority 2</label>
                      <input
                        id="audit-goal-2"
                        type="text"
                        placeholder="e.g. Exercise 4x weekly & sleep 8h"
                        value={goal2}
                        onChange={(e) => setGoal2(e.target.value)}
                        className="audit-input"
                      />
                    </div>
                    <div className="goal-input-field">
                      <label htmlFor="audit-goal-3">Priority 3</label>
                      <input
                        id="audit-goal-3"
                        type="text"
                        placeholder="e.g. Read 2 books per month"
                        value={goal3}
                        onChange={(e) => setGoal3(e.target.value)}
                        className="audit-input"
                      />
                    </div>
                  </div>
                </div>
              )}

              {/* STEP 4: Behavioral Friction Pattern */}
              {step === 4 && (
                <div className="audit-step-pane">
                  <h3>4. Main Behavioral Bottleneck</h3>
                  <p className="step-desc">Identify the recurring friction pattern that most often derails your progress:</p>

                  <div className="friction-options-list" role="radiogroup" aria-label="Behavioral friction patterns">
                    {frictionOptions.map(opt => {
                      const isSelected = frictionPattern === opt;
                      return (
                        <div
                          key={opt}
                          role="radio"
                          tabIndex={0}
                          aria-checked={isSelected}
                          className={`friction-option-item ${isSelected ? 'selected' : ''}`}
                          onClick={() => setFrictionPattern(opt)}
                          onKeyDown={(e) => {
                            if (e.key === ' ' || e.key === 'Enter') {
                              e.preventDefault();
                              setFrictionPattern(opt);
                            }
                          }}
                        >
                          <span className="friction-radio-dot" />
                          <span>{opt}</span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* STEP 5: Coaching Style Selection */}
              {step === 5 && (
                <div className="audit-step-pane">
                  <h3>5. Coaching Style Preference</h3>
                  <p className="step-desc">How would you like your AI Mentor to communicate and guide you?</p>

                  <div className="coaching-style-selector" role="radiogroup" aria-label="Coaching style preferences">
                    <div 
                      role="radio"
                      tabIndex={0}
                      aria-checked={coachingStyle === 'encouraging'}
                      className={`coaching-style-card ${coachingStyle === 'encouraging' ? 'selected' : ''}`}
                      onClick={() => setCoachingStyle('encouraging')}
                      onKeyDown={(e) => {
                        if (e.key === ' ' || e.key === 'Enter') {
                          e.preventDefault();
                          setCoachingStyle('encouraging');
                        }
                      }}
                    >
                      <div className="coaching-style-title">
                        🌱 Supportive & Encouraging
                      </div>
                      <p className="coaching-style-desc">
                        Gentle prompts, reflective questioning, positive reinforcement, and stress-free pacing.
                      </p>
                    </div>

                    <div 
                      role="radio"
                      tabIndex={0}
                      aria-checked={coachingStyle === 'accountable'}
                      className={`coaching-style-card ${coachingStyle === 'accountable' ? 'selected' : ''}`}
                      onClick={() => setCoachingStyle('accountable')}
                      onKeyDown={(e) => {
                        if (e.key === ' ' || e.key === 'Enter') {
                          e.preventDefault();
                          setCoachingStyle('accountable');
                        }
                      }}
                    >
                      <div className="coaching-style-title">
                        ⚡ Direct & High-Accountability
                      </div>
                      <p className="coaching-style-desc">
                        Clear action items, direct feedback, daily goal tracking, and high standards.
                      </p>
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div className="audit-wizard-footer">
          <div className="audit-footer-left">
            <button
              type="button"
              className="audit-nav-btn prev"
              onClick={handleBackStep}
              disabled={submitting}
            >
              {step === 1 ? 'Back' : 'Previous'}
            </button>
          </div>

          <div className="audit-footer-right">
            <button
              type="button"
              className="audit-nav-btn skip"
              onClick={handleSkipStep}
              disabled={submitting}
            >
              Skip {step === 5 ? ' & Save' : ''}
            </button>

            {step < 5 ? (
              <button
                type="button"
                className="audit-nav-btn next"
                onClick={() => setStep(step + 1)}
                disabled={submitting}
              >
                Continue
              </button>
            ) : (
              <button
                type="button"
                className="audit-nav-btn submit"
                onClick={handleSubmit}
                disabled={submitting}
              >
                {submitting ? 'Saving Profile...' : 'Save Profile'}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
