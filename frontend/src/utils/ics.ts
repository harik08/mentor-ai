/** A calendar event the phone can add, so reminders ring even when the laptop is off. */
export interface ReminderEvent {
  title: string;
  /** India time, "YYYY-MM-DD HH:MM[:SS]". */
  schedule_time: string;
  description?: string;
  /** "minute hour day month weekday"; daily and weekly patterns repeat. */
  cron_expression?: string;
}

const DAYS = ['SU', 'MO', 'TU', 'WE', 'TH', 'FR', 'SA'];
const NAMES = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];

const escapeText = (value: string) => value.replace(/\\/g, '\\\\').replace(/\n/g, '\\n').replace(/[,;]/g, '\\$&');

function dayCode(value: string): string | undefined {
  const index = /^\d$/.test(value) ? Number(value) % 7 : NAMES.indexOf(value.slice(0, 3).toLowerCase());
  return DAYS[index];
}

export function repeatRule(cron?: string): string | null {
  const parts = (cron || '').trim().split(/\s+/);
  if (parts.length !== 5 || parts[2] !== '*' || parts[3] !== '*') return null;
  const weekdays = parts[4];
  if (weekdays === '*') return 'FREQ=DAILY';
  const codes: string[] = [];
  for (const piece of weekdays.split(',')) {
    const [from, to] = piece.split('-').map(dayCode);
    if (!from) return null;
    if (!piece.includes('-')) codes.push(from);
    else if (to) {
      for (let i = DAYS.indexOf(from); ; i = (i + 1) % 7) {
        codes.push(DAYS[i]);
        if (DAYS[i] === to) break;
      }
    } else return null;
  }
  return `FREQ=WEEKLY;BYDAY=${codes.join(',')}`;
}

export function buildReminderIcs(event: ReminderEvent, now = new Date()): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(event.schedule_time);
  if (!match) throw new Error('This reminder has no clear date and time.');
  const [, year, month, day, hour, minute] = match;
  const rule = repeatRule(event.cron_expression);
  const stamp = now.toISOString().replace(/[-:]/g, '').replace(/\.\d+/, '');
  return [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Mentor AI//EN',
    'BEGIN:VTIMEZONE', 'TZID:Asia/Kolkata',
    'BEGIN:STANDARD', 'DTSTART:19700101T000000', 'TZOFFSETFROM:+0530', 'TZOFFSETTO:+0530', 'END:STANDARD',
    'END:VTIMEZONE',
    'BEGIN:VEVENT', `UID:${stamp}-${Math.random().toString(36).slice(2)}@mentor-ai`, `DTSTAMP:${stamp}`,
    `DTSTART;TZID=Asia/Kolkata:${year}${month}${day}T${hour}${minute}00`, 'DURATION:PT15M',
    ...(rule ? [`RRULE:${rule}`] : []),
    `SUMMARY:${escapeText(event.title)}`,
    ...(event.description ? [`DESCRIPTION:${escapeText(event.description)}`] : []),
    'BEGIN:VALARM', 'ACTION:DISPLAY', `DESCRIPTION:${escapeText(event.title)}`, 'TRIGGER:PT0M', 'END:VALARM',
    'END:VEVENT', 'END:VCALENDAR', '',
  ].join('\r\n');
}

export function downloadReminder(event: ReminderEvent): void {
  const url = URL.createObjectURL(new Blob([buildReminderIcs(event)], { type: 'text/calendar' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `${event.title.replace(/[^\w]+/g, '-').slice(0, 40) || 'reminder'}.ics`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
