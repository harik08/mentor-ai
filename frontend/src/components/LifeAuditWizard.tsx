import React, { useState, useEffect } from 'react';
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

  // Pre-load existing Focus Profile / Life Audit data if user is revisiting/editing
  useEffect(() => {
    let isMounted = true;
    const fetchExistingAudit = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/audit/status?user_id=${userId}`);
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
    { num: 1, label: 'Schedule', icon: '⏰' },
    { num: 2, label: 'Distractions', icon: '🎯' },
    { num: 3, label: 'Goals', icon: '🚀' },
    { num: 4, label: 'Friction', icon: '⚡' },
    { num: 5, label: 'Style', icon: '🌱' }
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

      const res = await fetch(`${API_BASE}/api/audit/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (res.ok) {
        onComplete();
      }
    } catch (err) {
      console.error('Error submitting Focus Profile:', err);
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
    <div className={`life-audit-overlay ${isModal ? 'is-modal' : ''}`}>
      <div className="life-audit-container">
        <div className="audit-wizard-header">
          <div className="audit-step-header-row">
            <div className="audit-step-indicator">
              STEP {step} OF 5
            </div>
            {onClose && (
              <button className="audit-close-btn" onClick={onClose} title="Close & skip setup">
                ✕ Close
              </button>
            )}
          </div>
          <h2 className="audit-wizard-title">PERSONALIZE YOUR AI MENTOR</h2>
          <p className="audit-wizard-subtitle">
            Customize your schedule, priorities, and coaching preferences. All fields are optional and can be updated anytime.
          </p>

          {/* Interactive Step Navigation Tabs */}
          <div className="audit-step-tabs">
            {stepTabs.map((t) => (
              <button
                key={t.num}
                type="button"
                className={`audit-tab-chip ${step === t.num ? 'active' : ''}`}
                onClick={() => setStep(t.num)}
                title={`Jump to ${t.label}`}
              >
                <span>{t.icon}</span>
                <span className="tab-label">{t.label}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="audit-wizard-progress-bar">
          <div className="audit-progress-fill" style={{ width: `${(step / 5) * 100}%` }} />
        </div>

        <div className="audit-wizard-body">
          {loadingProfile ? (
            <div className="audit-loading-pane" style={{ padding: '40px', textAlign: 'center', color: 'rgba(255,255,255,0.6)' }}>
              Loading profile data...
            </div>
          ) : (
            <>
              {/* STEP 1: Sleep & Energy Baseline */}
              {step === 1 && (
                <div className="audit-step-pane">
                  <h3>1. Daily Schedule & Sleep Rhythm</h3>
                  <p className="step-desc">Protecting your sleep and wake schedule builds consistent energy.</p>
                  
                  <div className="audit-form-group">
                    <label>Typical Bedtime (Optional)</label>
                    <input 
                      type="time" 
                      value={bedtime} 
                      onChange={(e) => setBedtime(e.target.value)} 
                      className="audit-input"
                    />
                  </div>

                  <div className="audit-form-group">
                    <label>Typical Wake Time (Optional)</label>
                    <input 
                      type="time" 
                      value={waketime} 
                      onChange={(e) => setWaketime(e.target.value)} 
                      className="audit-input"
                    />
                  </div>
                </div>
              )}

              {/* STEP 2: Time Wasters & Distractions */}
              {step === 2 && (
                <div className="audit-step-pane">
                  <h3>2. Focus Barriers & Distractions</h3>
                  <p className="step-desc">Select elements that tend to pull your attention away during the day.</p>
                  
                  <div className="audit-options-grid">
                    {distractionOptions.map((opt) => (
                      <button
                        key={opt}
                        type="button"
                        className={`audit-chip ${distractions.includes(opt) ? 'selected' : ''}`}
                        onClick={() => toggleDistraction(opt)}
                      >
                        {opt}
                      </button>
                    ))}
                  </div>

                  <div className="audit-form-group custom-input-group">
                    <input
                      type="text"
                      placeholder="Add custom distraction..."
                      value={customDistraction}
                      onChange={(e) => setCustomDistraction(e.target.value)}
                      className="audit-input"
                    />
                    <button type="button" onClick={addCustomDistraction} className="audit-add-btn">
                      Add
                    </button>
                  </div>

                  <div className="audit-form-group">
                    <label>Estimated Hours Lost Daily: {hoursLost} hrs</label>
                    <input
                      type="range"
                      min="0.5"
                      max="10"
                      step="0.5"
                      value={hoursLost}
                      onChange={(e) => setHoursLost(parseFloat(e.target.value))}
                      className="audit-slider"
                    />
                  </div>
                </div>
              )}

              {/* STEP 3: Core 90-Day Goals */}
              {step === 3 && (
                <div className="audit-step-pane">
                  <h3>3. Primary Focus Goals</h3>
                  <p className="step-desc">Define 1 to 3 key objectives you want to achieve over the next 90 days (All Optional).</p>

                  <div className="audit-form-group">
                    <label>Primary Goal (Optional)</label>
                    <input
                      type="text"
                      placeholder="e.g. Build habit of 3 hours deep work daily"
                      value={goal1}
                      onChange={(e) => setGoal1(e.target.value)}
                      className="audit-input"
                    />
                  </div>

                  <div className="audit-form-group">
                    <label>Goal 2 (Optional)</label>
                    <input
                      type="text"
                      placeholder="e.g. Complete core web application project"
                      value={goal2}
                      onChange={(e) => setGoal2(e.target.value)}
                      className="audit-input"
                    />
                  </div>

                  <div className="audit-form-group">
                    <label>Goal 3 (Optional)</label>
                    <input
                      type="text"
                      placeholder="e.g. Exercise 4 days per week"
                      value={goal3}
                      onChange={(e) => setGoal3(e.target.value)}
                      className="audit-input"
                    />
                  </div>
                </div>
              )}

              {/* STEP 4: Primary Friction Pattern */}
              {step === 4 && (
                <div className="audit-step-pane">
                  <h3>4. Momentum Challenges</h3>
                  <p className="step-desc">What barrier usually disrupts your consistency or focus?</p>

                  <div className="audit-radio-group">
                    {frictionOptions.map((fOpt) => (
                      <label key={fOpt} className={`audit-radio-card ${frictionPattern === fOpt ? 'selected' : ''}`}>
                        <input
                          type="radio"
                          name="friction"
                          value={fOpt}
                          checked={frictionPattern === fOpt}
                          onChange={() => setFrictionPattern(fOpt)}
                        />
                        <span>{fOpt}</span>
                      </label>
                    ))}
                  </div>
                </div>
              )}

              {/* STEP 5: Coaching Style Selection */}
              {step === 5 && (
                <div className="audit-step-pane">
                  <h3>5. Coaching Style Preference</h3>
                  <p className="step-desc">How would you like your AI Mentor to communicate and guide you?</p>

                  <div className="coaching-style-selector" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginTop: '16px' }}>
                    <div 
                      className={`coaching-style-card ${coachingStyle === 'encouraging' ? 'selected' : ''}`}
                      onClick={() => setCoachingStyle('encouraging')}
                      style={{
                        padding: '16px',
                        borderRadius: '12px',
                        border: coachingStyle === 'encouraging' ? '2px solid #a855f7' : '1px solid rgba(255,255,255,0.1)',
                        background: coachingStyle === 'encouraging' ? 'rgba(168, 85, 247, 0.12)' : 'rgba(255,255,255,0.03)',
                        cursor: 'pointer',
                        transition: 'all 0.2s ease'
                      }}
                    >
                      <div style={{ fontWeight: 600, fontSize: '15px', marginBottom: '6px', color: '#fff' }}>
                        🌱 Supportive & Encouraging
                      </div>
                      <p style={{ fontSize: '13px', color: 'rgba(255,255,255,0.7)', margin: 0, lineHeight: 1.4 }}>
                        Gentle prompts, reflective questioning, positive reinforcement, and stress-free pacing.
                      </p>
                    </div>

                    <div 
                      className={`coaching-style-card ${coachingStyle === 'accountable' ? 'selected' : ''}`}
                      onClick={() => setCoachingStyle('accountable')}
                      style={{
                        padding: '16px',
                        borderRadius: '12px',
                        border: coachingStyle === 'accountable' ? '2px solid #a855f7' : '1px solid rgba(255,255,255,0.1)',
                        background: coachingStyle === 'accountable' ? 'rgba(168, 85, 247, 0.12)' : 'rgba(255,255,255,0.03)',
                        cursor: 'pointer',
                        transition: 'all 0.2s ease'
                      }}
                    >
                      <div style={{ fontWeight: 600, fontSize: '15px', marginBottom: '6px', color: '#fff' }}>
                        ⚡ Direct & High-Accountability
                      </div>
                      <p style={{ fontSize: '13px', color: 'rgba(255,255,255,0.7)', margin: 0, lineHeight: 1.4 }}>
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
