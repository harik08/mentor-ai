import React, { useCallback, useEffect, useState } from 'react';
import { API_BASE } from '../config';
import { fetchJsonWithRetry, getErrorMessage } from '../utils/apiClient';
import './Calendar.css';

interface Task {
  id: number;
  title: string;
  description: string;
  schedule_time: string;
  is_completed: number;
}

export const CalendarView: React.FC = () => {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>('');

  const loadTasks = useCallback(async () => {
    setError('');
    try {
      const data = await fetchJsonWithRetry<{ tasks?: Task[] }>(
        `${API_BASE}/api/tasks/`,
        {},
        { retries: 1 },
      );
      setTasks(data.tasks || []);
    } catch (err) {
      console.error('Error fetching tasks', err);
      setError(getErrorMessage(err, 'Could not load check-ins right now.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let isMounted = true;
    const fetchTasks = async () => {
      try {
        const data = await fetchJsonWithRetry<{ tasks?: Task[] }>(
          `${API_BASE}/api/tasks/`,
          {},
          { retries: 1 },
        );
        if (isMounted) setTasks(data.tasks || []);
      } catch (err) {
        if (isMounted) {
          console.error('Error fetching tasks', err);
          setError(getErrorMessage(err, 'Could not load check-ins right now.'));
        }
      } finally {
        if (isMounted) setLoading(false);
      }
    };
    fetchTasks();
    return () => {
      isMounted = false;
    };
  }, []);

  const formatTaskTime = (timeStr: string) => {
    try {
      const date = new Date(timeStr.replace(' ', 'T'));
      if (isNaN(date.getTime())) return timeStr;
      return date.toLocaleString(undefined, {
        weekday: 'short',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      });
    } catch {
      return timeStr;
    }
  };

  if (loading) return <div className="calendar-loading">Loading check-ins schedule...</div>;

  if (error) {
    return (
      <div className="calendar-loading calendar-error" role="status" aria-live="polite">
        <p>{error}</p>
        <button type="button" className="calendar-retry-btn" onClick={loadTasks}>Try again</button>
      </div>
    );
  }

  return (
    <div className="calendar-container">
      <div className="calendar-header-section">
        <h3 className="calendar-section-title">Upcoming Mentor Check-ins</h3>
        <p className="calendar-subtitle">
          Proactive reminders and progress check-ins scheduled with your AI Mentor.
        </p>
      </div>

      <div className="task-list">
        {tasks.length === 0 ? (
          <div className="no-tasks-card" style={{ padding: '24px', textAlign: 'center', background: 'rgba(255,255,255,0.02)', borderRadius: '12px', border: '1px dashed rgba(255,255,255,0.1)' }}>
            <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" style={{ margin: '0 auto 12px', color: 'rgba(255,255,255,0.4)' }}>
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2" />
              <line x1="16" y1="2" x2="16" y2="6" />
              <line x1="8" y1="2" x2="8" y2="6" />
              <line x1="3" y1="10" x2="21" y2="10" />
            </svg>
            <h4 style={{ margin: '0 0 6px', fontSize: '15px', color: '#fff' }}>No upcoming check-ins scheduled</h4>
            <p className="no-tasks" style={{ margin: 0, fontSize: '13px', color: 'rgba(255,255,255,0.6)' }}>
              Ask your AI Mentor in chat to set reminders (e.g. "Remind me to review my goals at 8 PM") to automatically schedule proactive pings.
            </p>
          </div>
        ) : (
          tasks.map(task => (
            <div key={task.id} className={`task-card ${task.is_completed ? 'completed' : ''}`}>
              <div className="task-card-header">
                <span className="task-time">{formatTaskTime(task.schedule_time)}</span>
                {task.is_completed === 1 ? (
                  <span className="status-badge completed">Completed</span>
                ) : (
                  <span className="status-badge pending">Scheduled</span>
                )}
              </div>
              <div className="task-title">{task.title}</div>
              {task.description && <div className="task-desc">{task.description}</div>}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
