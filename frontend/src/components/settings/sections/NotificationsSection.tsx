import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE } from '../../../config';
import { subscribeUserToPush, getNotificationPermissionStatus } from '../../../utils/push';
import { isIOS, isStandalone } from '../../../utils/platform';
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

  // Quiet hours and schedule settings
  const [quietStart, setQuietStart] = useState('22:00');
  const [quietEnd, setQuietEnd] = useState('08:00');
  const [maxPerDay, setMaxPerDay] = useState(3);
  const [checkinDeadline, setCheckinDeadline] = useState('23:59');
  const [testingPush, setTestingPush] = useState(false);

  const fetchNotificationSettings = useCallback(async () => {
    try {
      const numericUserId = parseInt(userId, 10) || 12345;
      const res = await fetch(`${API_BASE}/api/settings/notifications?user_id=${numericUserId}`);
      if (res.ok) {
        const data = await res.json();
        if (data.quiet_start) setQuietStart(data.quiet_start);
        if (data.quiet_end) setQuietEnd(data.quiet_end);
        if (data.max_per_day) setMaxPerDay(data.max_per_day);
        if (data.checkin_deadline) setCheckinDeadline(data.checkin_deadline);
      }
    } catch {
      // ignore
    }
  }, [userId]);

  const saveNotificationSettings = async (updates: Record<string, unknown>) => {
    try {
      const numericUserId = parseInt(userId, 10) || 12345;
      const payload = {
        user_id: numericUserId,
        quiet_start: quietStart,
        quiet_end: quietEnd,
        max_per_day: maxPerDay,
        checkin_deadline: checkinDeadline,
        push_enabled: pushEnabled,
        ...updates,
      };
      await fetch(`${API_BASE}/api/settings/notifications`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      onNotify?.({ title: 'Settings Saved', desc: 'Notification schedule updated.', type: 'success' });
    } catch {
      onNotify?.({ title: 'Error', desc: 'Could not save notification schedule.', type: 'error' });
    }
  };

  const handleSendTestPush = async () => {
    setTestingPush(true);
    try {
      const numericUserId = parseInt(userId, 10) || 12345;
      const res = await fetch(`${API_BASE}/api/tasks/test-push?user_id=${numericUserId}`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        onNotify?.({
          title: 'Test Push Sent',
          desc: `Reached ${data.devices_reached || 0} device(s).`,
          type: 'success',
        });
      } else {
        onNotify?.({ title: 'Test Failed', desc: 'Server returned error sending test push.', type: 'error' });
      }
    } catch {
      onNotify?.({ title: 'Error', desc: 'Could not send test push.', type: 'error' });
    } finally {
      setTestingPush(false);
    }
  };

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
    void fetchNotificationSettings();
    void fetchScheduledTasks();
  }, [fetchNotificationSettings, fetchScheduledTasks]);

  const handleTogglePush = async (enable: boolean) => {
    if (!enable) {
      setPushEnabled(false);
      void saveNotificationSettings({ push_enabled: false });
      onNotify?.({ title: 'Notifications Disabled', desc: 'Push notifications turned off.', type: 'info' });
      return;
    }

    setLoading(true);
    try {
      const success = await subscribeUserToPush(userId);
      if (success) {
        setPushEnabled(true);
        setPermissionStatus('granted');
        void saveNotificationSettings({ push_enabled: true });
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
      <p className="settings-section-subtitle">Push reminders, quiet hours, and check-in schedule.</p>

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

      {/* Permission Chip & Test Push */}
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
        <button
          className="btn-secondary btn--sm"
          onClick={handleSendTestPush}
          disabled={testingPush}
        >
          {testingPush ? 'Sending...' : 'Send Test Notification'}
        </button>
      </div>

      {/* Quiet Hours Controls */}
      <div className="settings-field-row">
        <div className="settings-field-text">
          <label className="settings-field-label">Quiet Hours</label>
          <span className="settings-field-desc">Suppress non-critical notifications during sleep.</span>
        </div>
        <div className="settings-field-control" style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
          <input
            type="time"
            value={quietStart}
            onChange={(e) => {
              setQuietStart(e.target.value);
              void saveNotificationSettings({ quiet_start: e.target.value });
            }}
            className="settings-input"
            aria-label="Quiet hours start"
          />
          <span className="text-muted text-xs">to</span>
          <input
            type="time"
            value={quietEnd}
            onChange={(e) => {
              setQuietEnd(e.target.value);
              void saveNotificationSettings({ quiet_end: e.target.value });
            }}
            className="settings-input"
            aria-label="Quiet hours end"
          />
        </div>
      </div>

      {/* Max Proactive Per Day */}
      <div className="settings-field-row">
        <div className="settings-field-text">
          <label className="settings-field-label">Max Proactive Notifications Per Day</label>
          <span className="settings-field-desc">Maximum automated check-in and habit nudges per day (1-10).</span>
        </div>
        <div className="settings-field-control">
          <input
            type="number"
            min={1}
            max={10}
            value={maxPerDay}
            onChange={(e) => {
              const val = Math.max(1, Math.min(10, parseInt(e.target.value, 10) || 1));
              setMaxPerDay(val);
              void saveNotificationSettings({ max_per_day: val });
            }}
            className="settings-input"
            style={{ width: '70px' }}
            aria-label="Max proactive notifications per day"
          />
        </div>
      </div>

      {/* Daily Check-in Hard Deadline */}
      <div className="settings-field-row">
        <div className="settings-field-text">
          <label className="settings-field-label">Daily Close-out Deadline</label>
          <span className="settings-field-desc">Time when final day review prompt is issued.</span>
        </div>
        <div className="settings-field-control">
          <input
            type="time"
            value={checkinDeadline}
            onChange={(e) => {
              setCheckinDeadline(e.target.value);
              void saveNotificationSettings({ checkin_deadline: e.target.value });
            }}
            className="settings-input"
            aria-label="Daily close-out deadline"
          />
        </div>
      </div>

      {/* iOS Callout */}
      {isIOS() && !isStandalone() && (
        <p className="settings-callout">
          On iPhone, notifications only work once Mentor is installed. Tap Share, then
          “Add to Home Screen”, open it from there, and enable notifications again.
        </p>
      )}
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
