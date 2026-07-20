import React, { useState, useEffect, useRef, useCallback } from 'react';
import { subscribeUserToPush } from './utils/push';
import { CalendarView } from './components/Calendar';
import { API_BASE } from './config';

// Interfaces for our state
interface ChatSession {
  id: number;
  session_hash: string;
  user_id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

interface Message {
  role: 'user' | 'ai';
  content: string;
  thought?: string; // Optional thought process parsed from stream
  task_proposal?: {
    title: string;
    schedule_time: string;
    description: string;
  };
  task_status?: 'pending' | 'scheduled' | 'declined';
}

interface MemoryItem {
  id: number;
  content: string;
  confidence: number;
  memory_type: string;
}

interface MemoryState {
  stable: MemoryItem[];
  dynamic: MemoryItem[];
  pattern: MemoryItem[];
}



// Simple, robust inline-code / block-code Markdown parsing
const renderInline = (text: string) => {
  const inlineRegex = /(\*\*\*.*?\*\*\*|\*\*.*?\*\*|\*.*?\*|`.*?`)/g;
  const parts = text.split(inlineRegex);
  return parts.map((part, idx) => {
    if (part.startsWith('***') && part.endsWith('***')) {
      return <strong key={idx}><em>{part.slice(3, -3)}</em></strong>;
    }
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('*') && part.endsWith('*')) {
      return <em key={idx}>{part.slice(1, -1)}</em>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={idx} className="inline-code">{part.slice(1, -1)}</code>;
    }
    return part;
  });
};

const parseMarkdown = (text: string) => {
  if (!text) return null;
  const parts = text.split(/(```[\s\S]*?```)/g);
  
  return parts.map((part, index) => {
    // Code Blocks
    if (part.startsWith('```') && part.endsWith('```')) {
      const codeLines = part.slice(3, -3).trim().split('\n');
      let lang = 'code';
      let code = codeLines.join('\n');
      
      if (codeLines[0] && !codeLines[0].includes(' ') && codeLines[0].length < 15) {
        lang = codeLines[0];
        code = codeLines.slice(1).join('\n');
      }
      return (
        <pre key={index} className="code-block">
          <div className="code-header">{lang}</div>
          <code>{code}</code>
        </pre>
      );
    }

    // Paragraphs & Inline parsing
    const lines = part.split('\n');
    return (
      <div key={index} className="text-paragraph">
        {lines.map((line, lIdx) => {
          if (line.trim().startsWith('- ')) {
            return <li key={lIdx}>{renderInline(line.trim().substring(2))}</li>;
          }
          if (line.trim().startsWith('* ')) {
            return <li key={lIdx}>{renderInline(line.trim().substring(2))}</li>;
          }
          if (!line.trim()) return <div key={lIdx} style={{ height: '8px' }} />;
          return <p key={lIdx}>{renderInline(line)}</p>;
        })}
      </div>
    );
  });
};

class AudioQueuePlayer {
  private queue: string[] = [];
  private activeAudio: HTMLAudioElement | null = null;
  private isPlaying = false;
  private onEndedCallback: (() => void) | null = null;

  constructor(onEnded?: () => void) {
    this.onEndedCallback = onEnded || null;
  }

  public queueAudioBlob(blob: Blob) {
    const url = URL.createObjectURL(blob);
    this.queue.push(url);
    if (!this.isPlaying) {
      this.playNext();
    }
  }

  private playNext() {
    if (this.queue.length === 0) {
      this.isPlaying = false;
      if (this.onEndedCallback) {
        this.onEndedCallback();
      }
      return;
    }
    this.isPlaying = true;
    const url = this.queue.shift()!;
    this.activeAudio = new Audio(url);
    
    this.activeAudio.onended = () => {
      URL.revokeObjectURL(url);
      this.playNext();
    };
    
    this.activeAudio.onerror = () => {
      URL.revokeObjectURL(url);
      this.playNext();
    };
    
    this.activeAudio.play().catch((err) => {
      console.error("Audio playback error:", err);
      URL.revokeObjectURL(url);
      this.playNext();
    });
  }

  public stop() {
    if (this.activeAudio) {
      this.activeAudio.pause();
      this.activeAudio = null;
    }
    this.queue.forEach((url) => URL.revokeObjectURL(url));
    this.queue = [];
    this.isPlaying = false;
    if (this.onEndedCallback) {
      this.onEndedCallback();
    }
  }
}

const filterTextForTTS = (text: string): string => {
  if (!text) return '';
  // 1. Remove code blocks completely
  let filtered = text.replace(/```[\s\S]*?```/g, ' [Code Block] ');
  // 2. Remove inline code formatting
  filtered = filtered.replace(/`([^`]+)`/g, '$1');
  // 3. Remove markdown headers, bold, italics, bullets, list formatting
  filtered = filtered.replace(/[#*_\-|>~]/g, ' ');
  // 4. Clean extra spacing
  filtered = filtered.replace(/\s+/g, ' ').trim();
  return filtered;
};

const detectSentences = (text: string, isDone: boolean) => {
  const sentences: string[] = [];
  let remaining = text;
  
  const sentenceRegex = /^.*?[.!?](?=\s|$)/;
  
  while (remaining) {
    const match = remaining.match(sentenceRegex);
    if (match) {
      const sentence = match[0];
      sentences.push(sentence.trim());
      remaining = remaining.substring(sentence.length);
    } else {
      break;
    }
  }
  
  if (isDone && remaining.trim()) {
    sentences.push(remaining.trim());
    remaining = "";
  }
  
  return { sentences, remaining };
};

// Memoized Message Item Component
interface MessageItemProps {
  msg: Message;
  index: number;
  currentSessionHash: string;
  rating?: 'thumbs_up' | 'thumbs_down';
  isThoughtOpen: boolean;
  onToggleThought: (index: number) => void;
  onFeedback: (msgIndex: number, rating: 'thumbs_up' | 'thumbs_down') => void;
  isSpeaking: boolean;
  onSpeakToggle: (index: number, content: string) => void;
  onApproveTask: (index: number) => void;
  onDeclineTask: (index: number) => void;
}

const MessageItem = React.memo(function MessageItem({
  msg,
  index,
  currentSessionHash,
  rating,
  isThoughtOpen,
  onToggleThought,
  onFeedback,
  isSpeaking,
  onSpeakToggle,
  onApproveTask,
  onDeclineTask
}: MessageItemProps) {
  return (
    <div className={`message-row ${msg.role}`}>
      <div className="message-bubble">
        {msg.role === 'ai' && msg.thought && (
          <div className="thought-log-container">
            <div 
              className="thought-log-header" 
              onClick={() => onToggleThought(index)}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z"/>
                <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z"/>
              </svg>
              Internal Monologue
              <span className={`thought-log-arrow ${isThoughtOpen ? 'open' : ''}`}>
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                  <path d="m6 9 6 6 6-6"/>
                </svg>
              </span>
            </div>
            {isThoughtOpen && (
              <div className="thought-log-body">
                {msg.thought}
              </div>
            )}
          </div>
        )}
        
        {msg.role === 'ai' && msg.task_proposal && msg.task_status === 'pending' && (
          <div className="task-proposal-card">
            <div className="task-proposal-header">
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
                <line x1="16" y1="2" x2="16" y2="6"></line>
                <line x1="8" y1="2" x2="8" y2="6"></line>
                <line x1="3" y1="10" x2="21" y2="10"></line>
              </svg>
              <span>Schedule Reminder?</span>
            </div>
            <div className="task-proposal-body">
              <strong>{msg.task_proposal.title}</strong>
              <div className="task-proposal-time">
                {new Date(msg.task_proposal.schedule_time).toLocaleString()}
              </div>
            </div>
            <div className="task-proposal-actions">
              <button className="btn-approve" onClick={() => onApproveTask(index)}>Approve</button>
              <button className="btn-decline" onClick={() => onDeclineTask(index)}>Decline</button>
            </div>
          </div>
        )}
        
        {msg.role === 'ai' && msg.task_status === 'scheduled' && (
          <div className="task-proposal-card scheduled-status">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#4ade80" strokeWidth="3">
              <polyline points="20 6 9 17 4 12"></polyline>
            </svg>
            <span>Reminder Scheduled for {new Date(msg.task_proposal!.schedule_time).toLocaleString()}</span>
          </div>
        )}

        {parseMarkdown(msg.content)}
        {/* Speaker & Thumbs Up / Thumbs Down Feedback */}
        {msg.role === 'ai' && (
          <div className="feedback-row">
            <button
              className={`feedback-btn speak ${isSpeaking ? 'active-speech' : ''}`}
              onClick={() => onSpeakToggle(index, msg.content)}
              title={isSpeaking ? "Stop speaking" : "Speak response"}
            >
              {isSpeaking ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="speaking-wave-icon">
                  <rect x="6" y="6" width="12" height="12" rx="2" />
                </svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M11 5L6 9H2v6h4l5 4V5z"/>
                  <path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>
                  <path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>
                </svg>
              )}
            </button>
            {currentSessionHash !== 'temporary' && (
              <>
                <button
                  className={`feedback-btn up ${rating === 'thumbs_up' ? 'active' : ''}`}
                  onClick={() => onFeedback(index, 'thumbs_up')}
                  title="Good response"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M7 10v12"/>
                    <path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2h0a3.13 3.13 0 0 1 3 3.88Z"/>
                  </svg>
                </button>
                <button
                  className={`feedback-btn down ${rating === 'thumbs_down' ? 'active' : ''}`}
                  onClick={() => onFeedback(index, 'thumbs_down')}
                  title="Bad response"
                >
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M17 14V2"/>
                    <path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22h0a3.13 3.13 0 0 1-3-3.88Z"/>
                  </svg>
                </button>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
});

export default function App() {
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [currentSessionHash, setCurrentSessionHash] = useState<string>('');
  
  // Normal session message history
  const [history, setHistory] = useState<Message[]>([]);
  
  // Temporary chat message history (kept in client memory only)
  const [tempHistory, setTempHistory] = useState<Message[]>([]);
  
  const [showCalendar, setShowCalendar] = useState<boolean>(false);

  const [inputValue, setInputValue] = useState<string>('');
  const [isSidebarOpen, setIsSidebarOpen] = useState<boolean>(false);
  // Per-session streaming state (ref-based to isolate each chat)
  const streamingSessionsRef = useRef<Map<string, {
    phase: 'thinking' | 'streaming';
    thought: string;
    rawContent: string;
    displayedContent: string;
    charIndex: number;
    isNetworkDone?: boolean;
    task_proposal?: { title: string; schedule_time: string; description: string };
  }>>(new Map());
  const streamIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [streamTick, setStreamTick] = useState<number>(0);
  const [openThoughtIds, setOpenThoughtIds] = useState<Record<number, boolean>>({});

  // Renaming active chat session states
  const [isEditingTitle, setIsEditingTitle] = useState<boolean>(false);
  const [editTitleValue, setEditTitleValue] = useState<string>('');

  // Feedback (thumbs up/down) state
  const [ratedMessages, setRatedMessages] = useState<Record<string, 'thumbs_up' | 'thumbs_down'>>({});

  // Memory settings panel state
  const [isMemoryPanelOpen, setIsMemoryPanelOpen] = useState<boolean>(false);
  const [memories, setMemories] = useState<MemoryState>({ stable: [], dynamic: [], pattern: [] });
  const [metaPrompt, setMetaPrompt] = useState<string>('');
  const [interactionCount, setInteractionCount] = useState<number>(0);
  const [editingMemoryId, setEditingMemoryId] = useState<number | null>(null);
  const [editingMemoryContent, setEditingMemoryContent] = useState<string>('');
  const [memoryCollapsedSections, setMemoryCollapsedSections] = useState<Record<string, boolean>>({});

  // Voice recording states
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [isTranscribing, setIsTranscribing] = useState<boolean>(false);
  const [recordingTime, setRecordingTime] = useState<number>(0);
  const [webSearchEnabled, setWebSearchEnabled] = useState<boolean>(false);
  const userName = 'Hari';

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const isNearBottomRef = useRef<boolean>(true);
  const currentSessionHashRef = useRef<string>('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const userId = 12345; // Default matching backend configuration

  // TTS State & Refs
  const [autoSpeakEnabled, setAutoSpeakEnabled] = useState<boolean>(() => {
    return localStorage.getItem('mentor_auto_speak') === 'true';
  });
  const [selectedVoice, setSelectedVoice] = useState<string>(() => {
    return localStorage.getItem('mentor_voice') || 'en-US-AvaNeural';
  });
  const [voicesList, setVoicesList] = useState<{ ShortName: string; FriendlyName: string; Locale: string }[]>([]);
  const [currentlySpeakingIndex, setCurrentlySpeakingIndex] = useState<number | null>(null);
  const [isPlayingSample, setIsPlayingSample] = useState<boolean>(false);

  const audioPlayerRef = useRef<AudioQueuePlayer | null>(null);
  const processedLengthRef = useRef<number>(0);

  // Cognitive Mirror and Goals Dashboard States
  const [settingsTab, setSettingsTab] = useState<'memory' | 'mirror'>('memory');
  const [isSeedingProfile, setIsSeedingProfile] = useState<boolean>(false);
  const [cognitiveProfile, setCognitiveProfile] = useState<{
    mindset: string;
    capabilities: { strengths: string[]; emerging_skills: string[]; friction_points: string[] };
    cognitive_style: { abstraction_level: number; problem_solving_style: string; motivation_profile: string };
    coaching_strategy: string;
    probing_questions: string[];
    last_updated: string;
  } | null>(null);
  const [reflections, setReflections] = useState<{
    id: number;
    key_insights: string;
    mindset_analysis: string;
    coaching_playbook: string;
    created_at: string;
  }[]>([]);
  const [goals, setGoals] = useState<{
    id: number;
    title: string;
    category: string;
    status: 'active' | 'completed';
    due_date: string;
    progress: number;
    checklist: { text: string; done: boolean }[];
    created_at: string;
  }[]>([]);
  const [isAddingGoal, setIsAddingGoal] = useState<boolean>(false);
  const [newGoalTitle, setNewGoalTitle] = useState<string>('');
  const [newGoalCategory, setNewGoalCategory] = useState<string>('Personal');
  const [newGoalDueDate, setNewGoalDueDate] = useState<string>('');
  const [newGoalChecklistInput, setNewGoalChecklistInput] = useState<string>('');

  const fetchCognitiveProfile = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/profile/cognitive?user_id=${userId}`);
      if (response.ok) {
        const data = await response.json();
        setCognitiveProfile(data);
      }
    } catch (err) {
      console.error('Error fetching cognitive profile:', err);
    }
  }, [userId]);

  const fetchReflections = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/profile/reflections?user_id=${userId}`);
      if (response.ok) {
        const data = await response.json();
        setReflections(data.reflections || []);
      }
    } catch (err) {
      console.error('Error fetching reflections:', err);
    }
  }, [userId]);

  const fetchGoals = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/goals?user_id=${userId}`);
      if (response.ok) {
        const data = await response.json();
        setGoals(data.goals || []);
      }
    } catch (err) {
      console.error('Error fetching goals:', err);
    }
  }, [userId]);

  const handleAddGoalSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newGoalTitle.trim()) return;

    const checklistItems = newGoalChecklistInput
      .split('\n')
      .map(item => item.trim())
      .filter(item => item.length > 0)
      .map(text => ({ text, done: false }));

    try {
      const response = await fetch(`${API_BASE}/api/goals`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          title: newGoalTitle.trim(),
          category: newGoalCategory,
          due_date: newGoalDueDate,
          checklist: checklistItems
        })
      });
      if (response.ok) {
        setNewGoalTitle('');
        setNewGoalCategory('Personal');
        setNewGoalDueDate('');
        setNewGoalChecklistInput('');
        setIsAddingGoal(false);
        fetchGoals();
      }
    } catch (err) {
      console.error('Error adding goal:', err);
    }
  };

  const handleToggleSubtask = async (goalId: number, subtaskIdx: number) => {
    const goal = goals.find(g => g.id === goalId);
    if (!goal) return;

    const updatedChecklist = goal.checklist.map((item, idx) => 
      idx === subtaskIdx ? { ...item, done: !item.done } : item
    );

    const completedCount = updatedChecklist.filter(item => item.done).length;
    const progress = updatedChecklist.length > 0 ? (completedCount / updatedChecklist.length) : (goal.status === 'completed' ? 1.0 : 0.0);
    const status = progress === 1.0 && updatedChecklist.length > 0 ? 'completed' : 'active';

    try {
      const response = await fetch(`${API_BASE}/api/goals/${goalId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          progress,
          status,
          checklist: updatedChecklist
        })
      });
      if (response.ok) {
        fetchGoals();
      }
    } catch (err) {
      console.error('Error toggling goal subtask:', err);
    }
  };

  const handleToggleGoalStatus = async (goalId: number) => {
    const goal = goals.find(g => g.id === goalId);
    if (!goal) return;

    const newStatus = goal.status === 'completed' ? 'active' : 'completed';
    const newProgress = newStatus === 'completed' ? 1.0 : 0.0;
    
    const updatedChecklist = goal.checklist.map(item => ({
      ...item,
      done: newStatus === 'completed'
    }));

    try {
      const response = await fetch(`${API_BASE}/api/goals/${goalId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: newStatus,
          progress: newProgress,
          checklist: updatedChecklist
        })
      });
      if (response.ok) {
        fetchGoals();
      }
    } catch (err) {
      console.error('Error toggling goal status:', err);
    }
  };

  const handleDeleteGoal = async (goalId: number) => {
    if (!window.confirm('Delete this goal?')) return;
    try {
      const response = await fetch(`${API_BASE}/api/goals/${goalId}`, {
        method: 'DELETE'
      });
      if (response.ok) {
        fetchGoals();
      }
    } catch (err) {
      console.error('Error deleting goal:', err);
    }
  };

  // Initialize Audio Queue Player & Fetch Voices List
  useEffect(() => {
    audioPlayerRef.current = new AudioQueuePlayer(() => {
      setCurrentlySpeakingIndex(null);
      setIsPlayingSample(false);
    });

    const fetchVoices = async () => {
      try {
        const response = await fetch(`${API_BASE}/api/audio/voices`);
        if (response.ok) {
          const data = await response.json();
          setVoicesList(data.voices || []);
        }
      } catch (err) {
        console.error('Error fetching voices:', err);
      }
    };
    fetchVoices();

    return () => {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.stop();
      }
    };
  }, []);

  // Keep hash ref in sync
  useEffect(() => {
    currentSessionHashRef.current = currentSessionHash;
  }, [currentSessionHash]);

  // Fetch all chat sessions from backend
  const fetchSessions = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions?user_id=${userId}`);
      if (response.ok) {
        const data = await response.json();
        setSessions(data.sessions || []);
        
        // Default to the first session if none is selected
        if (data.sessions && data.sessions.length > 0 && !currentSessionHashRef.current) {
          setCurrentSessionHash(data.sessions[0].session_hash);
        }
      }
    } catch (err) {
      console.error('Error fetching sessions:', err);
    }
  }, [userId]);

  // Typewriter interval — drips characters smoothly for ChatGPT-like streaming
  useEffect(() => {
    const id = setInterval(() => {
      let changed = false;
      
      streamingSessionsRef.current.forEach((stream, hash) => {
        if (stream.phase === 'thinking') return;
        
        if (stream.rawContent.length > stream.charIndex) {
          const pending = stream.rawContent.length - stream.charIndex;
          const advance = Math.max(1, Math.min(12, Math.ceil(pending / 3)));
          stream.charIndex += advance;
          stream.displayedContent = stream.rawContent.substring(0, stream.charIndex);
          changed = true;
        } else if (stream.isNetworkDone) {
          // The typewriter has finished typing, and the network is also done!
          // We can now commit this message to the history and delete the stream.
          const finalContent = stream.rawContent;
          const finalMessage: Message = {
            role: 'ai',
            content: finalContent,
            thought: stream.thought || undefined
          };
          if (stream.task_proposal) {
            finalMessage.task_proposal = stream.task_proposal;
            finalMessage.task_status = 'pending';
          }

          const isTemp = hash === 'temporary';
          if (isTemp) {
            setTempHistory((prev) => [...prev, finalMessage]);
          } else {
            if (currentSessionHashRef.current === hash) {
              setHistory((prev) => [...prev, finalMessage]);
            }
            // Trigger fetchSessions to update sidebar preview
            fetchSessions();
          }

          streamingSessionsRef.current.delete(hash);
          changed = true;
        }
      });
      
      if (changed) {
        setStreamTick(t => t + 1);
      }
    }, 30);
    streamIntervalRef.current = id;
    return () => clearInterval(id);
  }, [fetchSessions]);

  // Fetch chat history for a session
  const fetchHistory = useCallback(async (hash: string) => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions/${hash}/history`);
      if (response.ok) {
        const data = await response.json();
        setHistory(data.history || []);
      }
    } catch (err) {
      console.error('Error loading history:', err);
    }
  }, []);

  // Fetch session list on mount
  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  const scrollToBottom = useCallback((force = false) => {
    const container = scrollContainerRef.current;
    if (!container) return;
    
    if (force || isNearBottomRef.current) {
      requestAnimationFrame(() => {
        container.scrollTo({
          top: container.scrollHeight,
          behavior: force ? 'smooth' : 'auto'
        });
      });
    }
  }, []);

  const handleScroll = useCallback(() => {
    const container = scrollContainerRef.current;
    if (!container) return;
    const threshold = 150;
    const isNear = container.scrollHeight - container.scrollTop - container.clientHeight <= threshold;
    isNearBottomRef.current = isNear;
  }, []);

  // Fetch history when currentSessionHash changes
  useEffect(() => {
    setIsEditingTitle(false);
    if (currentSessionHash && currentSessionHash !== 'temporary') {
      fetchHistory(currentSessionHash);
    }
    // Set near bottom to true for the new session
    isNearBottomRef.current = true;
    const timer = setTimeout(() => {
      scrollToBottom(true);
    }, 100);
    return () => clearTimeout(timer);
  }, [currentSessionHash, fetchHistory, scrollToBottom]);

  // Scroll to bottom when messages or stream change
  useEffect(() => {
    scrollToBottom();
  }, [history, tempHistory, streamTick, scrollToBottom]);

  // Switch session active state
  const handleSwitchSession = useCallback(async (hash: string) => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions/switch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: hash }),
      });
      if (response.ok) {
        setCurrentSessionHash(hash);
        setIsSidebarOpen(false); // Close drawer on mobile
      }
    } catch (err) {
      console.error('Error switching session:', err);
    }
  }, [userId]);

  // Create a new session
  const handleNewSession = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/sessions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId }),
      });
      if (response.ok) {
        const data = await response.json();
        if (data.session) {
          setSessions((prev) => [data.session, ...prev]);
          setCurrentSessionHash(data.session.session_hash);
          setHistory([]);
          setIsSidebarOpen(false);
        }
      }
    } catch (err) {
      console.error('Error creating new session:', err);
    }
  }, [userId]);

  // Set up a temporary chat
  const handleNewTemporarySession = useCallback(() => {
    setCurrentSessionHash('temporary');
    setTempHistory([]);
    setIsSidebarOpen(false);
  }, []);

  // Rename a session
  const handleRenameSession = useCallback(async () => {
    const title = editTitleValue.trim();
    if (!title || currentSessionHash === 'temporary') return;

    try {
      const response = await fetch(`${API_BASE}/api/sessions/${currentSessionHash}/rename`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title }),
      });
      if (response.ok) {
        setSessions((prev) =>
          prev.map((s) =>
            s.session_hash === currentSessionHash ? { ...s, title } : s
          )
        );
        setIsEditingTitle(false);
      }
    } catch (err) {
      console.error('Error renaming session:', err);
    }
  }, [editTitleValue, currentSessionHash]);

  // Delete a session
  const handleDeleteSession = useCallback(async (e: React.MouseEvent, hash: string) => {
    e.stopPropagation(); // Avoid triggering switch session click event
    if (!window.confirm('Are you sure you want to delete this chat? This will erase all database history and vector memories.')) {
      return;
    }

    try {
      const response = await fetch(`${API_BASE}/api/sessions/${hash}`, {
        method: 'DELETE',
      });
      if (response.ok) {
        setSessions((prev) => {
          const updatedSessions = prev.filter((s) => s.session_hash !== hash);
          // If we deleted the active session, switch to another one
          if (currentSessionHashRef.current === hash) {
            if (updatedSessions.length > 0) {
              setCurrentSessionHash(updatedSessions[0].session_hash);
            } else {
              setCurrentSessionHash('temporary');
              setTempHistory([]);
            }
          }
          return updatedSessions;
        });
      }
    } catch (err) {
      console.error('Error deleting session:', err);
    }
  }, []);

  const fetchAndQueueSpeech = useCallback(async (text: string) => {
    if (!audioPlayerRef.current) return;
    try {
      const response = await fetch(`${API_BASE}/api/audio/tts?text=${encodeURIComponent(text)}&voice=${selectedVoice}`);
      if (response.ok) {
        const blob = await response.blob();
        audioPlayerRef.current?.queueAudioBlob(blob);
      }
    } catch (err) {
      console.error('Error fetching speech chunk:', err);
    }
  }, [selectedVoice]);

  const processStreamingText = useCallback((rawContent: string, isDone: boolean) => {
    if (!autoSpeakEnabled || !audioPlayerRef.current) return;
    
    const textToProcess = rawContent.substring(processedLengthRef.current);
    const { sentences, remaining } = detectSentences(textToProcess, isDone);
    
    if (sentences.length > 0) {
      processedLengthRef.current = rawContent.length - remaining.length;
      
      sentences.forEach((sentence) => {
        const cleaned = filterTextForTTS(sentence);
        if (cleaned.length > 0) {
          fetchAndQueueSpeech(cleaned);
        }
      });
    }
  }, [autoSpeakEnabled, fetchAndQueueSpeech]);

  const handleToggleSpeakMessage = useCallback(async (index: number, content: string) => {
    if (currentlySpeakingIndex === index) {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.stop();
      }
      setCurrentlySpeakingIndex(null);
      return;
    }

    if (audioPlayerRef.current) {
      audioPlayerRef.current.stop();
    }
    
    setCurrentlySpeakingIndex(index);
    
    const cleanedText = filterTextForTTS(content);
    if (!cleanedText) {
      setCurrentlySpeakingIndex(null);
      return;
    }
    
    const { sentences } = detectSentences(cleanedText, true);
    sentences.forEach((sentence) => {
      if (sentence.trim()) {
        fetchAndQueueSpeech(sentence);
      }
    });
  }, [currentlySpeakingIndex, fetchAndQueueSpeech]);

  const handlePlayVoiceSample = useCallback(async (voiceName: string) => {
    if (isPlayingSample) {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.stop();
      }
      setIsPlayingSample(false);
      return;
    }
    
    if (audioPlayerRef.current) {
      audioPlayerRef.current.stop();
    }
    
    setIsPlayingSample(true);
    try {
      const sampleText = "Hello! This is a sample of my voice. How do I sound?";
      const response = await fetch(`${API_BASE}/api/audio/tts?text=${encodeURIComponent(sampleText)}&voice=${voiceName}`);
      if (response.ok) {
        const blob = await response.blob();
        audioPlayerRef.current?.queueAudioBlob(blob);
      } else {
        setIsPlayingSample(false);
      }
    } catch (err) {
      console.error('Error playing voice sample:', err);
      setIsPlayingSample(false);
    }
  }, [isPlayingSample]);

  const handleSendMessage = useCallback(async () => {
    const text = inputValue.trim();
    if (!text || streamingSessionsRef.current.has(currentSessionHash) || !currentSessionHash) return;

    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';

    // Stop current speech playback and reset speech stream cursor
    if (audioPlayerRef.current) {
      audioPlayerRef.current.stop();
    }
    processedLengthRef.current = 0;
    if (autoSpeakEnabled) {
      setCurrentlySpeakingIndex(999999);
    }

    // Add user message to UI immediately
    if (isTemp) {
      setTempHistory((prev) => [...prev, { role: 'user', content: text }]);
    } else {
      setHistory((prev) => [...prev, { role: 'user', content: text }]);
    }

    setInputValue('');
    
    // Auto-shrink textarea
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    // Force smooth scroll to bottom
    setTimeout(() => {
      scrollToBottom(true);
    }, 50);

    // Initialize per-session streaming state
    streamingSessionsRef.current.set(capturedHash, {
      phase: 'thinking',
      thought: '',
      rawContent: '',
      displayedContent: '',
      charIndex: 0,
      task_proposal: undefined,
    });
    setStreamTick(t => t + 1);

    try {
      abortControllerRef.current = new AbortController();

      // If temporary, we construct and send the client history list to backend
      const historyContext = isTemp 
        ? tempHistory.map((m) => ({ role: m.role, content: m.content }))
        : [];

      const response = await fetch(`${API_BASE}/api/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          session_hash: capturedHash,
          message: text,
          chat_history: isTemp ? historyContext : undefined,
          web_search: webSearchEnabled,
        }),
        signal: abortControllerRef.current.signal,
      });

      if (!response.body) {
        throw new Error('No readable response body');
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let done = false;
      let accumulatedText = '';
      while (!done) {
        const { value, done: readerDone } = await reader.read();
        done = readerDone;
        
        if (value) {
          const chunk = decoder.decode(value, { stream: !done });
          accumulatedText += chunk;

          const stream = streamingSessionsRef.current.get(capturedHash);
          if (!stream) break;

          // Parse tags: [THOUGHT], [TASK_PROPOSAL], [CONTENT]
          if (accumulatedText.includes('[THOUGHT]')) {
            let thoughtEnd = accumulatedText.length;
            if (accumulatedText.includes('[TASK_PROPOSAL]')) {
              thoughtEnd = accumulatedText.indexOf('[TASK_PROPOSAL]');
            } else if (accumulatedText.includes('[CONTENT]')) {
              thoughtEnd = accumulatedText.indexOf('[CONTENT]');
            }
            stream.thought = accumulatedText.substring(accumulatedText.indexOf('[THOUGHT]') + 9, thoughtEnd).trim();
          }

          if (accumulatedText.includes('[TASK_PROPOSAL]')) {
            const proposalStart = accumulatedText.indexOf('[TASK_PROPOSAL]') + 15;
            let proposalEnd = accumulatedText.length;
            if (accumulatedText.includes('[CONTENT]')) {
              proposalEnd = accumulatedText.indexOf('[CONTENT]');
            }
            const proposalStr = accumulatedText.substring(proposalStart, proposalEnd).trim();
            if (proposalStr.endsWith('}')) {
              try {
                stream.task_proposal = JSON.parse(proposalStr);
              } catch (e) {
                // Not fully streamed yet or parse error
              }
            }
          }

          if (accumulatedText.includes('[CONTENT]')) {
            stream.rawContent = accumulatedText.substring(accumulatedText.indexOf('[CONTENT]') + 9);
            stream.phase = 'streaming';
          } else if (!accumulatedText.includes('[THOUGHT]') && !accumulatedText.includes('[TASK_PROPOSAL]')) {
            stream.rawContent = accumulatedText;
            stream.phase = 'streaming';
          }

          // Trigger speech stream chunking
          processStreamingText(stream.rawContent, false);

          // Trigger re-render if viewing this session
          if (currentSessionHashRef.current === capturedHash) {
            setStreamTick(t => t + 1);
          }
        }
      }

      // Stream complete — mark network done so the typewriter interval can finish and commit it
      const stream = streamingSessionsRef.current.get(capturedHash);
      if (stream) {
        // Ensure rawContent contains the full text we received in case the stream ended abruptly
        const finalContent = stream.rawContent || accumulatedText;
        stream.rawContent = finalContent;
        stream.isNetworkDone = true;

        // Flush remaining text to speech stream
        processStreamingText(finalContent, true);
      }
      
    } catch (err: any) {
      if (err.name === 'AbortError') {
        streamingSessionsRef.current.delete(capturedHash);
        setStreamTick(t => t + 1);
        return;
      }
      console.error('Error in chat stream:', err);
      const errMsg: Message = { role: 'ai', content: 'Sorry, I lost my connection. Please check if the backend is running.' };
      
      if (isTemp) {
        setTempHistory((prev) => [...prev, errMsg]);
      } else if (currentSessionHashRef.current === capturedHash) {
        setHistory((prev) => [...prev, errMsg]);
      }
      
      streamingSessionsRef.current.delete(capturedHash);
      setStreamTick(t => t + 1);
    }
  }, [inputValue, currentSessionHash, tempHistory, userId, fetchSessions, scrollToBottom, webSearchEnabled, autoSpeakEnabled, processStreamingText]);

  const handleStopMessage = useCallback(async () => {
    if (!currentSessionHash) return;
    
    // Abort the ongoing fetch request
    abortControllerRef.current?.abort();
    
    const isTemp = currentSessionHash === 'temporary';
    
    // Revert logic
    if (isTemp) {
      // For temporary chat, pop the last user message
      setTempHistory(prev => {
        if (prev.length > 0 && prev[prev.length - 1].role === 'user') {
          const lastUserMsg = prev[prev.length - 1].content;
          setInputValue(lastUserMsg);
          return prev.slice(0, -1);
        }
        return prev;
      });
    } else {
      // Fetch history locally to get the last user message, and revert on backend
      setHistory(prev => {
        if (prev.length > 0 && prev[prev.length - 1].role === 'user') {
          const lastUserMsg = prev[prev.length - 1].content;
          setInputValue(lastUserMsg);
          return prev.slice(0, -1);
        }
        return prev;
      });
      
      try {
        await fetch(`${API_BASE}/api/sessions/${currentSessionHash}/revert`, { method: 'POST' });
      } catch (err) {
        console.error('Error reverting chat on backend:', err);
      }
    }
    
    // Auto-expand textarea for the reverted message
    setTimeout(() => {
      if (textareaRef.current) {
        textareaRef.current.style.height = 'auto';
        textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
      }
    }, 0);
  }, [currentSessionHash]);

  // Adjust text area size dynamically
  const handleInputChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInputValue(e.target.value);
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
    }
  }, []);

  // Handle Enter to send, Shift+Enter for newlines
  const handleKeyDown = useCallback((e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  }, [handleSendMessage]);

  // ── Voice Recording Handlers ──────────────────────────────

  const formatRecordingTime = (seconds: number): string => {
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  const startRecording = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });

      // Prefer webm (Chromium), fallback to ogg (Firefox), then wav
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/ogg;codecs=opus')
          ? 'audio/ogg;codecs=opus'
          : 'audio/wav';

      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];

      recorder.ondataavailable = (e: BlobEvent) => {
        if (e.data.size > 0) {
          audioChunksRef.current.push(e.data);
        }
      };

      recorder.onstop = () => {
        // Stop all tracks so the browser releases the mic
        stream.getTracks().forEach((track) => track.stop());
      };

      recorder.start();
      setIsRecording(true);
      setRecordingTime(0);

      // Start the elapsed-time counter
      recordingTimerRef.current = setInterval(() => {
        setRecordingTime((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      console.error('Microphone access denied or unavailable:', err);
      alert('Could not access your microphone. Please allow microphone permissions and try again.');
    }
  }, []);

  const cancelRecording = useCallback(() => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.onstop = () => {
        // Release mic tracks without processing audio
        mediaRecorderRef.current?.stream?.getTracks().forEach((t) => t.stop());
      };
      mediaRecorderRef.current.stop();
    }
    if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
    audioChunksRef.current = [];
    setIsRecording(false);
    setRecordingTime(0);
  }, []);

  const stopAndTranscribe = useCallback(async () => {
    if (!mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive') return;

    // Stop the timer
    if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);

    // Wrap the MediaRecorder.stop() in a promise so we can await the final data
    const audioBlob = await new Promise<Blob>((resolve) => {
      const recorder = mediaRecorderRef.current!;
      recorder.onstop = () => {
        recorder.stream?.getTracks().forEach((t) => t.stop());
        const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType });
        resolve(blob);
      };
      recorder.stop();
    });

    setIsRecording(false);
    setRecordingTime(0);
    audioChunksRef.current = [];

    // Now send to backend for transcription
    setIsTranscribing(true);
    try {
      const ext = audioBlob.type.includes('webm') ? 'webm' : audioBlob.type.includes('ogg') ? 'ogg' : 'wav';
      const formData = new FormData();
      formData.append('file', audioBlob, `recording.${ext}`);

      const response = await fetch(`${API_BASE}/api/audio/transcribe`, {
        method: 'POST',
        body: formData,
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({ detail: 'Unknown error' }));
        throw new Error(errData.detail || `Server error ${response.status}`);
      }

      const data = await response.json();
      const transcribedText = data.text?.trim() || '';

      if (transcribedText) {
        // Append transcribed text to the current input (so user can edit before sending)
        setInputValue((prev) => (prev ? prev + ' ' + transcribedText : transcribedText));
        // Auto-resize textarea
        setTimeout(() => {
          if (textareaRef.current) {
            textareaRef.current.style.height = 'auto';
            textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`;
            textareaRef.current.focus();
          }
        }, 50);
      } else {
        alert('No speech was detected in the recording. Please try again.');
      }
    } catch (err: any) {
      console.error('Transcription error:', err);
      alert(`Transcription failed: ${err.message}`);
    } finally {
      setIsTranscribing(false);
    }
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
        mediaRecorderRef.current.stop();
      }
    };
  }, []);

  // Format relative session time
  const formatTime = (timeStr: string) => {
    if (!timeStr) return '';
    try {
      const formatted = timeStr.replace(' ', 'T') + 'Z';
      const date = new Date(formatted);
      if (isNaN(date.getTime())) return timeStr;
      
      const now = new Date();
      const diffMs = now.getTime() - date.getTime();
      const diffMins = Math.floor(diffMs / 60000);
      
      if (diffMins < 1) return 'Just now';
      if (diffMins < 60) return `${diffMins}m ago`;
      
      const diffHours = Math.floor(diffMins / 60);
      if (diffHours < 24) return `${diffHours}h ago`;
      
      return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
    } catch (e) {
      return timeStr;
    }
  };

  // Toggle open thought logs accordion
  const toggleThought = useCallback((index: number) => {
    setOpenThoughtIds((prev) => ({
      ...prev,
      [index]: !prev[index]
    }));
  }, []);

  // ── Feedback Handlers ──────────────────────────────────────

  const handleFeedback = useCallback(async (msgIndex: number, rating: 'thumbs_up' | 'thumbs_down') => {
    const messages = currentSessionHash === 'temporary' ? tempHistory : history;
    const aiMsg = messages[msgIndex];
    if (!aiMsg || aiMsg.role !== 'ai') return;

    // Find the preceding user message
    let userMsg = '';
    for (let i = msgIndex - 1; i >= 0; i--) {
      if (messages[i].role === 'user') {
        userMsg = messages[i].content;
        break;
      }
    }

    const ratingKey = `${currentSessionHash}-${msgIndex}`;

    // If already rated the same, do nothing
    if (ratedMessages[ratingKey] === rating) return;

    setRatedMessages((prev) => ({ ...prev, [ratingKey]: rating }));

    try {
      await fetch(`${API_BASE}/api/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          session_hash: currentSessionHash,
          user_message: userMsg,
          ai_response: aiMsg.content,
          rating,
        }),
      });
    } catch (err) {
      console.error('Error submitting feedback:', err);
    }
  }, [currentSessionHash, tempHistory, history, ratedMessages, userId]);

  // ── Memory Panel Handlers ──────────────────────────────────

  const fetchMemories = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/memories?user_id=${userId}`);
      if (response.ok) {
        const data = await response.json();
        setMemories(data.memories || { stable: [], dynamic: [], pattern: [] });
        setMetaPrompt(data.meta_prompt || '');
        setInteractionCount(data.interaction_count || 0);
      }
    } catch (err) {
      console.error('Error fetching memories:', err);
    }
  };

  const openMemoryPanel = (tab: 'memory' | 'mirror' = 'memory') => {
    fetchMemories();
    setSettingsTab(tab);
    if (tab === 'mirror') {
      fetchCognitiveProfile();
      fetchReflections();
      fetchGoals();
    }
    setIsMemoryPanelOpen(true);
  };

  const handleSeedProfile = async () => {
    setIsSeedingProfile(true);
    try {
      const response = await fetch(`${API_BASE}/api/profile/cognitive/seed?user_id=${userId}`, { method: 'POST' });
      if (response.ok) {
        await fetchCognitiveProfile();
        await fetchReflections();
        await fetchGoals();
      }
    } catch (err) {
      console.error('Error seeding cognitive profile:', err);
    } finally {
      setIsSeedingProfile(false);
    }
  };

  const handleDeleteMemory = async (memoryId: number) => {
    try {
      const response = await fetch(`${API_BASE}/api/memories/${memoryId}`, { method: 'DELETE' });
      if (response.ok) {
        // Remove from local state
        setMemories((prev) => ({
          stable: prev.stable.filter((m) => m.id !== memoryId),
          dynamic: prev.dynamic.filter((m) => m.id !== memoryId),
          pattern: prev.pattern.filter((m) => m.id !== memoryId),
        }));
      }
    } catch (err) {
      console.error('Error deleting memory:', err);
    }
  };

  const handleUpdateMemory = async (memoryId: number) => {
    if (!editingMemoryContent.trim()) return;
    try {
      const response = await fetch(`${API_BASE}/api/memories/${memoryId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: editingMemoryContent.trim() }),
      });
      if (response.ok) {
        setMemories((prev) => ({
          stable: prev.stable.map((m) => m.id === memoryId ? { ...m, content: editingMemoryContent.trim() } : m),
          dynamic: prev.dynamic.map((m) => m.id === memoryId ? { ...m, content: editingMemoryContent.trim() } : m),
          pattern: prev.pattern.map((m) => m.id === memoryId ? { ...m, content: editingMemoryContent.trim() } : m),
        }));
        setEditingMemoryId(null);
        setEditingMemoryContent('');
      }
    } catch (err) {
      console.error('Error updating memory:', err);
    }
  };

  const handleSaveMetaPrompt = async () => {
    try {
      await fetch(`${API_BASE}/api/profile/meta?user_id=${userId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ meta_prompt: metaPrompt }),
      });
    } catch (err) {
      console.error('Error saving meta prompt:', err);
    }
  };

  const toggleMemorySection = (section: string) => {
    setMemoryCollapsedSections((prev) => ({ ...prev, [section]: !prev[section] }));
  };

  const renderMemorySection = (title: string, type: string, items: MemoryItem[], icon: string) => (
    <div className="memory-section" key={type}>
      <div className="memory-section-header" onClick={() => toggleMemorySection(type)}>
        <span className="memory-section-icon">{icon}</span>
        <span className="memory-section-title">{title}</span>
        <span className="memory-section-count">{items.length}</span>
        <span className={`memory-section-arrow ${memoryCollapsedSections[type] ? '' : 'open'}`}>
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
            <path d="m6 9 6 6 6-6"/>
          </svg>
        </span>
      </div>
      {!memoryCollapsedSections[type] && (
        <div className="memory-section-items">
          {items.length === 0 ? (
            <div className="memory-empty">No memories in this category yet.</div>
          ) : (
            items.map((m) => (
              <div key={m.id} className="memory-item">
                {editingMemoryId === m.id ? (
                  <div className="memory-edit-row">
                    <input
                      type="text"
                      className="memory-edit-input"
                      value={editingMemoryContent}
                      onChange={(e) => setEditingMemoryContent(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') handleUpdateMemory(m.id);
                        if (e.key === 'Escape') { setEditingMemoryId(null); setEditingMemoryContent(''); }
                      }}
                      autoFocus
                    />
                    <button className="memory-action-btn save" onClick={() => handleUpdateMemory(m.id)} title="Save">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><polyline points="20 6 9 17 4 12"/></svg>
                    </button>
                    <button className="memory-action-btn cancel" onClick={() => { setEditingMemoryId(null); setEditingMemoryContent(''); }} title="Cancel">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
                    </button>
                  </div>
                ) : (
                  <>
                    <div className="memory-item-content">{m.content}</div>
                    <div className="memory-item-meta">
                      <span className="memory-confidence" title="Confidence">{Math.round(m.confidence * 100)}%</span>
                      <button className="memory-action-btn edit" onClick={() => { setEditingMemoryId(m.id); setEditingMemoryContent(m.content); }} title="Edit">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg>
                      </button>
                      <button className="memory-action-btn delete" onClick={() => handleDeleteMemory(m.id)} title="Delete">
                        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                      </button>
                    </div>
                  </>
                )}
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );

  // Simple, robust inline-code / block-code Markdown parsing
  const parseMarkdown = (text: string) => {
    if (!text) return null;
    const parts = text.split(/(```[\s\S]*?```)/g);
    
    return parts.map((part, index) => {
      // Code Blocks
      if (part.startsWith('```') && part.endsWith('```')) {
        const codeLines = part.slice(3, -3).trim().split('\n');
        let lang = 'code';
        let code = codeLines.join('\n');
        
        if (codeLines[0] && !codeLines[0].includes(' ') && codeLines[0].length < 15) {
          lang = codeLines[0];
          code = codeLines.slice(1).join('\n');
        }
        return (
          <pre key={index} className="code-block">
            <div className="code-header">{lang}</div>
            <code>{code}</code>
          </pre>
        );
      }

      // Paragraphs & Inline parsing
      const lines = part.split('\n');
      return (
        <div key={index} className="text-paragraph">
          {lines.map((line, lIdx) => {
            if (line.trim().startsWith('- ')) {
              return <li key={lIdx}>{renderInline(line.trim().substring(2))}</li>;
            }
            if (line.trim().startsWith('* ')) {
              return <li key={lIdx}>{renderInline(line.trim().substring(2))}</li>;
            }
            if (!line.trim()) return <div key={lIdx} style={{ height: '8px' }} />;
            return <p key={lIdx}>{renderInline(line)}</p>;
          })}
        </div>
      );
    });
  };

  const renderInline = (text: string) => {
    const inlineRegex = /(\*\*\*.*?\*\*\*|\*\*.*?\*\*|\*.*?\*|`.*?`)/g;
    const parts = text.split(inlineRegex);
    return parts.map((part, idx) => {
      if (part.startsWith('***') && part.endsWith('***')) {
        return <strong key={idx}><em>{part.slice(3, -3)}</em></strong>;
      }
      if (part.startsWith('**') && part.endsWith('**')) {
        return <strong key={idx}>{part.slice(2, -2)}</strong>;
      }
      if (part.startsWith('*') && part.endsWith('*')) {
        return <em key={idx}>{part.slice(1, -1)}</em>;
      }
      if (part.startsWith('`') && part.endsWith('`')) {
        return <code key={idx} className="inline-code">{part.slice(1, -1)}</code>;
      }
      return part;
    });
  };

  const renderCognitiveMirror = () => {
    const profile = {
      mindset: cognitiveProfile?.mindset || 'Not yet analyzed. Chat with your mentor to build your profile.',
      capabilities: {
        strengths: cognitiveProfile?.capabilities?.strengths || [],
        emerging_skills: cognitiveProfile?.capabilities?.emerging_skills || [],
        friction_points: cognitiveProfile?.capabilities?.friction_points || [],
      },
      cognitive_style: {
        abstraction_level: cognitiveProfile?.cognitive_style?.abstraction_level ?? 0.5,
        problem_solving_style: cognitiveProfile?.cognitive_style?.problem_solving_style || 'unclassified',
        motivation_profile: cognitiveProfile?.cognitive_style?.motivation_profile || 'unclassified',
      },
      coaching_strategy: cognitiveProfile?.coaching_strategy || '',
      probing_questions: cognitiveProfile?.probing_questions || [],
      last_updated: cognitiveProfile?.last_updated || ''
    };

    return (
      <div className="mirror-dashboard">
        <div className="mirror-header">
          <div className="mirror-title-section">
            <h2 className="mirror-dashboard-title">Cognitive Mirror & Growth</h2>
            <p className="mirror-subtitle">Inferred by your AI Mentor through analysis and reflection</p>
          </div>
          <div className="mirror-header-actions">
            <button 
              className="seed-profile-btn"
              onClick={handleSeedProfile}
              disabled={isSeedingProfile}
              title="Analyze all past chats to build your cognitive profile"
            >
              {isSeedingProfile ? (
                <><span className="seed-spinner" /> Analyzing...</>
              ) : (
                <>🔄 Analyze Past Chats</>
              )}
            </button>
            <button 
              className="add-goal-btn-header"
              onClick={() => setIsAddingGoal(true)}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" style={{marginRight: '6px'}}>
                <line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>
              </svg>
              Add Goal
            </button>
          </div>
        </div>

        {/* Top metrics summary cards */}
        <div className="mirror-metrics-row">
          <div className="metric-card">
            <div className="metric-num">{goals.filter(g => g.status === 'completed').length}</div>
            <div className="metric-label">Completed Goals</div>
          </div>
          <div className="metric-card">
            <div className="metric-num">{goals.filter(g => g.status === 'active').length}</div>
            <div className="metric-label">Active Focuses</div>
          </div>
          <div className="metric-card">
            <div className="metric-num">{reflections.length}</div>
            <div className="metric-label">Mentoring Milestones</div>
          </div>
          <div className="metric-card">
            <div className="metric-num">
              {profile.cognitive_style.problem_solving_style !== 'unclassified' ? 'Active' : 'Analyzing'}
            </div>
            <div className="metric-label">Profile Status</div>
          </div>
        </div>

        <div className="mirror-grid">
          {/* Left Column: Psychological Matrix & Styles */}
          <div className="mirror-col-left">
            
            {/* Mindset & Strategy Card */}
            <div className="dashboard-card mindset-card">
              <div className="card-header-with-icon">
                <span className="card-icon">🧠</span>
                <h3>Current Psychological Mindset</h3>
              </div>
              <div className="card-body">
                <p className="mindset-text">{profile.mindset || 'AI is observing your chat style to evaluate motivators and focus barriers.'}</p>
                {profile.coaching_strategy && (
                  <div className="coaching-strategy-box">
                    <span className="strategy-tag">AI Coaching Playbook</span>
                    <p className="strategy-text">{profile.coaching_strategy}</p>
                  </div>
                )}
              </div>
            </div>

            {/* Capability Matrix Card */}
            <div className="dashboard-card capabilities-card">
              <div className="card-header-with-icon">
                <span className="card-icon">🎯</span>
                <h3>Aptitude & Capability Matrix</h3>
              </div>
              <div className="card-body">
                <div className="matrix-section">
                  <span className="matrix-label strengths">Inferred Strengths (Where you are better)</span>
                  {profile.capabilities.strengths.length === 0 ? (
                    <div className="empty-badge-text">Share your work patterns to map strengths</div>
                  ) : (
                    <div className="badge-grid">
                      {profile.capabilities.strengths.map((str, idx) => (
                        <span key={idx} className="strength-badge">✓ {str}</span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="matrix-section">
                  <span className="matrix-label emerging">Emerging Capabilities (What you can do)</span>
                  {profile.capabilities.emerging_skills.length === 0 ? (
                    <div className="empty-badge-text">Developing skills will appear here</div>
                  ) : (
                    <div className="badge-grid">
                      {profile.capabilities.emerging_skills.map((skill, idx) => (
                        <span key={idx} className="skill-badge">● {skill}</span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="matrix-section">
                  <span className="matrix-label friction">Friction points (Growth barriers)</span>
                  {profile.capabilities.friction_points.length === 0 ? (
                    <div className="empty-badge-text">Friction points & blockers analyzed by AI</div>
                  ) : (
                    <div className="badge-grid">
                      {profile.capabilities.friction_points.map((fric, idx) => (
                        <span key={idx} className="friction-badge">⚠️ {fric}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Cognitive Styles Card */}
            <div className="dashboard-card cognitive-styles-card">
              <div className="card-header-with-icon">
                <span className="card-icon">📊</span>
                <h3>Mental Processing & Cognitive Styles</h3>
              </div>
              <div className="card-body">
                <div className="style-gauge-group">
                  <div className="gauge-label-row">
                    <span>Abstraction Level</span>
                    <span className="gauge-val-text">
                      {profile.cognitive_style.abstraction_level > 0.7 ? 'Conceptual / Systems' : profile.cognitive_style.abstraction_level < 0.3 ? 'Detail / Syntax' : 'Balanced'}
                    </span>
                  </div>
                  <div className="slider-track">
                    <div 
                      className="slider-pointer abstraction" 
                      style={{ left: `${(profile.cognitive_style.abstraction_level ?? 0.5) * 100}%` }}
                    />
                    <div className="slider-labels">
                      <span>Concrete Syntax</span>
                      <span>System Architecture</span>
                    </div>
                  </div>
                </div>

                <div className="style-meta-row">
                  <div className="meta-item">
                    <span className="meta-label">Problem-Solving Style</span>
                    <span className="meta-val capitalize">{profile.cognitive_style.problem_solving_style || 'Analyzing'}</span>
                  </div>
                  <div className="meta-item">
                    <span className="meta-label">Motivation Profile</span>
                    <span className="meta-val capitalize">{profile.cognitive_style.motivation_profile || 'Analyzing'}</span>
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Right Column: Goal Tracker & Reflections Timeline */}
          <div className="mirror-col-right">
            
            {/* Goals Checklist Card */}
            <div className="dashboard-card goals-list-card">
              <div className="card-header-with-icon">
                <span className="card-icon">⚡</span>
                <h3>Action Plan & Focus Goals</h3>
              </div>
              <div className="card-body scrollable-goals">
                {goals.length === 0 ? (
                  <div className="empty-state">
                    <p>No active goals yet. Add one manually or chat with the AI Mentor to auto-extract action goals.</p>
                  </div>
                ) : (
                  goals.map((goal) => (
                    <div key={goal.id} className={`goal-card-item ${goal.status}`}>
                      <div className="goal-card-top">
                        <div className="goal-title-wrapper">
                          <input 
                            type="checkbox" 
                            checked={goal.status === 'completed'}
                            onChange={() => handleToggleGoalStatus(goal.id)}
                            className="goal-main-checkbox"
                          />
                          <div>
                            <h4 className="goal-item-title">{goal.title}</h4>
                            <span className={`goal-cat-tag ${goal.category.toLowerCase()}`}>{goal.category}</span>
                            {goal.due_date && <span className="goal-due-date">📅 Due: {goal.due_date}</span>}
                          </div>
                        </div>
                        <button className="delete-goal-btn" onClick={() => handleDeleteGoal(goal.id)} title="Delete Goal">
                          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                            <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
                          </svg>
                        </button>
                      </div>

                      {/* Goal progress indicator bar */}
                      <div className="goal-progress-section">
                        <div className="goal-progress-bar-container">
                          <div 
                            className="goal-progress-bar-fill" 
                            style={{ width: `${goal.progress * 100}%` }}
                          />
                        </div>
                        <span className="goal-progress-percent">{Math.round(goal.progress * 100)}%</span>
                      </div>

                      {/* Checklist Subtasks */}
                      {goal.checklist && goal.checklist.length > 0 && (
                        <div className="goal-checklist-items">
                          {goal.checklist.map((sub, sIdx) => (
                            <label key={sIdx} className="subtask-checkbox-label">
                              <input 
                                type="checkbox"
                                checked={sub.done}
                                onChange={() => handleToggleSubtask(goal.id, sIdx)}
                              />
                              <span className={sub.done ? 'completed-text' : ''}>{sub.text}</span>
                            </label>
                          ))}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Reflections Timeline Card */}
            <div className="dashboard-card reflections-timeline-card">
              <div className="card-header-with-icon">
                <span className="card-icon">📅</span>
                <h3>Mentor Reflection Logs & Timeline</h3>
              </div>
              <div className="card-body scrollable-reflections">
                {reflections.length === 0 ? (
                  <div className="empty-state">
                    <p>Milestones and breakthroughs analyzed during your idle periods will be logged here.</p>
                  </div>
                ) : (
                  <div className="timeline-container">
                    {reflections.map((ref) => (
                      <div key={ref.id} className="timeline-node">
                        <div className="timeline-dot" />
                        <div className="timeline-content-box">
                          <span className="timeline-date">
                            {new Date(ref.created_at.replace(' ', 'T') + 'Z').toLocaleDateString(undefined, {month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'})}
                          </span>
                          <h4 className="timeline-insights-title">Session Key Takeaways & Milestones</h4>
                          <div className="timeline-body-text">
                            {ref.key_insights.split('\n').map((line, lIdx) => (
                              <p key={lIdx} style={{margin: '4px 0'}}>{line}</p>
                            ))}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

          </div>
        </div>

        {/* Add Goal Modal Backdrop & Form */}
        {isAddingGoal && (
          <div className="modal-backdrop" onClick={() => setIsAddingGoal(false)}>
            <div className="goal-modal-container" onClick={(e) => e.stopPropagation()}>
              <div className="modal-header">
                <h3>Add New Focus Goal</h3>
                <button className="modal-close" onClick={() => setIsAddingGoal(false)}>✕</button>
              </div>
              <form onSubmit={handleAddGoalSubmit} className="goal-modal-form">
                <div className="form-group">
                  <label>Goal Title</label>
                  <input 
                    type="text" 
                    placeholder="e.g. Design modular database services"
                    value={newGoalTitle}
                    onChange={(e) => setNewGoalTitle(e.target.value)}
                    required
                  />
                </div>
                
                <div className="form-row">
                  <div className="form-group">
                    <label>Category</label>
                    <select 
                      value={newGoalCategory}
                      onChange={(e) => setNewGoalCategory(e.target.value)}
                    >
                      <option value="Learning">Learning</option>
                      <option value="Career">Career</option>
                      <option value="Health">Health</option>
                      <option value="Personal">Personal</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label>Due Date</label>
                    <input 
                      type="date"
                      value={newGoalDueDate}
                      onChange={(e) => setNewGoalDueDate(e.target.value)}
                    />
                  </div>
                </div>

                <div className="form-group">
                  <label>Checklist Tasks (one task per line)</label>
                  <textarea 
                    rows={4}
                    placeholder="e.g.&#10;Write schema migrations&#10;Test relationships&#10;Export test seed data"
                    value={newGoalChecklistInput}
                    onChange={(e) => setNewGoalChecklistInput(e.target.value)}
                  />
                </div>

                <div className="modal-footer">
                  <button type="button" className="cancel-btn" onClick={() => setIsAddingGoal(false)}>Cancel</button>
                  <button type="submit" className="save-btn" disabled={!newGoalTitle.trim()}>Create Goal</button>
                </div>
              </form>
            </div>
          </div>
        )}
      </div>
    );
  };

  const activeSession = sessions.find((s) => s.session_hash === currentSessionHash);
  const currentMessages = currentSessionHash === 'temporary' ? tempHistory : history;
  const currentStream = streamingSessionsRef.current.get(currentSessionHash);
  const isCurrentSessionStreaming = !!currentStream;

  const handleApproveTask = async (index: number) => {
    const msg = currentMessages[index];
    if (!msg || !msg.task_proposal) return;

    try {
      const response = await fetch(`${API_BASE}/api/tasks/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          title: msg.task_proposal.title,
          description: msg.task_proposal.description,
          schedule_time: msg.task_proposal.schedule_time,
          context: `Session: ${currentSessionHash}, Context: Auto-extracted from chat.`
        })
      });

      if (response.ok) {
        const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
        updateFn(prev => {
          const newArr = [...prev];
          newArr[index] = { ...newArr[index], task_status: 'scheduled' };
          return newArr;
        });
      }
    } catch (err) {
      console.error('Failed to schedule task:', err);
    }
  };

  const handleDeclineTask = (index: number) => {
    const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
    updateFn(prev => {
      const newArr = [...prev];
      newArr[index] = { ...newArr[index], task_status: 'declined' };
      return newArr;
    });
  };

  const startRenameMode = () => {
    if (currentSessionHash === 'temporary') return;
    setEditTitleValue(activeSession?.title || '');
    setIsEditingTitle(true);
  };

  const handleRenameSubmit = () => {
    const newTitle = editTitleValue.trim();
    const currentTitle = activeSession?.title || '';
    // If title unchanged or empty, just close without saving (preserves auto-naming)
    if (!newTitle || newTitle === currentTitle) {
      setIsEditingTitle(false);
      return;
    }
    handleRenameSession();
  };

  return (
    <div className="app-container">
      {/* Mobile Sidebar Overlay */}
      <div 
        className={`sidebar-overlay ${isSidebarOpen ? 'open' : ''}`}
        onClick={() => setIsSidebarOpen(false)}
      />

      {/* Sidebar Drawer */}
      <aside className={`sidebar ${isSidebarOpen ? 'open' : ''}`}>
        <div className="sidebar-header">
            <h2>Mentor AI</h2>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button className="icon-btn" onClick={() => setShowCalendar(!showCalendar)} title="Calendar">
                📅
              </button>
              <button className="icon-btn" onClick={handleNewSession} title="New Chat">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M12 5v14M5 12h14"/>
                </svg>
              </button>
            </div>
        </div>

        <button className="new-chat-btn" onClick={handleNewSession}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="12" y1="5" x2="12" y2="19"/>
            <line x1="5" y1="12" x2="19" y2="12"/>
          </svg>
          New Chat
        </button>

        {/* Temporary Chat Button */}
        <button 
          className={`temp-chat-btn ${currentSessionHash === 'temporary' ? 'active' : ''}`}
          onClick={handleNewTemporarySession}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M2 12a10 10 0 1 0 20 0 10 10 0 1 0-20 0Z"/>
            <path d="M12 6v6l4 2"/>
          </svg>
          Temporary Chat
        </button>

        <div className="sessions-list-container">
          <div className="sessions-label">Conversations</div>
          {sessions.map((s) => (
            <div
              key={s.session_hash}
              className={`session-item ${currentSessionHash === s.session_hash ? 'active' : ''}`}
              onClick={() => handleSwitchSession(s.session_hash)}
            >
              <div className="session-icon">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
                </svg>
              </div>
              <div className="session-details">
                <div className="session-item-title">{s.title}</div>
                <div className="session-time">{formatTime(s.updated_at || s.created_at)}</div>
              </div>
              {/* Trash/Delete button */}
              <button 
                className="delete-session-btn"
                onClick={(e) => handleDeleteSession(e, s.session_hash)}
                title="Delete Chat"
              >
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <polyline points="3 6 5 6 21 6"/>
                  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                  <line x1="10" y1="11" x2="10" y2="17"/>
                  <line x1="14" y1="11" x2="14" y2="17"/>
                </svg>
              </button>
            </div>
          ))}
        </div>

        {/* Memory Settings Button */}
        <div className="sidebar-footer">
          <button className="memory-settings-btn" onClick={openMemoryPanel}>
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="3"/>
              <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/>
            </svg>
            Memory & Settings
          </button>
        </div>
      </aside>

      {/* Memory Settings Panel Overlay */}
      {isMemoryPanelOpen && (
        <div className="memory-panel-overlay" onClick={() => setIsMemoryPanelOpen(false)}>
          <div className="memory-panel" onClick={(e) => e.stopPropagation()}>
            <div className="memory-panel-header">
              <h2 className="memory-panel-title">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <circle cx="12" cy="12" r="3"/>
                  <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/>
                </svg>
                Settings
              </h2>
              <button className="memory-close-btn" onClick={() => setIsMemoryPanelOpen(false)}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="18" y1="6" x2="6" y2="18"/>
                  <line x1="6" y1="6" x2="18" y2="18"/>
                </svg>
              </button>
            </div>

            {/* Settings Tab Navigation */}
            <div className="settings-tab-bar">
              <button 
                className={`settings-tab-btn ${settingsTab === 'memory' ? 'active' : ''}`}
                onClick={() => setSettingsTab('memory')}
              >
                🧠 Memory & Voice
              </button>
              <button 
                className={`settings-tab-btn ${settingsTab === 'mirror' ? 'active' : ''}`}
                onClick={() => {
                  setSettingsTab('mirror');
                  fetchCognitiveProfile();
                  fetchReflections();
                  fetchGoals();
                }}
              >
                🪞 Cognitive Mirror
              </button>
            </div>

            {settingsTab === 'memory' ? (
              <>
                {/* Adaptive Style Notes */}
                <div className="memory-meta-section">
                  <label className="memory-meta-label">Adaptive Style Notes</label>
                  <p className="memory-meta-desc">How the AI adjusts its communication style based on your interactions.</p>
                  <textarea
                    className="memory-meta-textarea"
                    value={metaPrompt}
                    onChange={(e) => setMetaPrompt(e.target.value)}
                    rows={4}
                    placeholder="No style notes learned yet..."
                  />
                  <button className="memory-save-btn" onClick={handleSaveMetaPrompt}>Save Notes</button>
                </div>

                {/* Voice Configuration */}
                <div className="memory-meta-section voice-settings-section">
                  <label className="memory-meta-label">Voice Settings</label>
                  <p className="memory-meta-desc">Select your preferred English female voice and play a preview sample.</p>
                  <div className="voice-selector-wrapper">
                    <select
                      className="voice-select-dropdown"
                      value={selectedVoice}
                      onChange={(e) => {
                        const val = e.target.value;
                        setSelectedVoice(val);
                        localStorage.setItem('mentor_voice', val);
                      }}
                    >
                      {voicesList.length === 0 ? (
                        <option value="en-US-AvaNeural">en-US-AvaNeural (Default)</option>
                      ) : (
                        voicesList.map((voice) => (
                          <option key={voice.ShortName} value={voice.ShortName}>
                            {voice.FriendlyName} ({voice.Locale})
                          </option>
                        ))
                      )}
                    </select>
                    <button
                      className={`voice-sample-btn ${isPlayingSample ? 'playing' : ''}`}
                      onClick={() => handlePlayVoiceSample(selectedVoice)}
                      title={isPlayingSample ? "Stop Sample" : "Play Voice Sample"}
                    >
                      {isPlayingSample ? (
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                          <rect x="4" y="4" width="16" height="16" rx="2" />
                        </svg>
                      ) : (
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                          <polygon points="5 3 19 12 5 21 5 3" />
                        </svg>
                      )}
                      {isPlayingSample ? "Stop" : "Sample"}
                    </button>
                  </div>
                </div>

                {/* Interaction Count */}
                <div className="memory-meta-section">
                  <span className="memory-interaction-count">{interactionCount} total interactions</span>
                </div>

                {/* Memory Sections */}
                <div className="memory-sections-container">
                  {renderMemorySection('Core Context', 'stable', memories.stable, '🧠')}
                  {renderMemorySection('Current Situation', 'dynamic', memories.dynamic, '🎯')}
                  {renderMemorySection('Communication Patterns', 'pattern', memories.pattern, '💬')}
                </div>
              </>
            ) : (
              /* Cognitive Mirror & Goals Tab */
              <div className="settings-mirror-container">
                {renderCognitiveMirror()}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Calendar Overlay */}
      {showCalendar && (
        <div className="memory-panel-overlay" onClick={() => setShowCalendar(false)}>
          <div className="memory-panel" onClick={(e) => e.stopPropagation()}>
            <div className="memory-panel-header">
              <h2 className="memory-panel-title">
                📅 Scheduled Check-ins
              </h2>
              <button className="memory-close-btn" onClick={() => setShowCalendar(false)}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <line x1="18" y1="6" x2="6" y2="18"/>
                  <line x1="6" y1="6" x2="18" y2="18"/>
                </svg>
              </button>
            </div>
            <CalendarView />
          </div>
        </div>
      )}

      {/* Main Chat Workspace */}
      <main className="chat-workspace">
        <header className="chat-header">
          <button 
            className="mobile-sidebar-toggle"
            onClick={() => setIsSidebarOpen(!isSidebarOpen)}
            title="Toggle Menu"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="3" y1="12" x2="21" y2="12"></line>
              <line x1="3" y1="6" x2="21" y2="6"></line>
              <line x1="3" y1="18" x2="21" y2="18"></line>
            </svg>
          </button>
          
          <div className="active-chat-title-container">
            {isEditingTitle ? (
              <div className="rename-input-wrapper">
                <input
                  type="text"
                  className="rename-input"
                  value={editTitleValue}
                  onChange={(e) => setEditTitleValue(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') handleRenameSubmit();
                    if (e.key === 'Escape') setIsEditingTitle(false);
                  }}
                  autoFocus
                />
                <button className="rename-confirm-btn" onClick={handleRenameSubmit}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <polyline points="20 6 9 17 4 12"/>
                  </svg>
                </button>
                <button className="rename-cancel-btn" onClick={() => setIsEditingTitle(false)}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <line x1="18" y1="6" x2="6" y2="18"/>
                    <line x1="6" y1="6" x2="18" y2="18"/>
                  </svg>
                </button>
              </div>
            ) : (
              <div className="active-chat-title-row">
                <span className="active-chat-title" onDoubleClick={startRenameMode}>
                  {currentSessionHash === 'temporary' ? 'Temporary Space (Memory Only)' : (activeSession ? activeSession.title : 'Chat')}
                </span>
                
                {currentSessionHash !== 'temporary' && (
                  <button className="rename-toggle-btn" onClick={startRenameMode} title="Rename Chat">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M12 20h9"/>
                      <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>
                    </svg>
                  </button>
                )}
                
                {currentSessionHash === 'temporary' && (
                  <span className="temp-chat-badge">Temporary</span>
                )}
              </div>
            )}
          </div>
          

        </header>


          <>
            <div className="messages-container" ref={scrollContainerRef} onScroll={handleScroll}>
          {currentMessages.length === 0 && !isCurrentSessionStreaming ? (
            <div className="welcome-screen">
              <div className="welcome-logo">
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2">
                  <path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z"/>
                  <path d="M12 16v-4"/>
                  <path d="M12 8h.01"/>
                </svg>
              </div>
              <h2 className="welcome-title">
                {currentSessionHash === 'temporary' ? 'Temporary AI Mentoring' : `Hey ${userName}, I'm your AI Mentor`}
              </h2>
              <p className="welcome-desc">
                {currentSessionHash === 'temporary' 
                  ? "This conversation is held in the browser's temporary memory. Nothing you say here will be stored in SQLite history or Chroma vector databases."
                  : "What's on your mind today? Ask me questions, brainstorm ideas, or share what you are working on."}
              </p>
            </div>
          ) : (
            <>
              {currentMessages.map((msg, index) => (
                <MessageItem
                  key={index}
                  msg={msg}
                  index={index}
                  currentSessionHash={currentSessionHash}
                  rating={ratedMessages[`${currentSessionHash}-${index}`]}
                  isThoughtOpen={!!openThoughtIds[index]}
                  onToggleThought={toggleThought}
                  onFeedback={handleFeedback}
                  isSpeaking={currentlySpeakingIndex === index}
                  onSpeakToggle={handleToggleSpeakMessage}
                  onApproveTask={handleApproveTask}
                  onDeclineTask={handleDeclineTask}
                />
              ))}

              {/* Streaming UI */}
              {isCurrentSessionStreaming && currentStream && (
                <div className="message-row ai">
                  <div className="message-bubble">
                    {/* Thinking indicator — shown before any data arrives */}
                    {currentStream.phase === 'thinking' && !currentStream.thought && (
                      <div className="thinking-indicator">
                        <svg className="thinking-brain" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                          <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z"/>
                          <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z"/>
                        </svg>
                        <span className="thinking-text">Thinking</span>
                        <span className="thinking-dots"><span>.</span><span>.</span><span>.</span></span>
                      </div>
                    )}
                    {/* Thought monologue */}
                    {currentStream.thought && (
                      <div className="thought-log-container">
                        <div className="thought-log-header" onClick={() => toggleThought(999999)}>
                          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                            <path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z"/>
                            <path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z"/>
                          </svg>
                          Internal Monologue
                          <span className={`thought-log-arrow ${openThoughtIds[999999] !== false ? 'open' : ''}`}>
                            <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3">
                              <path d="m6 9 6 6 6-6"/>
                            </svg>
                          </span>
                        </div>
                        {openThoughtIds[999999] !== false && (
                          <div className="thought-log-body">
                            {currentStream.thought}
                          </div>
                        )}
                      </div>
                    )}
                    
                    {currentStream.task_proposal && (
                      <div className="task-proposal-card">
                        <div className="task-proposal-header">
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                            <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
                            <line x1="16" y1="2" x2="16" y2="6"></line>
                            <line x1="8" y1="2" x2="8" y2="6"></line>
                            <line x1="3" y1="10" x2="21" y2="10"></line>
                          </svg>
                          <span>Schedule Reminder?</span>
                        </div>
                        <div className="task-proposal-body">
                          <strong>{currentStream.task_proposal.title}</strong>
                        </div>
                      </div>
                    )}
                    {/* Streamed content with typewriter effect */}
                    {currentStream.displayedContent && parseMarkdown(currentStream.displayedContent)}
                    {currentStream.phase === 'streaming' && <span className="typing-cursor" />}

                    {/* Speak feedback row on streaming message */}
                    {currentStream.displayedContent && (
                      <div className="feedback-row">
                        <button
                          className={`feedback-btn speak ${currentlySpeakingIndex === 999999 ? 'active-speech' : ''}`}
                          onClick={() => {
                            if (currentlySpeakingIndex === 999999) {
                              if (audioPlayerRef.current) audioPlayerRef.current.stop();
                              setCurrentlySpeakingIndex(null);
                            } else {
                              handleToggleSpeakMessage(999999, currentStream.rawContent);
                            }
                          }}
                          title={currentlySpeakingIndex === 999999 ? "Stop speaking" : "Speak response"}
                        >
                          {currentlySpeakingIndex === 999999 ? (
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="speaking-wave-icon">
                              <rect x="6" y="6" width="12" height="12" rx="2" />
                            </svg>
                          ) : (
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                              <path d="M11 5L6 9H2v6h4l5 4V5z"/>
                              <path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>
                              <path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>
                            </svg>
                          )}
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Bar Form */}
        <div className="chat-input-container">
          <div className="chat-input-wrapper">
            {isRecording ? (
              /* ── Active Recording Bar ── */
              <div className="recording-bar">
                <div className="recording-indicator">
                  <div className="recording-dot" />
                  <span className="recording-label">Recording</span>
                  <span className="recording-timer">{formatRecordingTime(recordingTime)}</span>
                </div>
                <div className="recording-waveform">
                  <div className="waveform-bar" />
                  <div className="waveform-bar" />
                  <div className="waveform-bar" />
                  <div className="waveform-bar" />
                  <div className="waveform-bar" />
                  <div className="waveform-bar" />
                  <div className="waveform-bar" />
                </div>
                <button className="recording-cancel-btn" onClick={cancelRecording} title="Cancel Recording">
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <polyline points="3 6 5 6 21 6"/>
                    <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>
                  </svg>
                </button>
                <button className="recording-stop-btn" onClick={stopAndTranscribe} title="Stop & Transcribe">
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                    <rect x="6" y="6" width="12" height="12" rx="2" />
                  </svg>
                  Send
                </button>
              </div>
            ) : isTranscribing ? (
              /* ── Transcribing Loading State ── */
              <div className="transcribing-bar">
                <div className="transcribing-spinner" />
                <span className="transcribing-label">Transcribing your voice<span className="transcribing-dots"></span></span>
              </div>
            ) : (
              /* ── Normal Text Input ── */
              <>
                <textarea
                  ref={textareaRef}
                  className="chat-textarea"
                  placeholder={currentSessionHash === 'temporary' ? "Type a message in temporary chat..." : "Send a message..."}
                  rows={1}
                  value={inputValue}
                  onChange={handleInputChange}
                  onKeyDown={handleKeyDown}
                  disabled={isCurrentSessionStreaming}
                />
                <button
                  className="mic-btn"
                  onClick={startRecording}
                  disabled={isCurrentSessionStreaming || !currentSessionHash}
                  title="Record voice message"
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/>
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2"/>
                    <line x1="12" y1="19" x2="12" y2="22"/>
                    <line x1="8" y1="22" x2="16" y2="22"/>
                  </svg>
                </button>
                <button
                  className={`web-search-btn ${webSearchEnabled ? 'active' : ''}`}
                  onClick={() => setWebSearchEnabled(!webSearchEnabled)}
                  disabled={isCurrentSessionStreaming || !currentSessionHash}
                  title={webSearchEnabled ? "Web Search: ON" : "Web Search: OFF"}
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <circle cx="12" cy="12" r="10" />
                    <line x1="2" y1="12" x2="22" y2="12" />
                    <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
                  </svg>
                </button>
                <button
                  className={`auto-speak-btn ${autoSpeakEnabled ? 'active' : ''}`}
                  onClick={() => {
                    const nextVal = !autoSpeakEnabled;
                    setAutoSpeakEnabled(nextVal);
                    localStorage.setItem('mentor_auto_speak', String(nextVal));
                    if (!nextVal && audioPlayerRef.current) {
                      audioPlayerRef.current.stop();
                    }
                  }}
                  disabled={!currentSessionHash}
                  title={autoSpeakEnabled ? "Auto-Speak: ON" : "Auto-Speak: OFF"}
                >
                  {autoSpeakEnabled ? (
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M11 5L6 9H2v6h4l5 4V5z"/>
                      <path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>
                      <path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>
                    </svg>
                  ) : (
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                      <path d="M11 5L6 9H2v6h4l5 4V5z"/>
                      <line x1="23" y1="9" x2="17" y2="15"/>
                      <line x1="17" y1="9" x2="23" y2="15"/>
                    </svg>
                  )}
                </button>
                <button
                  className="push-btn"
                  onClick={async () => {
                    await subscribeUserToPush();
                    alert("Push Notifications Enabled!");
                  }}
                  title="Enable Mentor Notifications"
                >
                  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"></path>
                    <path d="M13.73 21a2 2 0 0 1-3.46 0"></path>
                  </svg>
                </button>
                {isCurrentSessionStreaming ? (
                  <button
                    className="stop-btn"
                    onClick={handleStopMessage}
                    title="Stop generating"
                  >
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                      <rect x="7" y="7" width="10" height="10" rx="1.5" />
                    </svg>
                  </button>
                ) : (
                  <button
                    className="send-btn"
                    onClick={handleSendMessage}
                    disabled={!inputValue.trim() || !currentSessionHash}
                  >
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                      <line x1="22" y1="2" x2="11" y2="13"/>
                      <polygon points="22 2 15 22 11 13 2 9 22 2"/>
                    </svg>
                  </button>
                )}
              </>
            )}
          </div>
        </div>
          </>
      </main>
    </div>
  );
}
