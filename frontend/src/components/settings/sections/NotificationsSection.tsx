import { privateFetch } from '../../../utils/apiClient';
import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE } from '../../../config';
import { subscribeUserToPush, getNotificationPermissionStatus } from '../../../utils/push';
import { isIOS, isStandalone } from '../../../utils/platform';
import { SectionHeader, EmptyState } from '../SectionHeader';
import { formatDisplayDate } from '../formatDisplayDate';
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

const PERMISSION_HINTS: Record<string, string> = {
  granted: 'Allowed on this device. Reminders can reach you.',
  denied: 'Blocked in your browser. Allow notifications for this site in browser settings, then tap Re-sync Push.',
  default: 'Not asked yet. Turn on web push above and your browser will ask.',
  unsupported: 'This browser cannot receive web push.',
};

const taskStatusTone = (status: string) => {
  const value = (status || 'scheduled').toLowerCase();
  if (['completed', 'sent', 'done', 'delivered'].includes(value)) return 'granted';
  if (['failed', 'error', 'missed', 'cancelled', 'canceled'].includes(value)) return 'denied';
  return 'scheduled';
};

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
  const [proactivePaused, setProactivePaused] = useState(false);
  const [testingPush, setTestingPush] = useState(false);

  const fetchNotificationSettings = useCallback(async () => {
    try {
      const numericUserId = parseInt(userId, 10) || 12345;
      const res = await privateFetch(`${API_BASE}/api/settings/notifications?user_id=${numericUserId}`);
      if (res.ok) {
        const data = await res.json();
        if (data.quiet_start) setQuietStart(data.quiet_start);
        if (data.quiet_end) setQuietEnd(data.quiet_end);
        setProactivePaused(Boolean(data.proactive_paused));
        setPushEnabled(Boolean(data.push_enabled) && getNotificationPermissionStatus() === 'granted');
      }
    } catch {
      // ignore
    }
  }, [userId]);

  const saveNotificationSettings = async (updates: Record<string, unknown>) => {
    try {
      const numericUserId = parseInt(userId, 10) || 12345;
      const payload = { user_id: numericUserId, ...updates };
      const res = await privateFetch(`${API_BASE}/api/settings/notifications`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) throw new Error('Save failed');
      onNotify?.({ title: 'Settings Saved', desc: 'Notification preferences updated.', type: 'success' });
      return true;
    } catch {
      onNotify?.({ title: 'Error', desc: 'Could not save notification preferences.', type: 'error' });
      setQuietStart(quietStart);
      setQuietEnd(quietEnd);
      setPushEnabled(pushEnabled);
      setProactivePaused(proactivePaused);
      await fetchNotificationSettings();
      return false;
    }
  };

  const handleSendTestPush = async () => {
    setTestingPush(true);
    try {
      const numericUserId = parseInt(userId, 10) || 12345;
      const res = await privateFetch(`${API_BASE}/api/tasks/test-push?user_id=${numericUserId}`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        const devices = Number(data.devices_reached) || 0;
        onNotify?.({
          title: devices > 0 ? 'Test Push Sent' : 'No Push Sent',
          desc: devices > 0 ? `Notification sent to ${devices} device(s).` : 'No device accepted the notification. Check your notification settings and browser permissions.',
          type: devices > 0 ? 'success' : 'info',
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
      const res = await privateFetch(`${API_BASE}/api/tasks/?user_id=${userId}`);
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
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loads server data when the view opens
    void fetchNotificationSettings();
    void fetchScheduledTasks();
  }, [fetchNotificationSettings, fetchScheduledTasks]);

  const handleTogglePush = async (enable: boolean) => {
    if (!enable) {
      setPushEnabled(false);
      await saveNotificationSettings({ push_enabled: false });
      return;
    }

    setLoading(true);
    try {
      const success = await subscribeUserToPush(userId);
      if (success) {
        setPushEnabled(true);
        setPermissionStatus('granted');
        await saveNotificationSettings({ push_enabled: true });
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
      <SectionHeader title="Notifications &amp; Reminders" description="Reminders you asked for. Your mentor never messages you on its own." />

      {/* Push Switch */}
      <Field
        label="Web Push Notifications"
        description="Receive the reminders you saved in the app."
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
      <div className="notification-status-card">
        <div className="notification-status-row">
          <span className="notification-status-label">Permission status:</span>
          <span className={`permission-badge permission-badge--${permissionStatus}`}>
            {permissionStatus}
          </span>
        </div>
        <p className="notification-status-hint">{PERMISSION_HINTS[permissionStatus] ?? PERMISSION_HINTS.default}</p>
        <div className="notification-actions">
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
      </div>

      {/* Quiet Hours Controls */}
      <div className="settings-field-row">
        <div className="settings-field-text">
          <label className="settings-field-label">Quiet Hours</label>
          <span className="settings-field-desc">Quiet hours use India time. Due one-time reminders wait until quiet hours end.</span>
        </div>
        <div className="settings-field-control settings-time-range">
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
          <span className="settings-time-sep">to</span>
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
          <h4 className="memory-category-title">Reminders saved in the app</h4>
          <button className="btn-secondary btn--sm" onClick={fetchScheduledTasks} disabled={loadingTasks}>
            Refresh
          </button>
        </div>

        {loadingTasks ? (
          <p className="settings-loading"><span className="settings-spinner" aria-hidden="true" />Loading scheduled tasks...</p>
        ) : scheduledTasks.length === 0 ? (
          <EmptyState>No reminders saved in the app.</EmptyState>
        ) : (
          <div className="scheduled-tasks-list">
            {scheduledTasks.map((task) => (
              <div key={task.id} className="scheduled-task-row">
                <div className="scheduled-task-info">
                  <span className="scheduled-task-title">{task.title}</span>
                  <span className="scheduled-task-time">
                    {task.cron_expression ? `Habit (${task.cron_expression})` : formatDisplayDate(task.schedule_time)}
                  </span>
                </div>
                <span className={`permission-badge permission-badge--${taskStatusTone(task.status)}`}>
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
