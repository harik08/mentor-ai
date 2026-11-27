import React, { useCallback, useEffect, useState } from 'react';
import { API_BASE } from '../config';
import { Modal } from './ui/Modal';
import { fetchJsonWithRetry, getErrorMessage } from '../utils/apiClient';
import { Check, ChevronLeft, ChevronRight, SkipForward, Target, Trash2, CalendarDays, BellRing } from './AreaIcons';
import { accountabilityTodayStr, istTodayStr, formatIstDate, addDays } from '../utils/istDate';
import type { GoalData } from '../types';
import { requestGameRefresh } from '../utils/gameApi';

export interface TrackerItem {
  instance_id: number;
  commitment_id: number;
  title: string;
  description: string;
  due_time: string;
  status: 'pending' | 'done' | 'skipped' | 'missed' | 'unknown';
  kind: 'habit' | 'task' | 'directive';
  source: 'user' | 'mentor' | 'system';
  streak: number;
  longest_streak: number;
  goal_title?: string;
}

export interface DayTrackerView {
  date: string;
  items: TrackerItem[];
  counts: { total: number; done: number; pending: number; skipped: number; missed: number; unknown: number };
  completion_rate: number;
}

export interface ScheduledTask {
  id: number;
  title: string;
  description: string;
  schedule_time: string;
  cron_expression?: string;
  is_completed: number;
}

type Notify = (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;

export interface CalendarProps {
  userId: number;
  onNotify?: Notify;
  /** Shows a back button that returns to the chat. */
  onClose?: () => void;
}

export interface CalendarDialogProps extends CalendarProps {
  isOpen: boolean;
  onClose: () => void;
}

type Tab = 'today' | 'month' | 'reminders';
type MonthData = { days: Record<string, { counts: { total: number; done: number }; status: string }> };

const SUGGESTIONS = ['Gym', 'In bed by 1:00 AM', '1 hour of AI learning', 'No Reels after midnight'];
const RING = 2 * Math.PI * 26;

const sendJson = (url: string, method: string, body?: unknown) => fetchJsonWithRetry(`${API_BASE}${url}`, {
  method,
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
}, { retries: 0 });

const shiftMonth = (dateStr: string, delta: number) => {
  const [year, month] = dateStr.split('-').map(Number);
  const next = new Date(Date.UTC(year, month - 1 + delta, 1));
  return next.toISOString().slice(0, 10);
};

const IST_TZ = 'Asia/Kolkata';

/** Reminder times are stored as IST wall-clock strings ("2026-08-25 20:00:00"); show them like "Today, 8:00 PM". */
const formatReminderTime = (raw: string): string => {
  const iso = raw.trim().replace(' ', 'T');
  const when = new Date(/(Z|[+-]\d\d:?\d\d)$/.test(iso) ? iso : `${iso}+05:30`);
  if (Number.isNaN(when.getTime())) return 'Time not set';
  const dayKey = new Intl.DateTimeFormat('en-CA', { timeZone: IST_TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(when);
  const now = istTodayStr();
  const clock = when.toLocaleTimeString('en-IN', { timeZone: IST_TZ, hour: 'numeric', minute: '2-digit', hour12: true }).toUpperCase();
  const label = dayKey === now ? 'Today'
    : dayKey === addDays(now, 1) ? 'Tomorrow'
    : dayKey === addDays(now, -1) ? 'Yesterday'
    : when.toLocaleDateString('en-IN', { timeZone: IST_TZ, weekday: 'short', day: 'numeric', month: 'short' });
  return `${label}, ${clock}`;
};

const dayStatus = (info?: { counts: { total: number; done: number }; status: string }): string => {
  if (!info || info.counts.total === 0) return '';
  if (info.status === 'completed' || info.status === 'partial' || info.status === 'missed') return info.status;
  return info.counts.done === info.counts.total ? 'completed' : '';
};

export const CalendarView: React.FC<CalendarProps> = ({ userId, onNotify, onClose }) => {
  const [selectedDate, setSelectedDate] = useState<string>(() => accountabilityTodayStr());
  const [tab, setTab] = useState<Tab>('today');
  const [day, setDay] = useState<DayTrackerView | null>(null);
  const [reminders, setReminders] = useState<ScheduledTask[]>([]);
  const [goals, setGoals] = useState<GoalData[]>([]);
  const [month, setMonth] = useState<MonthData | null>(null);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);
  const [title, setTitle] = useState('');
  const [repeats, setRepeats] = useState(true);
  const [time, setTime] = useState('');
  const [goalId, setGoalId] = useState('');
  const [goalTitle, setGoalTitle] = useState('');
  const [busy, setBusy] = useState(false);

  // The backend's day rolls over at 02:00 IST, so "today" must too (see accountabilityTodayStr).
  const today = accountabilityTodayStr();
  const reload = useCallback(() => setTick((value) => value + 1), []);
  useEffect(() => {
    window.addEventListener('goals:changed', reload);
    return () => window.removeEventListener('goals:changed', reload);
  }, [reload]);
  const fail = (title_: string, failure: unknown) =>
    onNotify?.({ title: title_, desc: getErrorMessage(failure, 'Please retry.'), type: 'error' });

  useEffect(() => {
    let ignore = false;
    const get = <T,>(url: string) => fetchJsonWithRetry<T>(`${API_BASE}${url}`, {}, { retries: 1 });
    Promise.all([
      get<DayTrackerView>(`/api/tracker/day?user_id=${userId}&date=${selectedDate}`),
      get<{ tasks?: ScheduledTask[] }>(`/api/tasks/?user_id=${userId}`).catch(() => ({ tasks: [] })),
      get<{ goals?: GoalData[] }>(`/api/goals?user_id=${userId}`).catch(() => ({ goals: [] })),
    ]).then(([dayView, tasks, goalData]) => {
      if (ignore) return;
      setDay({ ...dayView, date: selectedDate });
      setReminders(tasks.tasks || []);
      setGoals((goalData.goals || []).filter((goal) => goal.status === 'active'));
      setError('');
    }).catch((failure) => {
      if (!ignore) setError(getErrorMessage(failure, 'Could not load your day.'));
    });
    return () => { ignore = true; };
  }, [userId, selectedDate, tick]);

  const monthKey = selectedDate.slice(0, 7);
  useEffect(() => {
    if (tab !== 'month') return;
    let ignore = false;
    const [year, monthNumber] = monthKey.split('-').map(Number);
    fetchJsonWithRetry<MonthData>(`${API_BASE}/api/tracker/month?user_id=${userId}&year=${year}&month=${monthNumber}`)
      .then((data) => { if (!ignore) setMonth(data); })
      .catch(() => { /* the grid still works without the dots */ });
    return () => { ignore = true; };
  }, [tab, monthKey, userId, tick]);

  // A day that has not finished loading must not show the previous day's list.
  const view = day?.date === selectedDate ? day : null;
  const items = view?.items ?? [];
  const done = items.filter((item) => item.status === 'done').length;
  const percent = items.length ? Math.round((done / items.length) * 100) : 0;

  const setStatus = async (item: TrackerItem, status: 'done' | 'pending' | 'skipped') => {
    // Tick immediately; the reload afterwards brings streaks up to date.
    setDay((current) => current && {
      ...current,
      items: current.items.map((other) => (other.instance_id === item.instance_id ? { ...other, status } : other)),
    });
    try {
      await sendJson(`/api/tracker/instances/${item.instance_id}/status`, 'POST',
        status === 'skipped' ? { status, confirmed: true, skip_reason: 'Skipped for the day' } : { status });
    } catch (failure) {
      fail('Could not update', failure);
    } finally {
      reload();
      requestGameRefresh();
    }
  };

  const removeItem = async (item: TrackerItem) => {
    if (!window.confirm(`Stop tracking “${item.title}”? Past ticks are kept.`)) return;
    try {
      await sendJson(`/api/tracker/commitments/${item.commitment_id}`, 'DELETE');
      setDay((current) => current && { ...current, items: current.items.filter((other) => other.commitment_id !== item.commitment_id) });
      reload();
    } catch (failure) {
      fail('Could not remove', failure);
    }
  };

  const addItem = async (name: string) => {
    if (!name.trim() || busy) return;
    setBusy(true);
    try {
      await sendJson('/api/tracker/commitments', 'POST', {
        user_id: userId,
        title: name.trim(),
        kind: repeats ? 'habit' : 'task',
        schedule_json: JSON.stringify({ freq: repeats ? 'daily' : 'once' }),
        time_of_day: time,
        start_date: selectedDate,
        goal_id: goalId ? Number(goalId) : undefined,
      });
      setTitle(''); setTime(''); setGoalId('');
      reload();
    } catch (failure) {
      fail('Could not add', failure);
    } finally {
      setBusy(false);
    }
  };

  const addGoal = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!goalTitle.trim() || busy) return;
    setBusy(true);
    try {
      await sendJson('/api/goals', 'POST', { user_id: userId, title: goalTitle.trim(), category: 'General' });
      setGoalTitle('');
      reload();
    } catch (failure) {
      fail('Could not add the goal', failure);
    } finally {
      setBusy(false);
    }
  };

  const completeGoal = async (goal: GoalData) => {
    if (!window.confirm(`Mark the goal “${goal.title}” as achieved?`)) return;
    try {
      await sendJson(`/api/goals/${goal.id}`, 'PUT', { status: 'completed', progress: 100 });
      onNotify?.({ title: 'Goal achieved', desc: goal.title, type: 'success' });
      reload();
      requestGameRefresh();
    } catch (failure) {
      fail('Could not update the goal', failure);
    }
  };

  const heading = selectedDate === today ? 'Today' : formatIstDate(selectedDate, { weekday: 'long' });
  const week = Array.from({ length: 7 }, (_, index) => addDays(selectedDate, index - 3));

  const renderToday = () => (
    <>
      <div className="hub-week" role="group" aria-label="Choose a day">
        <button type="button" className="hub-arrow" onClick={() => setSelectedDate(addDays(selectedDate, -7))} aria-label="Previous week"><ChevronLeft size={18} aria-hidden="true" /></button>
        {week.map((date) => (
          <button
            type="button"
            key={date}
            className={`hub-day ${date === selectedDate ? 'is-selected' : ''} ${date === today ? 'is-today' : ''}`}
            aria-pressed={date === selectedDate}
            onClick={() => setSelectedDate(date)}
          >
            <span>{formatIstDate(date, { weekday: 'narrow' })}</span>
            <strong>{Number(date.slice(8))}</strong>
            <i className={`hub-day-dot ${dayStatus(month?.days?.[date])}`} aria-hidden="true" />
          </button>
        ))}
        <button type="button" className="hub-arrow" onClick={() => setSelectedDate(addDays(selectedDate, 7))} aria-label="Next week"><ChevronRight size={18} aria-hidden="true" /></button>
      </div>

      <section className={`hub-progress ${items.length > 0 && done === items.length ? 'is-complete' : ''}`} aria-live="polite">
        <svg viewBox="0 0 64 64" className="hub-ring" aria-hidden="true">
          <circle cx="32" cy="32" r="26" className="hub-ring-track" />
          <circle cx="32" cy="32" r="26" className="hub-ring-fill" strokeDasharray={RING} strokeDashoffset={RING * (1 - percent / 100)} />
        </svg>
        <span className="hub-ring-label" aria-hidden="true">{items.length ? `${percent}%` : '–'}</span>
        <div className="hub-progress-text">
          <h3>{items.length ? `${done} of ${items.length} completed` : 'Nothing to tick yet'}</h3>
          <p>{items.length === 0 ? 'Add the few things you want to do daily.' : done === items.length ? 'All done. Nicely handled.' : `${items.length - done} left for ${selectedDate === today ? 'today' : 'this day'}.`}</p>
        </div>
      </section>

      {error ? (
        <div className="hub-empty" role="alert"><p>{error}</p><button type="button" className="btn-secondary" onClick={reload}>Try again</button></div>
      ) : !view ? (
        <div className="hub-skeleton" role="status" aria-label="Loading your day"><span /><span /><span /></div>
      ) : (
        <ul className="hub-list">
          {items.length === 0 && (
            <li className="hub-empty hub-empty-card"><CalendarDays size={22} aria-hidden="true" /><span>Nothing planned for this day.</span></li>
          )}
          {items.map((item) => {
            const checked = item.status === 'done';
            return (
              <li key={item.instance_id} className={`hub-item is-${item.status}`}>
                <button
                  type="button"
                  className={`hub-check ${checked ? 'is-checked' : ''}`}
                  onClick={() => void setStatus(item, checked ? 'pending' : 'done')}
                  aria-label={checked ? `Uncomplete ${item.title}` : `Complete ${item.title}`}
                  aria-pressed={checked}
                >
                  {checked && <Check size={18} strokeWidth={3} aria-hidden="true" />}
                </button>
                <div className="hub-item-text">
                  <span className="hub-item-title">{item.title}</span>
                  <span className="hub-item-meta">
                    {item.due_time && <span>{item.due_time}</span>}
                    {item.streak > 0 && <span className="hub-streak">🔥 {item.streak}d</span>}
                    {item.goal_title && <span>🎯 {item.goal_title}</span>}
                    {item.status === 'skipped' && <span>Skipped</span>}
                    {item.status === 'missed' && <span>Missed</span>}
                  </span>
                </div>
                <div className="hub-item-actions">
                  {item.status === 'pending' && (
                    <button type="button" className="hub-icon" onClick={() => void setStatus(item, 'skipped')} aria-label={`Skip ${item.title}`} title="Skip for today">
                      <SkipForward size={16} aria-hidden="true" />
                    </button>
                  )}
                  <button type="button" className="hub-icon is-danger" onClick={() => void removeItem(item)} aria-label={`Remove ${item.title}`} title="Stop tracking">
                    <Trash2 size={16} aria-hidden="true" />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <form className="hub-add" onSubmit={(event) => { event.preventDefault(); void addItem(title); }}>
        <div className="hub-add-row">
          <input className="hub-input" value={title} maxLength={200} onChange={(event) => setTitle(event.target.value)} placeholder="Add a task or habit…" aria-label="New task or habit" />
          <button type="submit" className="btn-primary" disabled={busy || !title.trim()}>Add</button>
        </div>
        {title.trim() && (
          <div className="hub-add-options">
            <select className="hub-input" value={repeats ? 'daily' : 'once'} onChange={(event) => setRepeats(event.target.value === 'daily')} aria-label="How often">
              <option value="daily">Every day</option>
              <option value="once">Only this day</option>
            </select>
            <input className="hub-input" type="time" value={time} onChange={(event) => setTime(event.target.value)} aria-label="Time (optional)" />
            {goals.length > 0 && (
              <select className="hub-input" value={goalId} onChange={(event) => setGoalId(event.target.value)} aria-label="Linked goal (optional)">
                <option value="">No linked goal</option>
                {goals.map((goal) => <option key={goal.id} value={goal.id}>{goal.title}</option>)}
              </select>
            )}
          </div>
        )}
        {view && items.length === 0 && (
          <div className="hub-suggestions">
            {SUGGESTIONS.map((name) => (
              <button type="button" key={name} className="hub-chip" disabled={busy} onClick={() => void addItem(name)}>+ {name}</button>
            ))}
          </div>
        )}
      </form>

      <section className="hub-goals">
        <h3>Goals</h3>
        <p className="hub-hint">Your mentor knows these and may ask about them when it fits the conversation.</p>
        <ul className="hub-list">
          {goals.map((goal) => (
            <li key={goal.id} className="hub-item">
              <span className="hub-goal-dot" aria-hidden="true"><Target size={18} /></span>
              <div className="hub-item-text">
                <span className="hub-item-title">{goal.title}</span>
                {goal.progress > 0 && (
                  <span className="hub-goal-progress">
                    <progress max={100} value={Math.min(100, goal.progress)} aria-label={`${goal.title} progress`} />
                    <span>{Math.round(goal.progress)}%</span>
                  </span>
                )}
              </div>
              <button type="button" className="hub-ghost" onClick={() => void completeGoal(goal)}>
                <Check size={14} aria-hidden="true" />Achieved
              </button>
            </li>
          ))}
        </ul>
        <form className="hub-add-row" onSubmit={addGoal}>
          <input className="hub-input" value={goalTitle} maxLength={200} onChange={(event) => setGoalTitle(event.target.value)} placeholder="Add a goal…" aria-label="New goal" />
          <button type="submit" className="btn-secondary" disabled={busy || !goalTitle.trim()}>Add goal</button>
        </form>
      </section>
    </>
  );

  const renderMonth = () => {
    const [year, monthNumber] = monthKey.split('-').map(Number);
    const blanks = (new Date(Date.UTC(year, monthNumber - 1, 1)).getUTCDay() + 6) % 7;
    const length = new Date(Date.UTC(year, monthNumber, 0)).getUTCDate();
    return (
      <>
        <div className="hub-month-head">
          <button type="button" className="hub-arrow" onClick={() => setSelectedDate(shiftMonth(selectedDate, -1))} aria-label="Previous month"><ChevronLeft size={18} aria-hidden="true" /></button>
          <h3>{formatIstDate(`${monthKey}-01`, { month: 'long', year: 'numeric' })}</h3>
          <button type="button" className="hub-arrow" onClick={() => setSelectedDate(shiftMonth(selectedDate, 1))} aria-label="Next month"><ChevronRight size={18} aria-hidden="true" /></button>
        </div>
        <div className="hub-month">
          {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((name) => <span key={name} className="hub-month-weekday">{name}</span>)}
          {Array.from({ length: blanks }, (_, index) => <span key={`blank-${index}`} />)}
          {Array.from({ length }, (_, index) => {
            const date = `${monthKey}-${String(index + 1).padStart(2, '0')}`;
            const info = month?.days?.[date];
            return (
              <button
                type="button"
                key={date}
                className={`hub-month-day ${date === today ? 'is-today' : ''} ${info ? `is-${info.status}` : ''}`}
                onClick={() => { setSelectedDate(date); setTab('today'); }}
                aria-label={info ? `${date}: ${info.counts.done} of ${info.counts.total} completed` : date}
              >
                {index + 1}
              </button>
            );
          })}
        </div>
        <p className="hub-hint hub-legend"><span className="is-completed">All done</span><span className="is-partial">Partly</span><span className="is-missed">Missed</span></p>
      </>
    );
  };

  const renderReminders = () => (
    <>
      <p className="hub-hint">Reminders saved in the app. Ask in chat, for example “remind me to sleep at 12:30”.</p>
      {reminders.length === 0 ? (
        <p className="hub-empty hub-empty-card"><BellRing size={22} aria-hidden="true" /><span>No reminders saved.</span></p>
      ) : (
        <ul className="hub-list">
          {reminders.map((reminder) => (
            <li key={reminder.id} className={`hub-item ${reminder.is_completed ? 'is-done' : ''}`}>
              <div className="hub-item-text">
                <span className="hub-item-title">{reminder.title}</span>
                <span className="hub-item-meta">
                  <span>{formatReminderTime(reminder.schedule_time)}</span>
                  <span>{reminder.is_completed ? 'Completed' : 'Scheduled'}</span>
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );

  return (
    <div className="hub">
      <header className="hub-header">
        {onClose && (
          <button type="button" className="hub-back" onClick={onClose} aria-label="Back to chat">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><polyline points="15 18 9 12 15 6" /></svg>
            <span>Back</span>
          </button>
        )}
        <div className="hub-heading">
          <h2>{tab === 'today' ? heading : tab === 'month' ? 'Month' : 'Reminders'}</h2>
          <p>{formatIstDate(selectedDate, { day: 'numeric', month: 'long', year: 'numeric' })}</p>
        </div>
        {selectedDate !== today && <button type="button" className="hub-link" onClick={() => setSelectedDate(today)}>Go to today</button>}
      </header>

      <nav className="hub-tabs" aria-label="Calendar views">
        {([['today', 'Daily list'], ['month', 'Month'], ['reminders', `Reminders (${reminders.length})`]] as [Tab, string][]).map(([id, label]) => (
          <button type="button" key={id} className={tab === id ? 'is-active' : ''} aria-pressed={tab === id} onClick={() => setTab(id)}>{label}</button>
        ))}
      </nav>

      <div className="hub-body">
        {tab === 'today' ? renderToday() : tab === 'month' ? renderMonth() : renderReminders()}
      </div>
    </div>
  );
};

export const CalendarDialog: React.FC<CalendarDialogProps> = ({ isOpen, onClose, userId, onNotify }) => (
  <Modal isOpen={isOpen} onClose={onClose} size="md" ariaLabel="Calendar and daily list">
    <CalendarView userId={userId} onNotify={onNotify} onClose={onClose} />
  </Modal>
);

export default CalendarDialog;
