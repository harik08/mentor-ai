import type { ChatSession } from '../types';

export type DateGroupLabel = 'Today' | 'Yesterday' | 'Previous 7 Days' | 'Previous 30 Days' | string;

export interface SessionGroup {
  label: DateGroupLabel;
  sessions: ChatSession[];
}

export function groupSessionsByDate(sessions: ChatSession[], now: Date = new Date()): SessionGroup[] {
  const groups: Record<string, ChatSession[]> = {
    'Today': [],
    'Yesterday': [],
    'Previous 7 Days': [],
    'Previous 30 Days': [],
  };
  const monthGroups: Record<string, ChatSession[]> = {};

  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const yesterdayStart = todayStart - 86400000;
  const sevenDaysStart = todayStart - 6 * 86400000;
  const thirtyDaysStart = todayStart - 29 * 86400000;

  for (const session of sessions) {
    if (session.session_hash.startsWith('main_chat_')) continue;

    const dateStr = session.updated_at || session.created_at;
    let sessionTime = 0;
    if (dateStr) {
      const normalized = dateStr.includes('T') ? dateStr : dateStr.replace(' ', 'T') + 'Z';
      sessionTime = new Date(normalized).getTime();
    }
    if (isNaN(sessionTime) || sessionTime === 0) {
      groups['Today'].push(session);
      continue;
    }

    if (sessionTime >= todayStart) {
      groups['Today'].push(session);
    } else if (sessionTime >= yesterdayStart) {
      groups['Yesterday'].push(session);
    } else if (sessionTime >= sevenDaysStart) {
      groups['Previous 7 Days'].push(session);
    } else if (sessionTime >= thirtyDaysStart) {
      groups['Previous 30 Days'].push(session);
    } else {
      const sessionDate = new Date(sessionTime);
      const monthYear = sessionDate.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
      if (!monthGroups[monthYear]) {
        monthGroups[monthYear] = [];
      }
      monthGroups[monthYear].push(session);
    }
  }

  const result: SessionGroup[] = [];

  ['Today', 'Yesterday', 'Previous 7 Days', 'Previous 30 Days'].forEach((label) => {
    if (groups[label].length > 0) {
      result.push({ label, sessions: groups[label] });
    }
  });

  Object.entries(monthGroups).forEach(([label, groupSessions]) => {
    if (groupSessions.length > 0) {
      result.push({ label, sessions: groupSessions });
    }
  });

  return result;
}
