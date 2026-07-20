import React, { useEffect, useState } from 'react';
import { API_BASE } from '../config';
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

  useEffect(() => {
    fetch(`${API_BASE}/api/tasks/`)
      .then(res => res.json())
      .then(data => {
        setTasks(data.tasks || []);
        setLoading(false);
      })
      .catch(err => {
        console.error("Error fetching tasks", err);
        setLoading(false);
      });
  }, []);

  if (loading) return <div className="calendar-loading">Loading Calendar...</div>;

  return (
    <div className="calendar-container">
      <h2>Scheduled Mentor Check-ins</h2>
      <div className="task-list">
        {tasks.length === 0 ? (
          <p className="no-tasks">No upcoming check-ins scheduled. The AI will schedule them automatically based on your commitments.</p>
        ) : (
          tasks.map(task => (
            <div key={task.id} className={`task-card ${task.is_completed ? 'completed' : ''}`}>
              <div className="task-time">{new Date(task.schedule_time).toLocaleString()}</div>
              <div className="task-title">{task.title}</div>
              {task.description && <div className="task-desc">{task.description}</div>}
              {task.is_completed === 1 && <span className="status-badge">Completed</span>}
              {task.is_completed === 0 && <span className="status-badge pending">Pending Check-in</span>}
            </div>
          ))
        )}
      </div>
    </div>
  );
};
