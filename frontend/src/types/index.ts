// Shared TypeScript interfaces for the Mentor AI frontend

export interface ChatSession {
  id: number;
  session_hash: string;
  user_id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ActionBridgeProposal {
  core_desire: string;
  suggested_goal_title: string;
  status: 'pending' | 'added' | 'declined';
  category?: string;
  auto_executed?: boolean;
  timeline?: string;
  execution_error?: string;
}

export interface TaskProposal {
  commitment_id?: number;
  task_id?: number;
  title: string;
  schedule_time: string;
  description: string;
  cron_expression?: string;
  auto_executed?: boolean;
  execution_error?: string;
  actions?: string[];
}

export interface ResearchPlan {
  title: string;
  summary: string;
  sub_queries: string[];
}

export interface Message {
  created_at?: string;
  archived?: boolean;
  turn_id?: string;
  id?: number;
  role: 'user' | 'ai';
  content: string;
  thought?: string;
  task_proposal?: TaskProposal;
  task_status?: 'pending' | 'scheduled' | 'declined' | 'pending_checkin' | 'responded' | 'calendar';
  action_bridge?: ActionBridgeProposal;
  research_plan?: ResearchPlan;
  research_query?: string;
  is_proactive?: boolean;
  message_kind?: 'chat' | 'proactive';
  proactive_type?: string;
}

export interface MemoryItem {
  id: number;
  content: string;
  confidence: number;
  memory_type: string;
  source_kind?: 'owner' | 'derived' | 'legacy';
  source_message_ids?: number[];
  source_session_hash?: string;
  updated_at?: string;
}

export interface MemoryState {
  stable: MemoryItem[];
  dynamic: MemoryItem[];
  pattern: MemoryItem[];
}

export interface StreamState {
  turn_id?: string;
  phase: 'thinking' | 'streaming';
  thought: string;
  rawContent: string;
  displayedContent: string;
  charIndex: number;
  isNetworkDone?: boolean;
  task_proposal?: TaskProposal;
  action_bridge?: ActionBridgeProposal;
  research_plan?: ResearchPlan;
  research_query?: string;
}

export interface CognitiveProfileData {
  mindset: string;
  capabilities: { strengths: string[]; emerging_skills: string[]; friction_points: string[] };
  cognitive_style: { abstraction_level: number; problem_solving_style: string; motivation_profile: string };
  coaching_strategy: string;
  probing_questions: string[];
  life_balance?: Record<string, number>;
  last_updated: string;
}

export interface ReflectionData {
  id: number;
  key_insights: string;
  mindset_analysis: string;
  coaching_playbook: string;
  created_at: string;
}

export type GoalStatus = 'active' | 'paused' | 'completed' | 'archived';

export interface GoalHabit {
  id: number;
  title: string;
  kind: string;
  is_active: boolean | number;
}

export interface GoalData {
  id: number;
  title: string;
  category: string;
  status: GoalStatus;
  due_date: string;
  progress: number;
  checklist: { text: string; done: boolean }[];
  created_at: string;
  why?: string;
  source?: 'user' | 'mentor' | string;
  paused_at?: string | null;
  habits?: GoalHabit[];
}

export type Goal = GoalData;

export type SuggestionKind = 'goal' | 'habit' | 'task';
export type SuggestionStatus = 'pending' | 'accepted' | 'dismissed' | 'snoozed';

export interface Suggestion {
  id: number;
  kind: SuggestionKind;
  title: string;
  why: string;
  category: string;
  due_date: string;
  time_of_day: string;
  goal_id: number | null;
  goal_title: string;
  status: SuggestionStatus;
  source_quote: string;
  created_at: string;
  result_id: number | null;
  result_type: 'goal' | 'commitment' | null;
}

export interface SuggestionEdits {
  title?: string;
  kind?: SuggestionKind;
  category?: string;
  due_date?: string;
  time_of_day?: string;
  goal_id?: number | null;
  why?: string;
}

export interface VoiceInfo {
  ShortName: string;
  FriendlyName: string;
  Locale: string;
}

export interface MentorDirective {
  id: number;
  user_id: number;
  directive: string;
  status: 'assigned' | 'verified' | 'failed';
  assigned_date: string;
  verification_notes?: string;
}

export interface MentorStatus {
  user_id: number;
  protocol: 'enforcement' | 'standard' | 'recovery';
  compliance_score: number;
  directives: MentorDirective[];
}

export interface BriefingAction {
  title: string;
  category: string;
  rationale: string;
}

export interface DailyBriefing {
  briefing_date: string;
  progress_summary: string;
  direction_note: string;
  suggested_actions: BriefingAction[];
  message: string;
}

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
  goal_title: string;
  note: string;
  skip_reason: string;
  completed_at?: string;
  notified_at?: string;
  reminder_count: number;
}

export interface DayView {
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

export interface SkipIntentPayload {
  instance_id: number;
  commitment_id: number;
  title: string;
  current_streak: number;
  skips_last_30d: number;
  prompt: string;
  warning: string;
  reason_required: boolean;
  options: string[];
}


