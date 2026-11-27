/** Response shapes of /api/game (see docs/GAME_DESIGN.md). */

export type StatKey = 'str' | 'vit' | 'int' | 'wil' | 'wlt' | 'cha';

export interface GameStat {
  key: StatKey | string;
  name: string;
  level: number;
  xp: number;
  xp_into_level: number;
  xp_to_next: number;
}

export interface PenaltyZone {
  active: boolean;
  since: string | null;
  recovery_progress: number;
  recovery_goal: number;
}

export interface GameToday {
  day: string;
  xp_gained: number;
  hp_change: number;
  quests_due: number;
  quests_done: number;
  daily_clear: boolean;
}

export interface PendingLevelUp {
  level: number;
  rank: string;
  at: string;
}

export interface GameTitle {
  key: string;
  name: string;
  earned_at: string;
}

export interface GameStatus {
  awakened_on: string;
  level: number;
  rank: string;
  total_xp: number;
  xp_into_level: number;
  xp_to_next: number;
  hp: number;
  max_hp: number;
  penalty_zone: PenaltyZone;
  stats: GameStat[];
  today: GameToday;
  pending_level_ups: PendingLevelUp[];
  new_titles: GameTitle[];
  titles: GameTitle[];
  mentor_game_voice: boolean;
}

export type QuestStatus = 'pending' | 'done' | 'skipped' | 'missed' | 'unknown';

export interface DailyQuest {
  instance_id: number;
  commitment_id: number;
  title: string;
  kind: 'habit' | 'task' | 'directive' | string;
  stat: StatKey | string;
  xp_reward: number;
  hp_penalty: number;
  xp_penalty: number;
  status: QuestStatus;
  due_time: string | null;
  streak: number;
}

export interface BossQuest {
  goal_id: number;
  title: string;
  stat: StatKey | string;
  progress: number;
  due_date: string | null;
  xp_reward: number;
}

export interface WeeklyBoss {
  week: string;
  done: number;
  due: number;
  target_pct: number;
  xp_reward: number;
  defeated: boolean;
}

/** Shape of the recovery quest is not fixed by the spec; all fields optional. */
export interface RecoveryQuest {
  progress?: number;
  goal?: number;
  xp_reward?: number;
  title?: string;
}

export interface GameQuests {
  day: string;
  daily: DailyQuest[];
  bosses: BossQuest[];
  weekly_boss: WeeklyBoss | null;
  recovery_quest: RecoveryQuest | null;
}

export interface LedgerEntry {
  id: number;
  at: string;
  game_day: string;
  reason: string;
  source_type: string;
  stat: string | null;
  xp_delta: number;
  hp_delta: number;
}

export interface Breakdown {
  id: number;
  game_day: string;
  source: 'user' | 'mentor';
  intensity: number;
  note: string;
  status: 'active' | 'dismissed';
  created_at: string;
}

export interface BreakdownResult {
  breakdown: Breakdown;
  status: GameStatus;
}

export interface SideQuest {
  id: number;
  title: string;
  stat: StatKey | string;
  xp: number;
  status: string;
  created_at: string;
}
