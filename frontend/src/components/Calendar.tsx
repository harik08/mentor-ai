import { privateFetch } from '../utils/apiClient';
import React, { useCallback, useEffect, useState, useMemo } from 'react';
import { API_BASE } from '../config';
import { Modal } from './ui/Modal';
import { fetchJsonWithRetry, getErrorMessage } from '../utils/apiClient';
import type { GoalData } from '../types';
import { useTicker } from '../hooks/useTicker';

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
  note?: string;
  skip_reason?: string;
  completed_at?: string | null;
}

export interface DayTrackerView {
  date: string;
  items: TrackerItem[];
  counts: {
    total: number;
    done: number;
    pending: number;
    skipped: number;
    missed: number;
    unknown: number;
  };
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

export interface CalendarProps {
  userId: number;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export interface CalendarDialogProps extends CalendarProps {
  isOpen: boolean;
  onClose: () => void;
}

import { istTodayStr, formatIstDate, addDays } from '../utils/istDate';

export const CalendarView: React.FC<CalendarProps> = ({ userId, onNotify }) => {
  const getTodayStr = istTodayStr;

  const [selectedDate, setSelectedDate] = useState<string>(getTodayStr);
  const [activeTab, setActiveTab] = useState<'tasks' | 'scheduled' | 'month'>('tasks');
  const [dayView, setDayView] = useState<DayTrackerView | null>(null);
  const [scheduledTasks, setScheduledTasks] = useState<ScheduledTask[]>([]);
  const [goals, setGoals] = useState<GoalData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>('');
  const [refreshTick, setRefreshTick] = useState(0);
  const [monthData, setMonthData] = useState<{ days: Record<string, { counts: { total: number; done: number; missed: number }; status: string }> } | null>(null);

  const { tickerData } = useTicker(userId);
  const tickerProgress = Number.isFinite(tickerData?.progress_pct) ? Math.min(100, Math.max(0, tickerData!.progress_pct)) : 0;

  // New Commitment State
  const [showAddForm, setShowAddForm] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newKind, setNewKind] = useState<'task' | 'habit'>('task');
  const [newTimeOfDay, setNewTimeOfDay] = useState('');
  const [newGoalId, setNewGoalId] = useState<number | ''>('');
  const [submittingTask, setSubmittingTask] = useState(false);

  // Skip reason modal
  const [skipTarget, setSkipTarget] = useState<TrackerItem | null>(null);
  const [skipReason, setSkipReason] = useState('');

  // 7-day strip centered around selectedDate
  const dateStrip = useMemo(() => {
    const current = new Date(selectedDate + 'T12:00:00');
    const dates: { dateStr: string; dayName: string; dayNum: number; isToday: boolean; isSelected: boolean }[] = [];
    const todayStr = getTodayStr();

    for (let i = -3; i <= 3; i++) {
      const d = new Date(current);
      d.setDate(current.getDate() + i);
      const year = d.getFullYear();
      const month = String(d.getMonth() + 1).padStart(2, '0');
      const day = String(d.getDate()).padStart(2, '0');
      const dateStr = `${year}-${month}-${day}`;
      const dayName = d.toLocaleDateString(undefined, { weekday: 'short' });
      const dayNum = d.getDate();

      dates.push({
        dateStr,
        dayName,
        dayNum,
        isToday: dateStr === todayStr,
        isSelected: dateStr === selectedDate,
      });
    }
    return dates;
  }, [selectedDate]);

  // Load Month Grid data
  const loadMonthData = useCallback(async () => {
    try {
      const current = new Date(selectedDate + 'T12:00:00');
      const year = current.getFullYear();
      const month = current.getMonth() + 1;
      const data = await fetchJsonWithRetry<{ days: Record<string, any> }>(
        `${API_BASE}/api/tracker/month?user_id=${userId}&year=${year}&month=${month}`,
        {},
        { retries: 1 }
      );
      setMonthData(data);
    } catch {
      // Ignore non-critical month grid error
    }
  }, [userId, selectedDate]);

  useEffect(() => {
    if (activeTab === 'month') {
      loadMonthData();
    }
  }, [activeTab, loadMonthData, refreshTick]);

  // Mark all pending tasks done
  const handleMarkAllDone = async () => {
    try {
      const res = await privateFetch(`${API_BASE}/api/tracker/mark-all-done`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, date: selectedDate }),
      });
      if (res.ok) {
        setRefreshTick((t) => t + 1);
        onNotify?.({ title: 'All Completed', desc: 'All pending tasks marked as done for today.', type: 'success' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Could not mark all tasks as done.', type: 'error' });
    }
  };

  // Load tracker data for the selected day
  const loadDayData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [dayData, schedData, goalsData] = await Promise.all([
        fetchJsonWithRetry<DayTrackerView>(
          `${API_BASE}/api/tracker/day?user_id=${userId}&date=${selectedDate}`,
          {},
          { retries: 1 }
        ),
        fetchJsonWithRetry<{ tasks?: ScheduledTask[] }>(
          `${API_BASE}/api/tasks/?user_id=${userId}`,
          {},
          { retries: 1 }
        ).catch(() => ({ tasks: [] })),
        fetchJsonWithRetry<GoalData[]>(
          `${API_BASE}/api/goals?user_id=${userId}`,
          {},
          { retries: 1 }
        ).catch(() => []),
      ]);

      setDayView(dayData);
      setScheduledTasks(schedData.tasks || []);
      setGoals(goalsData || []);
    } catch (err) {
      console.error('Error fetching calendar data:', err);
      setError(getErrorMessage(err, 'Could not load daily tasks.'));
    } finally {
      setLoading(false);
    }
  }, [userId, selectedDate]);

  useEffect(() => {
    let ignore = false;
    async function fetchCalendar() {
      setLoading(true);
      setError('');
      try {
        const [dayData, schedData, goalsData] = await Promise.all([
          fetchJsonWithRetry<DayTrackerView>(
            `${API_BASE}/api/tracker/day?user_id=${userId}&date=${selectedDate}`,
            {},
            { retries: 1 }
          ),
          fetchJsonWithRetry<{ tasks?: ScheduledTask[] }>(
            `${API_BASE}/api/tasks/?user_id=${userId}`,
            {},
            { retries: 1 }
          ).catch(() => ({ tasks: [] })),
          fetchJsonWithRetry<GoalData[]>(
            `${API_BASE}/api/goals?user_id=${userId}`,
            {},
            { retries: 1 }
          ).catch(() => []),
        ]);

        if (!ignore) {
          setDayView(dayData);
          setScheduledTasks(schedData.tasks || []);
          setGoals(goalsData || []);
        }
      } catch (err) {
        if (!ignore) {
          console.error('Error fetching calendar data:', err);
          setError(getErrorMessage(err, 'Could not load daily tasks.'));
        }
      } finally {
        if (!ignore) {
          setLoading(false);
        }
      }
    }

    fetchCalendar();
    return () => {
      ignore = true;
    };
  }, [userId, selectedDate, refreshTick]);

  // Toggle Task / Habit status
  const handleToggleTaskStatus = async (item: TrackerItem) => {
    const nextStatus: 'pending' | 'done' = item.status === 'done' ? 'pending' : 'done';

    // Optimistic UI Update
    setDayView((prev) => {
      if (!prev) return prev;
      const updatedItems: TrackerItem[] = prev.items.map((it) =>
        it.instance_id === item.instance_id ? { ...it, status: nextStatus } : it
      );
      const doneCount = updatedItems.filter((it) => it.status === 'done').length;
      return {
        ...prev,
        items: updatedItems,
        counts: {
          ...prev.counts,
          done: doneCount,
          pending: updatedItems.filter((it) => it.status === 'pending').length,
        },
        completion_rate: prev.counts.total > 0 ? doneCount / prev.counts.total : 0,
      };
    });

    try {
      const res = await privateFetch(`${API_BASE}/api/tracker/instances/${item.instance_id}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: nextStatus }),
      });
      if (!res.ok) {
        throw new Error('Failed to update task');
      }
      setRefreshTick((t) => t + 1);
    } catch (err) {
      console.error('Failed to update status:', err);
      onNotify?.({ title: 'Error', desc: 'Could not update task status.', type: 'error' });
      loadDayData();
    }
  };

  // Submit Skip
  const handleConfirmSkip = async () => {
    if (!skipTarget) return;
    try {
      const res = await privateFetch(`${API_BASE}/api/tracker/instances/${skipTarget.instance_id}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: 'skipped',
          confirmed: true,
          skip_reason: skipReason.trim() || 'Skipped for today',
        }),
      });
      if (res.ok) {
        setSkipTarget(null);
        setSkipReason('');
        setRefreshTick((t) => t + 1);
        onNotify?.({ title: 'Task Skipped', desc: 'Item marked as skipped.', type: 'info' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to skip task.', type: 'error' });
    }
  };

  // Create new task or habit
  const handleCreateCommitment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTitle.trim()) return;

    setSubmittingTask(true);
    try {
      const res = await privateFetch(`${API_BASE}/api/tracker/commitments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          title: newTitle.trim(),
          description: newDescription.trim(),
          kind: newKind,
          time_of_day: newTimeOfDay || '',
          start_date: selectedDate,
          goal_id: newGoalId ? Number(newGoalId) : undefined,
        }),
      });

      if (res.ok) {
        setNewTitle('');
        setNewDescription('');
        setNewTimeOfDay('');
        setNewGoalId('');
        setShowAddForm(false);
        setRefreshTick((t) => t + 1);
        onNotify?.({
          title: 'Added to Calendar',
          desc: `New ${newKind} "${newTitle.trim()}" added.`,
          type: 'success',
        });
      } else {
        throw new Error();
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Failed to create daily task.', type: 'error' });
    } finally {
      setSubmittingTask(false);
    }
  };

  // Date formatting helpers
  const formatSelectedDateHeader = (dateStr: string) => {
    try {
      return formatIstDate(dateStr, {
        weekday: 'long',
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      });
    } catch {
      return dateStr;
    }
  };

  const renderMonthGrid = () => {
    const current = new Date(selectedDate + 'T12:00:00');
    const year = current.getFullYear();
    const month = current.getMonth();
    const monthName = current.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });

    const firstDayOfMonth = new Date(year, month, 1);
    const startingDayOfWeek = (firstDayOfMonth.getDay() + 6) % 7;
    const daysInMonth = new Date(year, month + 1, 0).getDate();

    const cells = [];
    for (let i = 0; i < startingDayOfWeek; i++) {
      cells.push(<div key={`blank-start-${i}`} className="calendar-month-cell is-outside" />);
    }

    for (let d = 1; d <= daysInMonth; d++) {
      const monthStr = String(month + 1).padStart(2, '0');
      const dayStr = String(d).padStart(2, '0');
      const dateStr = `${year}-${monthStr}-${dayStr}`;
      const dayInfo = monthData?.days?.[dateStr];
      const isSelected = dateStr === selectedDate;

      cells.push(
        <div
          key={dateStr}
          className={`calendar-month-cell ${isSelected ? 'is-selected' : ''}`}
          onClick={() => {
            setSelectedDate(dateStr);
            setActiveTab('tasks');
          }}
        >
          <span className="calendar-month-date-num">{d}</span>
          {dayInfo && (
            <span
              className={`calendar-month-dot ${dayInfo.status}`}
              title={`${dayInfo.counts.done}/${dayInfo.counts.total} completed`}
            />
          )}
        </div>
      );
    }

    return (
      <div className="calendar-month-grid-wrapper">
        <div className="calendar-month-header">
          <h3 className="calendar-month-title">{monthName}</h3>
          <div className="calendar-date-nav">
            <button
              className="calendar-nav-arrow"
              onClick={() => {
                const prev = new Date(year, month - 1, 1);
                setSelectedDate(prev.toISOString().split('T')[0]);
              }}
            >
              ‹
            </button>
            <button
              className="calendar-nav-arrow"
              onClick={() => {
                const next = new Date(year, month + 1, 1);
                setSelectedDate(next.toISOString().split('T')[0]);
              }}
            >
              ›
            </button>
          </div>
        </div>
        <div className="calendar-month-grid">
          {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((h) => (
            <div key={h} className="calendar-month-day-header">
              {h}
            </div>
          ))}
          {cells}
        </div>
      </div>
    );
  };

  const pendingItems = dayView?.items.filter((it) => it.status === 'pending' || it.status === 'unknown') || [];
  const completedItems = dayView?.items.filter((it) => it.status === 'done') || [];
  const otherItems = dayView?.items.filter((it) => it.status === 'skipped' || it.status === 'missed') || [];

  return (
    <div className="calendar-container">
      {/* ── Top Bar: Title & View Tabs ── */}
      <div className="calendar-top-bar">
        <div>
          <h2 className="calendar-view-title">Daily Task & Calendar Hub</h2>
          <p className="calendar-view-subtitle">
            Track daily commitments, review habits, and monitor upcoming mentor check-ins.
          </p>
        </div>
        <div className="calendar-view-tabs">
          <button
            className={`calendar-tab-btn ${activeTab === 'tasks' ? 'active' : ''}`}
            onClick={() => setActiveTab('tasks')}
          >
            Daily Tasks & Habits
          </button>
          <button
            className={`calendar-tab-btn ${activeTab === 'month' ? 'active' : ''}`}
            onClick={() => setActiveTab('month')}
          >
            Month Grid
          </button>
          <button
            className={`calendar-tab-btn ${activeTab === 'scheduled' ? 'active' : ''}`}
            onClick={() => setActiveTab('scheduled')}
          >
            Scheduled Reminders ({scheduledTasks.length})
          </button>
        </div>
      </div>

      {activeTab === 'month' ? (
        renderMonthGrid()
      ) : activeTab === 'tasks' ? (
        <>
          {/* ── Celebration Banner ── */}
          {dayView?.completion_rate === 1 && dayView.counts.total > 0 && (
            <div className="calendar-celebration-banner">
              <span>🎉 All set for today! Great momentum.</span>
            </div>
          )}

          {/* ── Life Ticker Hero (Workstream E) ── */}
          {tickerData && (
            <div className="life-ticker-hero" role="region" aria-label="Life Ticker">
              <div className="ticker-left">
                <div className="ticker-phase-tag">{tickerData.phase_label}</div>
                <div className="ticker-time-left">{tickerData.time_left_label}</div>
                <div className="ticker-meta-line">
                  <span>⏰ Wake: <strong>{tickerData.waketime}</strong></span>
                  <span>🌙 Bed: <strong>{tickerData.bedtime}</strong></span>
                  <span>⏳ Waking Window: <strong>{tickerData.total_waking_hours}h</strong></span>
                  <span className="ticker-tz-tag">IST</span>
                </div>
              </div>
              <div className="ticker-ring-container">
                <svg width="90" height="90" viewBox="0 0 100 100">
                  <circle cx="50" cy="50" r="40" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="8" />
                  <circle
                    cx="50"
                    cy="50"
                    r="40"
                    fill="none"
                    stroke="var(--purple-500)"
                    strokeWidth="8"
                    strokeDasharray="251.2"
                    strokeDashoffset={251.2 * (1 - tickerProgress / 100)}
                    strokeLinecap="round"
                    transform="rotate(-90 50 50)"
                  />
                </svg>
                <span className="ticker-ring-text">{Math.round(tickerProgress)}%</span>
              </div>
            </div>
          )}

          {/* ── 7-Day Date Selector Strip ── */}
          <div className="calendar-date-strip-wrapper">
            <div className="calendar-date-nav">
              <button
                className="calendar-nav-arrow"
                onClick={() => setSelectedDate(addDays(selectedDate, -1))}
                aria-label="Previous Day"
                title="Previous Day"
              >
                ‹
              </button>
              <button
                className="calendar-today-btn"
                onClick={() => setSelectedDate(getTodayStr())}
              >
                Today
              </button>
              <button
                className="calendar-nav-arrow"
                onClick={() => setSelectedDate(addDays(selectedDate, 1))}
                aria-label="Next Day"
                title="Next Day"
              >
                ›
              </button>
            </div>

            <div className="calendar-date-strip">
              {dateStrip.map((item) => (
                <button
                  key={item.dateStr}
                  className={`calendar-date-pill ${item.isSelected ? 'is-selected' : ''} ${
                    item.isToday ? 'is-today' : ''
                  }`}
                  onClick={() => setSelectedDate(item.dateStr)}
                >
                  <span className="calendar-date-weekday">{item.dayName}</span>
                  <span className="calendar-date-number">{item.dayNum}</span>
                  {item.isToday && <span className="calendar-today-dot" />}
                </button>
              ))}
            </div>
          </div>

          {/* ── Selected Day Summary & Actions ── */}
          <div className="calendar-day-summary-row">
            <div className="calendar-day-heading-block">
              <h3 className="calendar-selected-day-title">{formatSelectedDateHeader(selectedDate)}</h3>
              {dayView && (
                <div className="calendar-progress-badge">
                  <span>
                    {dayView.counts.done} of {dayView.counts.total} completed ({Math.round(dayView.completion_rate * 100)}%)
                  </span>
                  <div className="calendar-progress-track">
                    <div
                      className="calendar-progress-fill"
                      style={{ width: `${Math.round(dayView.completion_rate * 100)}%` }}
                    />
                  </div>
                </div>
              )}
            </div>

            <div className="calendar-action-buttons-group">
              {pendingItems.length > 0 && (
                <button
                  className="btn-secondary btn--sm calendar-mark-all-btn"
                  onClick={handleMarkAllDone}
                  title="Mark all pending tasks as done"
                >
                  ✓ Mark All Done
                </button>
              )}
              <button
                className="btn-primary btn--sm calendar-add-task-btn"
                onClick={() => setShowAddForm(!showAddForm)}
              >
                {showAddForm ? '✕ Close' : '+ Add Task / Habit'}
              </button>
            </div>
          </div>

          {/* ── Add Task / Commitment Form ── */}
          {showAddForm && (
            <form className="calendar-add-form" onSubmit={handleCreateCommitment}>
              <h4 className="calendar-form-title">Create New Daily Commitment</h4>
              <div className="calendar-form-grid">
                <div className="calendar-form-field full-width">
                  <label className="calendar-form-label">Task / Habit Title *</label>
                  <input
                    type="text"
                    className="settings-input"
                    placeholder="e.g. 30 mins System Design Study"
                    value={newTitle}
                    onChange={(e) => setNewTitle(e.target.value)}
                    required
                    autoFocus
                  />
                </div>

                <div className="calendar-form-field">
                  <label className="calendar-form-label">Type</label>
                  <select
                    className="settings-select"
                    value={newKind}
                    onChange={(e) => setNewKind(e.target.value as 'task' | 'habit')}
                  >
                    <option value="task">Single Task</option>
                    <option value="habit">Recurring Daily Habit</option>
                  </select>
                </div>

                <div className="calendar-form-field">
                  <label className="calendar-form-label">Time of Day (Optional)</label>
                  <input
                    type="time"
                    className="settings-input"
                    value={newTimeOfDay}
                    onChange={(e) => setNewTimeOfDay(e.target.value)}
                  />
                </div>

                <div className="calendar-form-field full-width">
                  <label className="calendar-form-label">Connect to Goal (Optional)</label>
                  <select
                    className="settings-select"
                    value={newGoalId}
                    onChange={(e) => setNewGoalId(e.target.value ? Number(e.target.value) : '')}
                  >
                    <option value="">-- None / General Focus --</option>
                    {goals.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.title} ({g.category})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="calendar-form-actions">
                <button
                  type="button"
                  className="btn-secondary btn--sm"
                  onClick={() => setShowAddForm(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn-primary btn--sm"
                  disabled={submittingTask || !newTitle.trim()}
                >
                  {submittingTask ? 'Saving...' : 'Save Commitment'}
                </button>
              </div>
            </form>
          )}

          {/* ── Tasks List ── */}
          {loading ? (
            <div className="calendar-loading">Loading daily tasks and commitments...</div>
          ) : error ? (
            <div className="calendar-loading calendar-error">
              <p>{error}</p>
              <button className="btn-secondary btn--sm" onClick={loadDayData}>
                Try again
              </button>
            </div>
          ) : dayView?.items.length === 0 ? (
            <div className="no-tasks-card">
              <svg
                width="32"
                height="32"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.5"
                className="no-tasks-icon"
              >
                <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
                <line x1="16" y1="2" x2="16" y2="6" />
                <line x1="8" y1="2" x2="8" y2="6" />
                <line x1="3" y1="10" x2="21" y2="10" />
              </svg>
              <h4 className="no-tasks-heading">No commitments scheduled for this day</h4>
              <p className="no-tasks no-tasks-desc">
                Add your daily habits or tasks to hold yourself accountable with your AI Mentor.
              </p>
              <button
                className="btn-primary btn--sm"
                onClick={() => setShowAddForm(true)}
              >
                + Add your first task
              </button>
            </div>
          ) : (
            <div className="calendar-task-sections">
              {/* Due / Pending Section */}
              {pendingItems.length > 0 && (
                <div className="calendar-task-group">
                  <h4 className="calendar-group-title">
                    Pending / Due Today ({pendingItems.length})
                  </h4>
                  <div className="calendar-task-items">
                    {pendingItems.map((item) => (
                      <div key={item.instance_id} className="calendar-task-row pending">
                        <button
                          className="calendar-check-btn"
                          onClick={() => handleToggleTaskStatus(item)}
                          title="Mark as completed"
                          aria-label={`Complete ${item.title}`}
                        >
                          <span className="calendar-check-circle" />
                        </button>

                        <div className="calendar-task-info-block">
                          <div className="calendar-task-title-line">
                            <span className="calendar-task-title">{item.title}</span>
                            {item.due_time && (
                              <span className="calendar-time-tag">🕒 {item.due_time}</span>
                            )}
                            <span className={`calendar-kind-tag ${item.kind}`}>
                              {item.kind}
                            </span>
                            {item.streak > 0 && (
                              <span className="calendar-streak-tag">🔥 {item.streak}d</span>
                            )}
                          </div>
                          {item.goal_title && (
                            <div className="calendar-linked-goal">
                              🎯 Goal: {item.goal_title}
                            </div>
                          )}
                          {item.description && (
                            <p className="calendar-task-description">{item.description}</p>
                          )}
                        </div>

                        <div className="calendar-task-actions">
                          <button
                            className="btn-secondary btn--xs"
                            onClick={() => {
                              setSkipTarget(item);
                              setSkipReason('');
                            }}
                            title="Skip this task for today"
                          >
                            Skip
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Completed Section */}
              {completedItems.length > 0 && (
                <div className="calendar-task-group">
                  <h4 className="calendar-group-title calendar-group-title--done">
                    Completed ({completedItems.length})
                  </h4>
                  <div className="calendar-task-items">
                    {completedItems.map((item) => (
                      <div key={item.instance_id} className="calendar-task-row completed">
                        <button
                          className="calendar-check-btn checked"
                          onClick={() => handleToggleTaskStatus(item)}
                          title="Mark as pending"
                          aria-label={`Uncomplete ${item.title}`}
                        >
                          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                            <polyline points="20 6 9 17 4 12" />
                          </svg>
                        </button>

                        <div className="calendar-task-info-block">
                          <div className="calendar-task-title-line">
                            <span className="calendar-task-title is-done">{item.title}</span>
                            <span className="status-badge completed">Done</span>
                            {item.streak > 0 && (
                              <span className="calendar-streak-tag">🔥 {item.streak}d</span>
                            )}
                          </div>
                          {item.goal_title && (
                            <div className="calendar-linked-goal">
                              🎯 Goal: {item.goal_title}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Skipped / Missed Section */}
              {otherItems.length > 0 && (
                <div className="calendar-task-group">
                  <h4 className="calendar-group-title">
                    Other / Missed ({otherItems.length})
                  </h4>
                  <div className="calendar-task-items">
                    {otherItems.map((item) => (
                      <div key={item.instance_id} className="calendar-task-row other">
                        <span className={`status-badge ${item.status}`}>
                          {item.status}
                        </span>
                        <div className="calendar-task-info-block">
                          <span className="calendar-task-title">{item.title}</span>
                          {item.skip_reason && (
                            <span className="calendar-skip-reason">Reason: {item.skip_reason}</span>
                          )}
                        </div>
                        <button
                          className="btn-secondary btn--xs"
                          onClick={() => handleToggleTaskStatus(item)}
                        >
                          Restore
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </>
      ) : (
        /* ── Scheduled Check-ins Tab ── */
        <div className="calendar-scheduled-section">
          <div className="calendar-header-section">
            <h3 className="calendar-section-title">Upcoming AI Mentor Reminders</h3>
            <p className="calendar-subtitle">
              Proactive check-ins automatically scheduled by your AI mentor during conversations.
            </p>
          </div>

          {scheduledTasks.length === 0 ? (
            <div className="no-tasks-card">
              <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" className="no-tasks-icon">
                <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
                <line x1="16" y1="2" x2="16" y2="6" />
                <line x1="8" y1="2" x2="8" y2="6" />
                <line x1="3" y1="10" x2="21" y2="10" />
              </svg>
              <h4 className="no-tasks-heading">No proactive check-ins scheduled</h4>
              <p className="no-tasks no-tasks-desc">
                Ask your AI Mentor in chat to set reminders (e.g. "Remind me to review my goals at 8 PM") to schedule proactive notifications.
              </p>
            </div>
          ) : (
            <div className="calendar-scheduled-list">
              {scheduledTasks.map((t) => (
                <div key={t.id} className={`task-card ${t.is_completed ? 'completed' : ''}`}>
                  <div className="task-card-header">
                    <span className="task-time">
                      {new Date(t.schedule_time.replace(' ', 'T')).toLocaleString(undefined, {
                        weekday: 'short',
                        month: 'short',
                        day: 'numeric',
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </span>
                    {t.is_completed === 1 ? (
                      <span className="status-badge completed">Completed</span>
                    ) : (
                      <span className="status-badge pending">Scheduled</span>
                    )}
                  </div>
                  <div className="task-title">{t.title}</div>
                  {t.description && <div className="task-desc">{t.description}</div>}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── Skip Friction Modal ── */}
      {skipTarget && (
        <div className="memory-panel-overlay" onClick={() => setSkipTarget(null)}>
          <div className="modal-dialog-box" onClick={(e) => e.stopPropagation()}>
            <h3 className="modal-dialog-title">Skip "{skipTarget.title}"?</h3>
            <p className="text-secondary text-xs mb-3">
              Consistency is key to forming lasting habits. If you need to skip today, please record a quick reason.
            </p>
            <input
              type="text"
              className="settings-input"
              placeholder="e.g. Traveling / Unwell / Prioritized client delivery"
              value={skipReason}
              onChange={(e) => setSkipReason(e.target.value)}
              autoFocus
            />
            <div className="modal-actions-row">
              <button className="btn-secondary" onClick={() => setSkipTarget(null)}>
                Keep Active
              </button>
              <button className="btn-primary" onClick={handleConfirmSkip}>
                Confirm Skip
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const CalendarDialog: React.FC<CalendarDialogProps> = ({
  isOpen,
  onClose,
  userId,
  onNotify,
}) => {
  return (
    <Modal isOpen={isOpen} onClose={onClose} size="lg" ariaLabel="Calendar and Daily Task Tracker">
      <CalendarView userId={userId} onNotify={onNotify} />
    </Modal>
  );
};

export default CalendarDialog;
