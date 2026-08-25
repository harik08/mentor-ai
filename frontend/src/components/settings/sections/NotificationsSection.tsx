import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE } from '../../../config';
import { subscribeUserToPush, getNotificationPermissionStatus } from '../../../utils/push';
import { Field } from '../../ui/Field';
import { Switch } from '../../ui/Switch';

export interface NotificationsSectionProps {
  userId: string;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

interface ScheduledTask {
  id: string;
  title: string;
  schedule_time: string;
  cron_expression?: string;
  status: string;
}

export const NotificationsSection: React.FC<NotificationsSectionProps> = ({
  userId,
  onNotify,
}) => {
  const [permissionStatus, setPermissionStatus] = useState<string>(() => getNotificationPermissionStatus());
  const [pushEnabled, setPushEnabled] = useState<boolean>(() => getNotificationPermissionStatus() === 'granted');
  const [loading, setLoading] = useState(false);
  const [scheduledTasks, setScheduledTasks] = useState<ScheduledTask[]>([]);
  const [loadingTasks, setLoadingTasks] = useState(false);

  const fetchScheduledTasks = useCallback(async () => {
    setLoadingTasks(true);
    try {
      const res = await fetch(`${API_BASE}/api/tasks/?user_id=${userId}`);
      if (res.ok) {
        const data = await res.json();
        setScheduledTasks(Array.isArray(data) ? data : data.tasks || []);
      }
    } catch {
      // ignore
    } finally {
      setLoadingTasks(false);
    }
  }, [userId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    fetchScheduledTasks();
  }, [fetchScheduledTasks]);

  const handleTogglePush = async (enable: boolean) => {
    if (!enable) {
      setPushEnabled(false);
      onNotify?.({ title: 'Notifications Disabled', desc: 'Push notifications turned off.', type: 'info' });
      return;
    }

    setLoading(true);
    try {
      const success = await subscribeUserToPush(userId);
      if (success) {
        setPushEnabled(true);
        setPermissionStatus('granted');
        onNotify?.({ title: 'Push Enabled', desc: 'You will receive proactive check-ins & reminders.', type: 'success' });
      } else {
        setPushEnabled(false);
        onNotify?.({ title: 'Permission Denied', desc: 'Please grant notification permissions in browser settings.', type: 'error' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Could not configure web push.', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Notifications & Reminders</h3>

      {/* Push Switch */}
      <Field
        label="Web Push Notifications"
        description="Receive background habit reminders, check-in prompts, and morning briefings."
      >
        <div className="push-switch-wrapper">
          <Switch
            checked={pushEnabled}
            onChange={handleTogglePush}
            disabled={loading}
            aria-label="Toggle web push notifications"
          />
        </div>
      </Field>

      {/* Permission Chip */}
      <div className="notification-status-row">
        <span className="text-muted text-xs">Permission status:</span>
        <span className={`permission-badge permission-badge--${permissionStatus}`}>
          {permissionStatus}
        </span>
        <button
          className="btn-secondary btn--sm"
          onClick={() => handleTogglePush(true)}
          disabled={loading}
        >
          Re-sync Push
        </button>
      </div>

      {/* iOS Callout */}
      <div className="settings-callout-box">
        <div className="callout-title">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="16" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12.01" y2="8" />
          </svg>
          <span>iOS / Safari Push Setup</span>
        </div>
        <p className="callout-text">
          On iPhone or iPad, tap <strong>Share</strong> → <strong>Add to Home Screen</strong> first to enable web push notifications.
        </p>
      </div>

      {/* Scheduled Tasks List */}
      <div className="scheduled-checkins-block">
        <div className="memory-category-header">
          <h4 className="memory-category-title">Active Scheduled Check-ins</h4>
          <button className="btn-secondary btn--sm" onClick={fetchScheduledTasks} disabled={loadingTasks}>
            Refresh
          </button>
        </div>

        {loadingTasks ? (
          <p className="text-muted text-xs">Loading scheduled tasks...</p>
        ) : scheduledTasks.length === 0 ? (
          <p className="memory-empty-text">No active scheduled check-ins or habits.</p>
        ) : (
          <div className="scheduled-tasks-list">
            {scheduledTasks.map((task) => (
              <div key={task.id} className="scheduled-task-row">
                <div className="scheduled-task-info">
                  <span className="scheduled-task-title">{task.title}</span>
                  <span className="scheduled-task-time">
                    {task.cron_expression ? `Habit (${task.cron_expression})` : new Date(task.schedule_time).toLocaleString()}
                  </span>
                </div>
                <span className="permission-badge permission-badge--granted">
                  {task.status || 'scheduled'}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
