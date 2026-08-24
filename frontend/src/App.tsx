import React, { useState, useEffect, useRef, useCallback } from 'react';
import { subscribeUserToPush, getNotificationPermissionStatus } from './utils/push';
import { CalendarView } from './components/Calendar';
import { RoutineSettings } from './components/RoutineSettings';
import { API_BASE } from './config';
import { fetchJsonWithRetry, fetchWithRetry, getErrorMessage } from './utils/apiClient';
import { parseMarkdown } from './utils/markdown';
import { AudioQueuePlayer, filterTextForTTS, detectSentences } from './utils/audioPlayer';
import type {
  ChatSession, Message, MemoryItem, MemoryState, StreamState,
  CognitiveProfileData, ReflectionData, GoalData, VoiceInfo, ResearchPlan
} from './types';
import MessageItem from './components/chat/MessageItem';
import ChatInput from './components/chat/ChatInput';
import { ToastStack, type ToastMessage } from './components/Toast';
import Sidebar from './components/layout/Sidebar';
import { MentorDirectivesBanner } from './components/MentorDirectivesBanner';
import { LifeAuditWizard } from './components/LifeAuditWizard';
import { LifeAuditPromptBanner } from './components/LifeAuditPromptBanner';
import { DailyBriefingCard } from './components/DailyBriefingCard';
import { PasscodeGate } from './components/PasscodeGate';

export default function App() {
  // ── Authentication State ─────────────────────────────────────
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(() => {
    return localStorage.getItem('mentor_authenticated') === 'true';
  });

  // ── Session & History State ──────────────────────────────────
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [currentSessionHash, setCurrentSessionHash] = useState<string>('');
  const [history, setHistory] = useState<Message[]>([]);
  const [tempHistory, setTempHistory] = useState<Message[]>([]);

  // ── Life Audit & Onboarding State ─────────────────────────────
  const [showAuditWizard, setShowAuditWizard] = useState<boolean>(false);
  const [showAuditPrompt, setShowAuditPrompt] = useState<boolean>(false);

  // ── UI State ─────────────────────────────────────────────────
  const [showCalendar, setShowCalendar] = useState<boolean>(false);
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [inputValue, setInputValue] = useState<string>('');
  const [isSidebarOpen, setIsSidebarOpen] = useState<boolean>(false);
  const [isEditingTitle, setIsEditingTitle] = useState<boolean>(false);
  const [editTitleValue, setEditTitleValue] = useState<string>('');
  const [openThoughtIds, setOpenThoughtIds] = useState<Record<number, boolean>>({});
  const [webSearchEnabled, setWebSearchEnabled] = useState<boolean>(false);
  const [deepSearchEnabled, setDeepSearchEnabled] = useState<boolean>(false);
  const userName = 'Hari';

  const userId = 12345;

  // ── Streaming State ──────────────────────────────────────────
  const streamingSessionsRef = useRef<Map<string, StreamState>>(new Map());
  const streamIntervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [streamTick, setStreamTick] = useState<number>(0);

  // ── Feedback State ───────────────────────────────────────────
  const [ratedMessages, setRatedMessages] = useState<Record<string, 'thumbs_up' | 'thumbs_down'>>({});

  // ── Push & Notification State ────────────────────────────────
  const [pushPermission, setPushPermission] = useState<string>(() => getNotificationPermissionStatus());
  const [pushMessage, setPushMessage] = useState<string>('');

  const handleEnablePush = async () => {
    setPushMessage('Connecting to push notification service...');
    const res = await subscribeUserToPush(userId);
    setPushPermission(res.permission);
    setPushMessage(res.message);
  };



  // ── Memory Panel State ───────────────────────────────────────
  const [isMemoryPanelOpen, setIsMemoryPanelOpen] = useState<boolean>(false);
  const [memories, setMemories] = useState<MemoryState>({ stable: [], dynamic: [], pattern: [] });
  const [metaPrompt, setMetaPrompt] = useState<string>('');
  const [interactionCount, setInteractionCount] = useState<number>(0);
  const [editingMemoryId, setEditingMemoryId] = useState<number | null>(null);
  const [editingMemoryContent, setEditingMemoryContent] = useState<string>('');
  const [memoryCollapsedSections, setMemoryCollapsedSections] = useState<Record<string, boolean>>({});

  // ── Voice Recording State ────────────────────────────────────
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [isTranscribing, setIsTranscribing] = useState<boolean>(false);
  const [recordingTime, setRecordingTime] = useState<number>(0);

  // ── TTS State ────────────────────────────────────────────────
  const [autoSpeakEnabled, setAutoSpeakEnabled] = useState<boolean>(() => {
    return localStorage.getItem('mentor_auto_speak') === 'true';
  });
  const [selectedVoice, setSelectedVoice] = useState<string>(() => {
    return localStorage.getItem('mentor_voice') || 'en-US-AvaNeural';
  });
  const [voicesList, setVoicesList] = useState<VoiceInfo[]>([]);
  const [currentlySpeakingIndex, setCurrentlySpeakingIndex] = useState<number | null>(null);
  const [isPlayingSample, setIsPlayingSample] = useState<boolean>(false);

  // ── Cognitive Mirror & Goals State ───────────────────────────
  const [settingsTab, setSettingsTab] = useState<'memory' | 'mirror' | 'routines'>('memory');
  const [mirrorSection, setMirrorSection] = useState<'today' | 'growth' | 'reflections'>('today');
  const [routinesUpdateTick, setRoutinesUpdateTick] = useState<number>(0);
  const [isSeedingProfile, setIsSeedingProfile] = useState<boolean>(false);
  const [cognitiveProfile, setCognitiveProfile] = useState<CognitiveProfileData | null>(null);
  const [reflections, setReflections] = useState<ReflectionData[]>([]);
  const [goals, setGoals] = useState<GoalData[]>([]);
  const [isAddingGoal, setIsAddingGoal] = useState<boolean>(false);
  const [newGoalTitle, setNewGoalTitle] = useState<string>('');
  const [newGoalCategory, setNewGoalCategory] = useState<string>('Personal');
  const [newGoalDueDate, setNewGoalDueDate] = useState<string>('');
  const [newGoalChecklistInput, setNewGoalChecklistInput] = useState<string>('');

  // ── Auto-scroll State ────────────────────────────────────────
  const [showScrollButton, setShowScrollButton] = useState<boolean>(false);

  // ── Refs ─────────────────────────────────────────────────────
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const wakeLockRef = useRef<WakeLockSentinel | null>(null);
  const isNearBottomRef = useRef<boolean>(true);
  const currentSessionHashRef = useRef<string>('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const audioPlayerRef = useRef<AudioQueuePlayer | null>(null);
  const processedLengthRef = useRef<number>(0);
  const toastTimeoutsRef = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());

  const dismissToast = useCallback((id: number) => {
    const timer = toastTimeoutsRef.current.get(id);
    if (timer) {
      clearTimeout(timer);
      toastTimeoutsRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const pushToast = useCallback((text: string, kind: ToastMessage['kind'] = 'error') => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, text, kind }]);
    const timeoutId = setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
      toastTimeoutsRef.current.delete(id);
    }, 5000);
    toastTimeoutsRef.current.set(id, timeoutId);
  }, []);

  useEffect(() => {
    const timeouts = toastTimeoutsRef.current;
    return () => {
      timeouts.forEach((timeoutId) => clearTimeout(timeoutId));
      timeouts.clear();
    };
  }, []);

  const checkAuditStatus = useCallback(async () => {
    try {
      const data = await fetchJsonWithRetry<{ completed: boolean; is_new_user: boolean }>(
        `${API_BASE}/api/audit/status?user_id=${userId}`,
        {},
        { retries: 1 },
      );
      if (!data.completed) {
        if (data.is_new_user) {
          setShowAuditWizard(true);
        } else {
          setShowAuditPrompt(true);
        }
      } else {
        setShowAuditWizard(false);
        setShowAuditPrompt(false);
      }
    } catch (err) {
      console.error('Error checking audit status:', err);
      pushToast(getErrorMessage(err, 'Could not load onboarding status.'));
    }
  }, [userId, pushToast]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    checkAuditStatus();
  }, [checkAuditStatus]);

  // ════════════════════════════════════════════════════════════
  // Cognitive Mirror & Goals API
  // ════════════════════════════════════════════════════════════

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
      .split('\n').map(item => item.trim()).filter(item => item.length > 0)
      .map(text => ({ text, done: false }));
    try {
      const response = await fetch(`${API_BASE}/api/goals`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, title: newGoalTitle.trim(), category: newGoalCategory, due_date: newGoalDueDate, checklist: checklistItems })
      });
      if (response.ok) {
        setNewGoalTitle(''); setNewGoalCategory('Personal'); setNewGoalDueDate(''); setNewGoalChecklistInput('');
        setIsAddingGoal(false); fetchGoals();
      }
    } catch (err) { console.error('Error adding goal:', err); }
  };

  const handleToggleSubtask = async (goalId: number, subtaskIdx: number) => {
    const goal = goals.find(g => g.id === goalId);
    if (!goal) return;
    const updatedChecklist = goal.checklist.map((item, idx) => idx === subtaskIdx ? { ...item, done: !item.done } : item);
    const completedCount = updatedChecklist.filter(item => item.done).length;
    const progress = updatedChecklist.length > 0 ? (completedCount / updatedChecklist.length) : (goal.status === 'completed' ? 1.0 : 0.0);
    const status = progress === 1.0 && updatedChecklist.length > 0 ? 'completed' : 'active';
    try {
      const response = await fetch(`${API_BASE}/api/goals/${goalId}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ progress, status, checklist: updatedChecklist }) });
      if (response.ok) { fetchGoals(); }
    } catch (err) { console.error('Error toggling goal subtask:', err); }
  };

  const handleToggleGoalStatus = async (goalId: number) => {
    const goal = goals.find(g => g.id === goalId);
    if (!goal) return;
    const newStatus = goal.status === 'completed' ? 'active' : 'completed';
    const newProgress = newStatus === 'completed' ? 1.0 : 0.0;
    const updatedChecklist = goal.checklist.map(item => ({ ...item, done: newStatus === 'completed' }));
    try {
      const response = await fetch(`${API_BASE}/api/goals/${goalId}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status: newStatus, progress: newProgress, checklist: updatedChecklist }) });
      if (response.ok) { fetchGoals(); }
    } catch (err) { console.error('Error toggling goal status:', err); }
  };

  const handleDeleteGoal = async (goalId: number) => {
    if (!window.confirm('Delete this goal?')) return;
    try {
      const response = await fetch(`${API_BASE}/api/goals/${goalId}`, { method: 'DELETE' });
      if (response.ok) { fetchGoals(); }
    } catch (err) { console.error('Error deleting goal:', err); }
  };

  // ════════════════════════════════════════════════════════════
  // Audio / TTS
  // ════════════════════════════════════════════════════════════

  useEffect(() => {
    audioPlayerRef.current = new AudioQueuePlayer(() => {
      setCurrentlySpeakingIndex(null);
      setIsPlayingSample(false);
    });
    const fetchVoices = async () => {
      try {
        const response = await fetch(`${API_BASE}/api/audio/voices`);
        if (response.ok) { const data = await response.json(); setVoicesList(data.voices || []); }
      } catch (err) { console.error('Error fetching voices:', err); }
    };
    fetchVoices();
    return () => { if (audioPlayerRef.current) { audioPlayerRef.current.stop(); } };
  }, []);

  const fetchAndQueueSpeech = useCallback(async (text: string) => {
    if (!audioPlayerRef.current) return;
    try {
      const response = await fetch(`${API_BASE}/api/audio/tts?text=${encodeURIComponent(text)}&voice=${selectedVoice}`);
      if (response.ok) { const blob = await response.blob(); audioPlayerRef.current?.queueAudioBlob(blob); }
    } catch (err) { console.error('Error fetching speech chunk:', err); }
  }, [selectedVoice]);

  const processStreamingText = useCallback((rawContent: string, isDone: boolean) => {
    if (!autoSpeakEnabled || !audioPlayerRef.current) return;
    const textToProcess = rawContent.substring(processedLengthRef.current);
    const { sentences, remaining } = detectSentences(textToProcess, isDone);
    if (sentences.length > 0) {
      processedLengthRef.current = rawContent.length - remaining.length;
      sentences.forEach((sentence) => {
        const cleaned = filterTextForTTS(sentence);
        if (cleaned.length > 0) { fetchAndQueueSpeech(cleaned); }
      });
    }
  }, [autoSpeakEnabled, fetchAndQueueSpeech]);

  const handleToggleSpeakMessage = useCallback(async (index: number, content: string) => {
    if (currentlySpeakingIndex === index) {
      if (audioPlayerRef.current) { audioPlayerRef.current.stop(); }
      setCurrentlySpeakingIndex(null);
      return;
    }
    if (audioPlayerRef.current) { audioPlayerRef.current.stop(); }
    setCurrentlySpeakingIndex(index);
    const cleanedText = filterTextForTTS(content);
    if (!cleanedText) { setCurrentlySpeakingIndex(null); return; }
    const { sentences } = detectSentences(cleanedText, true);
    sentences.forEach((sentence) => { if (sentence.trim()) { fetchAndQueueSpeech(sentence); } });
  }, [currentlySpeakingIndex, fetchAndQueueSpeech]);

  const handlePlayVoiceSample = useCallback(async (voiceName: string) => {
    if (isPlayingSample) {
      if (audioPlayerRef.current) { audioPlayerRef.current.stop(); }
      setIsPlayingSample(false);
      return;
    }
    if (audioPlayerRef.current) { audioPlayerRef.current.stop(); }
    setIsPlayingSample(true);
    try {
      const sampleText = "Hello! This is a sample of my voice. How do I sound?";
      const response = await fetch(`${API_BASE}/api/audio/tts?text=${encodeURIComponent(sampleText)}&voice=${voiceName}`);
      if (response.ok) { const blob = await response.blob(); audioPlayerRef.current?.queueAudioBlob(blob); } else { setIsPlayingSample(false); }
    } catch (err) { console.error('Error playing voice sample:', err); setIsPlayingSample(false); }
  }, [isPlayingSample]);

  const handleAutoSpeakToggle = useCallback(() => {
    setAutoSpeakEnabled(prev => {
      const next = !prev;
      localStorage.setItem('mentor_auto_speak', String(next));
      return next;
    });
  }, []);

  const handleVoiceChange = useCallback((voice: string) => {
    setSelectedVoice(voice);
    localStorage.setItem('mentor_voice', voice);
  }, []);

  const playVoiceSample = useCallback(() => {
    handlePlayVoiceSample(selectedVoice);
  }, [selectedVoice, handlePlayVoiceSample]);

  // ════════════════════════════════════════════════════════════
  // Session Management
  // ════════════════════════════════════════════════════════════

  useEffect(() => { currentSessionHashRef.current = currentSessionHash; }, [currentSessionHash]);

  const fetchSessions = useCallback(async (notifyOnError = false) => {
    try {
      const data = await fetchJsonWithRetry<{ sessions?: ChatSession[] }>(
        `${API_BASE}/api/sessions?user_id=${userId}`,
        {},
        { retries: 1 },
      );
      const nextSessions = data.sessions || [];
      setSessions(nextSessions);
      if (nextSessions.length > 0 && !currentSessionHashRef.current) {
        setCurrentSessionHash(nextSessions[0].session_hash);
      }
    } catch (err) {
      console.error('Error fetching sessions:', err);
      if (notifyOnError) {
        pushToast(getErrorMessage(err, 'Could not load chat sessions.'));
      }
    }
  }, [userId, pushToast]);

  // Typewriter interval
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
          const finalContent = stream.rawContent;
          const finalMessage: Message = { role: 'ai', content: finalContent, thought: stream.thought || undefined };
          if (stream.task_proposal) {
            finalMessage.task_proposal = stream.task_proposal;
            finalMessage.task_status = stream.task_proposal.auto_executed ? 'scheduled' : 'pending';
          }
          if (stream.action_bridge) {
            finalMessage.action_bridge = {
              ...stream.action_bridge,
              status: stream.action_bridge.auto_executed ? 'added' : (stream.action_bridge.status || 'pending')
            };
          }
          const isTemp = hash === 'temporary';
          if (isTemp) { setTempHistory((prev) => [...prev, finalMessage]); }
          else {
            if (currentSessionHashRef.current === hash) { setHistory((prev) => [...prev, finalMessage]); }
            fetchSessions(false);
          }
          streamingSessionsRef.current.delete(hash);
          changed = true;
        }
      });
      if (changed) { setStreamTick(t => t + 1); }
    }, 30);
    streamIntervalRef.current = id;
    return () => clearInterval(id);
  }, [fetchSessions]);

  const fetchHistory = useCallback(async (hash: string, notifyOnError = false) => {
    try {
      const data = await fetchJsonWithRetry<{ history?: Message[] }>(
        `${API_BASE}/api/sessions/${hash}/history`,
        {},
        { retries: 1 },
      );
      const serverHistory: Message[] = data.history || [];
      setHistory((prevHistory) => {
        return serverHistory.map((serverMsg, idx) => {
          const prevMsg = prevHistory[idx];

          // Explicit user decisions in local state ('declined', 'scheduled', 'added') MUST override default 'pending'
          const taskStatus = (prevMsg?.task_status && prevMsg.task_status !== 'pending')
            ? prevMsg.task_status
            : (serverMsg.task_status || prevMsg?.task_status);

          const bridgeStatus = (prevMsg?.action_bridge?.status && prevMsg.action_bridge.status !== 'pending')
            ? prevMsg.action_bridge.status
            : (serverMsg.action_bridge?.status || prevMsg?.action_bridge?.status);

          const mergedBridge = serverMsg.action_bridge || prevMsg?.action_bridge;

          return {
            ...serverMsg,
            task_proposal: serverMsg.task_proposal || prevMsg?.task_proposal,
            task_status: taskStatus,
            action_bridge: mergedBridge ? {
              ...mergedBridge,
              status: bridgeStatus || mergedBridge.status || 'pending'
            } : undefined,
          };
        });
      });
    } catch (err) {
      console.error('Error loading history:', err);
      if (notifyOnError) {
        pushToast(getErrorMessage(err, 'Could not load chat history.'));
      }
    }
  }, [pushToast]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    fetchSessions(true);
  }, [fetchSessions]);

  // Periodic polling for proactive intervention messages every 15 seconds
  useEffect(() => {
    if (!currentSessionHash || currentSessionHash === 'temporary') return;
    const interval = setInterval(() => {
      if (streamingSessionsRef.current.size === 0) {
        fetchHistory(currentSessionHash, false);
      }
    }, 15000);
    return () => clearInterval(interval);
  }, [currentSessionHash, fetchHistory]);

  const scrollToBottom = useCallback((force = false) => {
    const container = scrollContainerRef.current;
    if (!container) return;
    if (force || isNearBottomRef.current) {
      requestAnimationFrame(() => {
        container.scrollTo({ top: container.scrollHeight, behavior: force ? 'smooth' : 'auto' });
      });
      setShowScrollButton(false);
    }
  }, []);

  const handleScroll = useCallback(() => {
    const container = scrollContainerRef.current;
    if (!container) return;
    const threshold = 150;
    const isNear = container.scrollHeight - container.scrollTop - container.clientHeight <= threshold;
    isNearBottomRef.current = isNear;
    setShowScrollButton((prev) => (prev !== !isNear ? !isNear : prev));
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setIsEditingTitle(false);
    if (currentSessionHash && currentSessionHash !== 'temporary') { fetchHistory(currentSessionHash, true); }
    isNearBottomRef.current = true;
    setShowScrollButton(false);
    const timer = setTimeout(() => { scrollToBottom(true); }, 100);
    return () => clearTimeout(timer);
  }, [currentSessionHash, fetchHistory, scrollToBottom]);

  useEffect(() => { 
    if (isNearBottomRef.current) {
      scrollToBottom(); 
    }
  }, [history, tempHistory, streamTick, scrollToBottom]);

  const cleanupCurrentIfEmpty = useCallback(() => {
    if (currentSessionHash && currentSessionHash !== 'temporary' && history.length === 0 && !streamingSessionsRef.current.has(currentSessionHash)) {
      const oldHash = currentSessionHash;
      setSessions((prev) => prev.filter((s) => s.session_hash !== oldHash));
      fetch(`${API_BASE}/api/sessions/${oldHash}`, { method: 'DELETE' }).catch((err) => console.error('Error deleting empty session:', err));
    }
  }, [currentSessionHash, history]);

  const handleSwitchSession = useCallback(async (hash: string) => {
    if (hash === currentSessionHash) { setIsSidebarOpen(false); return; }
    cleanupCurrentIfEmpty();
    try {
      await fetchWithRetry(`${API_BASE}/api/sessions/switch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: hash })
      }, { retries: 1 });
      setCurrentSessionHash(hash);
      setIsSidebarOpen(false);
    } catch (err) {
      console.error('Error switching session:', err);
      pushToast(getErrorMessage(err, 'Could not switch to that session.'));
    }
  }, [userId, currentSessionHash, cleanupCurrentIfEmpty, pushToast]);

  const handleNewSession = useCallback(async () => {
    if (currentSessionHash !== 'temporary' && history.length === 0 && !streamingSessionsRef.current.has(currentSessionHash)) {
      setIsSidebarOpen(false);
      if (textareaRef.current) { textareaRef.current.focus(); }
      return;
    }
    try {
      const data = await fetchJsonWithRetry<{ session?: ChatSession }>(
        `${API_BASE}/api/sessions`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ user_id: userId })
        },
        { retries: 1 },
      );
      if (data.session) {
        const createdSession = data.session;
        setSessions((prev) => [createdSession, ...prev]);
        setCurrentSessionHash(createdSession.session_hash);
        setHistory([]);
        setIsSidebarOpen(false);
      }
    } catch (err) {
      console.error('Error creating new session:', err);
      pushToast(getErrorMessage(err, 'Could not start a new session.'));
    }
  }, [userId, currentSessionHash, history, pushToast]);

  const handleNewTemporarySession = useCallback(() => {
    cleanupCurrentIfEmpty();
    setCurrentSessionHash('temporary');
    setTempHistory([]);
    setIsSidebarOpen(false);
  }, [cleanupCurrentIfEmpty]);

  const handleTriggerRoutine = useCallback((hash: string, session: ChatSession) => {
    cleanupCurrentIfEmpty();
    setCurrentSessionHash(hash);
    setSessions((prev) => { if (prev.some((s) => s.session_hash === hash)) return prev; return [session, ...prev]; });
    setIsSidebarOpen(false);
  }, [cleanupCurrentIfEmpty]);

  const handleRenameSession = useCallback(async () => {
    const title = editTitleValue.trim();
    if (!title || currentSessionHash === 'temporary') return;
    try {
      await fetchWithRetry(`${API_BASE}/api/sessions/${currentSessionHash}/rename`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title })
      }, { retries: 1 });
      setSessions((prev) => prev.map((s) => s.session_hash === currentSessionHash ? { ...s, title } : s));
      setIsEditingTitle(false);
    } catch (err) {
      console.error('Error renaming session:', err);
      pushToast(getErrorMessage(err, 'Could not rename this session.'));
    }
  }, [editTitleValue, currentSessionHash, pushToast]);

  const handleDeleteSession = useCallback(async (e: React.MouseEvent, hash: string) => {
    e.stopPropagation();
    if (!window.confirm('Are you sure you want to delete this chat? This will erase all database history and vector memories.')) return;
    try {
      await fetchWithRetry(`${API_BASE}/api/sessions/${hash}`, { method: 'DELETE' }, { retries: 1 });
      setSessions((prev) => {
        const updatedSessions = prev.filter((s) => s.session_hash !== hash);
        if (currentSessionHashRef.current === hash) {
          if (updatedSessions.length > 0) { setCurrentSessionHash(updatedSessions[0].session_hash); }
          else { setCurrentSessionHash('temporary'); setTempHistory([]); }
        }
        return updatedSessions;
      });
    } catch (err) {
      console.error('Error deleting session:', err);
      pushToast(getErrorMessage(err, 'Could not delete this session.'));
    }
  }, [pushToast]);

  // ════════════════════════════════════════════════════════════
  // Chat Send / Stop / Input
  // ════════════════════════════════════════════════════════════

  const handleSendMessage = useCallback(async (customText?: string) => {
    const text = (typeof customText === 'string' ? customText : inputValue).trim();
    if (!text || streamingSessionsRef.current.has(currentSessionHash) || !currentSessionHash) return;
    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';

    if (audioPlayerRef.current) { audioPlayerRef.current.stop(); }
    processedLengthRef.current = 0;
    if (autoSpeakEnabled) { setCurrentlySpeakingIndex(999999); }

    if (isTemp) { setTempHistory((prev) => [...prev, { role: 'user', content: text }]); }
    else { setHistory((prev) => [...prev, { role: 'user', content: text }]); }

    setInputValue('');
    if (textareaRef.current) { textareaRef.current.style.height = 'auto'; }
    setTimeout(() => { scrollToBottom(true); }, 50);

    streamingSessionsRef.current.set(capturedHash, { phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined });
    setStreamTick(t => t + 1);

    try {
      abortControllerRef.current = new AbortController();
      const historyContext = isTemp ? tempHistory.map((m) => ({ role: m.role, content: m.content })) : [];
      const response = await fetchWithRetry(`${API_BASE}/api/chat/stream`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: capturedHash, message: text, chat_history: isTemp ? historyContext : undefined, web_search: webSearchEnabled, deep_search: deepSearchEnabled }),
        signal: abortControllerRef.current.signal,
      }, { retries: 1 });
      if (!response.body) { throw new Error('No readable response body'); }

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

          if (accumulatedText.includes('[RESEARCH_PLAN]')) {
            const planStart = accumulatedText.indexOf('[RESEARCH_PLAN]') + 15;
            const planStr = accumulatedText.substring(planStart).trim();
            if (planStr) {
              try {
                const plan: ResearchPlan = JSON.parse(planStr);
                const stream = streamingSessionsRef.current.get(capturedHash);
                if (stream) {
                  stream.research_plan = plan;
                  stream.research_query = text;
                  stream.isNetworkDone = true;
                  // A plan response has no [CONTENT], so mark phase as streaming to exit thinking
                  stream.phase = 'streaming';
                }
                // Turn off deep search after plan is delivered
                setDeepSearchEnabled(false);
                if (currentSessionHashRef.current === capturedHash) { setStreamTick(t => t + 1); }
              } catch { /* Accumulating — not full JSON yet */ }
            }
            continue;
          }

          if (accumulatedText.includes('[THOUGHT]')) {
            let thoughtEnd = accumulatedText.length;
            if (accumulatedText.includes('[TASK_PROPOSAL]')) { thoughtEnd = accumulatedText.indexOf('[TASK_PROPOSAL]'); }
            else if (accumulatedText.includes('[ACTION_BRIDGE]')) { thoughtEnd = accumulatedText.indexOf('[ACTION_BRIDGE]'); }
            else if (accumulatedText.includes('[CONTENT]')) { thoughtEnd = accumulatedText.indexOf('[CONTENT]'); }
            stream.thought = accumulatedText.substring(accumulatedText.indexOf('[THOUGHT]') + 9, thoughtEnd).trim();
          }
          if (accumulatedText.includes('[TASK_PROPOSAL]')) {
            const proposalStart = accumulatedText.indexOf('[TASK_PROPOSAL]') + 15;
            let proposalEnd = accumulatedText.length;
            if (accumulatedText.includes('[ACTION_BRIDGE]')) { proposalEnd = accumulatedText.indexOf('[ACTION_BRIDGE]'); }
            else if (accumulatedText.includes('[CONTENT]')) { proposalEnd = accumulatedText.indexOf('[CONTENT]'); }
            const proposalStr = accumulatedText.substring(proposalStart, proposalEnd).trim();
            if (proposalStr.endsWith('}')) { try { stream.task_proposal = JSON.parse(proposalStr); } catch { /* Not fully streamed yet */ } }
          }
          if (accumulatedText.includes('[ACTION_BRIDGE]')) {
            const bridgeStart = accumulatedText.indexOf('[ACTION_BRIDGE]') + 15;
            let bridgeEnd = accumulatedText.length;
            if (accumulatedText.includes('[CONTENT]')) { bridgeEnd = accumulatedText.indexOf('[CONTENT]'); }
            const bridgeStr = accumulatedText.substring(bridgeStart, bridgeEnd).trim();
            if (bridgeStr.endsWith('}')) {
              try {
                const parsed = JSON.parse(bridgeStr);
                stream.action_bridge = {
                  core_desire: parsed.core_desire,
                  suggested_goal_title: parsed.suggested_goal_title,
                  category: parsed.category,
                  auto_executed: parsed.auto_executed,
                  status: parsed.auto_executed ? 'added' : 'pending'
                };
              } catch { /* Not fully streamed yet */ }
            }
          }
          if (accumulatedText.includes('[CONTENT]')) { stream.rawContent = accumulatedText.substring(accumulatedText.indexOf('[CONTENT]') + 9); stream.phase = 'streaming'; }
          else if (!accumulatedText.includes('[THOUGHT]') && !accumulatedText.includes('[TASK_PROPOSAL]') && !accumulatedText.includes('[ACTION_BRIDGE]')) { stream.rawContent = accumulatedText; stream.phase = 'streaming'; }

          processStreamingText(stream.rawContent, false);
          if (currentSessionHashRef.current === capturedHash) { setStreamTick(t => t + 1); }
        }
      }

      const stream = streamingSessionsRef.current.get(capturedHash);
      if (stream) {
        const finalContent = stream.rawContent || accumulatedText;
        stream.rawContent = finalContent;
        stream.isNetworkDone = true;
        processStreamingText(finalContent, true);
      }
    } catch (err: unknown) {
      const error = err as Error;
      if (error.name === 'AbortError') { streamingSessionsRef.current.delete(capturedHash); setStreamTick(t => t + 1); return; }
      console.error('Error in chat stream:', err);
      pushToast(getErrorMessage(err, 'Connection lost while streaming. Please retry.'));
      const errMsg: Message = { role: 'ai', content: 'Sorry, I lost my connection. Please check if the backend is running.' };
      if (isTemp) { setTempHistory((prev) => [...prev, errMsg]); }
      else if (currentSessionHashRef.current === capturedHash) { setHistory((prev) => [...prev, errMsg]); }
      streamingSessionsRef.current.delete(capturedHash);
      setStreamTick(t => t + 1);
    }
  }, [inputValue, currentSessionHash, tempHistory, userId, scrollToBottom, webSearchEnabled, deepSearchEnabled, autoSpeakEnabled, processStreamingText, pushToast]);

  // ════════════════════════════════════════════════════════════
  // Deep Research Execution
  // ════════════════════════════════════════════════════════════

  const handleProceedResearch = useCallback(async (plan: ResearchPlan, query: string) => {
    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';

    // Remove the pending plan message from history and add a user marker
    const updateFn = isTemp ? setTempHistory : setHistory;
    updateFn(prev => prev.filter(m => !m.research_plan));

    if (audioPlayerRef.current) { audioPlayerRef.current.stop(); }
    processedLengthRef.current = 0;

    streamingSessionsRef.current.set(capturedHash, { phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined });
    setStreamTick(t => t + 1);
    setTimeout(() => { scrollToBottom(true); }, 50);

    try {
      abortControllerRef.current = new AbortController();
      const response = await fetchWithRetry(`${API_BASE}/api/chat/research_execute`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: capturedHash, query, plan }),
        signal: abortControllerRef.current.signal,
      }, { retries: 1 });
      if (!response.body) { throw new Error('No readable response body'); }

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
          if (accumulatedText.includes('[THOUGHT]')) {
            let thoughtEnd = accumulatedText.length;
            if (accumulatedText.includes('[CONTENT]')) { thoughtEnd = accumulatedText.indexOf('[CONTENT]'); }
            stream.thought = accumulatedText.substring(accumulatedText.indexOf('[THOUGHT]') + 9, thoughtEnd).trim();
          }
          if (accumulatedText.includes('[CONTENT]')) { stream.rawContent = accumulatedText.substring(accumulatedText.indexOf('[CONTENT]') + 9); stream.phase = 'streaming'; }
          else if (!accumulatedText.includes('[THOUGHT]')) { stream.rawContent = accumulatedText; stream.phase = 'streaming'; }
          processStreamingText(stream.rawContent, false);
          if (currentSessionHashRef.current === capturedHash) { setStreamTick(t => t + 1); }
        }
      }
      const stream = streamingSessionsRef.current.get(capturedHash);
      if (stream) { stream.isNetworkDone = true; processStreamingText(stream.rawContent, true); }
    } catch (err: unknown) {
      const error = err as Error;
      if (error.name === 'AbortError') { streamingSessionsRef.current.delete(capturedHash); setStreamTick(t => t + 1); return; }
      console.error('Error in research stream:', err);
      pushToast(getErrorMessage(err, 'Deep Research connection lost. Please retry.'));
      streamingSessionsRef.current.delete(capturedHash);
      setStreamTick(t => t + 1);
    }
  }, [currentSessionHash, userId, scrollToBottom, processStreamingText, pushToast]);


  const handleStopMessage = useCallback(async () => {
    if (!currentSessionHash) return;
    abortControllerRef.current?.abort();
    const isTemp = currentSessionHash === 'temporary';
    if (isTemp) {
      setTempHistory(prev => {
        if (prev.length > 0 && prev[prev.length - 1].role === 'user') { const lastUserMsg = prev[prev.length - 1].content; setInputValue(lastUserMsg); return prev.slice(0, -1); }
        return prev;
      });
    } else {
      setHistory(prev => {
        if (prev.length > 0 && prev[prev.length - 1].role === 'user') { const lastUserMsg = prev[prev.length - 1].content; setInputValue(lastUserMsg); return prev.slice(0, -1); }
        return prev;
      });
      try { await fetch(`${API_BASE}/api/sessions/${currentSessionHash}/revert`, { method: 'POST' }); } catch (err) { console.error('Error reverting chat on backend:', err); }
    }
    setTimeout(() => { if (textareaRef.current) { textareaRef.current.style.height = 'auto'; textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`; } }, 0);
  }, [currentSessionHash]);

  const handleInputChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInputValue(e.target.value);
    if (textareaRef.current) { textareaRef.current.style.height = 'auto'; textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`; }
  }, []);

  const handleKeyDown = useCallback((e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSendMessage(); }
  }, [handleSendMessage]);

  // ════════════════════════════════════════════════════════════
  // Voice Recording
  // ════════════════════════════════════════════════════════════

  const startRecording = useCallback(async () => {
    try {
      if ('wakeLock' in navigator) {
        try {
          wakeLockRef.current = await navigator.wakeLock.request('screen');
        } catch (err) { console.error('Wake Lock request failed', err); }
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : MediaRecorder.isTypeSupported('audio/ogg;codecs=opus') ? 'audio/ogg;codecs=opus' : 'audio/wav';
      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];
      recorder.ondataavailable = (e: BlobEvent) => { if (e.data.size > 0) { audioChunksRef.current.push(e.data); } };
      recorder.onstop = () => { stream.getTracks().forEach((track) => track.stop()); };
      recorder.start(); setIsRecording(true); setRecordingTime(0);
      recordingTimerRef.current = setInterval(() => { setRecordingTime((prev) => prev + 1); }, 1000);
    } catch (err) { console.error('Microphone access denied or unavailable:', err); alert('Could not access your microphone. Please allow microphone permissions and try again.'); }
  }, []);

  const cancelRecording = useCallback(() => {
    if (wakeLockRef.current) { wakeLockRef.current.release(); wakeLockRef.current = null; }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.onstop = () => { mediaRecorderRef.current?.stream?.getTracks().forEach((t) => t.stop()); };
      mediaRecorderRef.current.stop();
    }
    if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
    audioChunksRef.current = []; setIsRecording(false); setRecordingTime(0);
  }, []);

  const stopAndTranscribe = useCallback(async () => {
    if (wakeLockRef.current) { wakeLockRef.current.release(); wakeLockRef.current = null; }
    if (!mediaRecorderRef.current || mediaRecorderRef.current.state === 'inactive') return;
    if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
    const audioBlob = await new Promise<Blob>((resolve) => {
      const recorder = mediaRecorderRef.current!;
      recorder.onstop = () => { recorder.stream?.getTracks().forEach((t) => t.stop()); const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType }); resolve(blob); };
      recorder.stop();
    });
    setIsRecording(false); setRecordingTime(0); audioChunksRef.current = [];
    setIsTranscribing(true);
    try {
      const ext = audioBlob.type.includes('webm') ? 'webm' : audioBlob.type.includes('ogg') ? 'ogg' : 'wav';
      const formData = new FormData();
      formData.append('file', audioBlob, `recording.${ext}`);
      const response = await fetch(`${API_BASE}/api/audio/transcribe`, { method: 'POST', body: formData });
      if (!response.ok) { const errData = await response.json().catch(() => ({ detail: 'Unknown error' })); throw new Error(errData.detail || `Server error ${response.status}`); }
      const data = await response.json();
      const transcribedText = data.text?.trim() || '';
      if (transcribedText) {
        setInputValue(prev => prev ? `${prev} ${transcribedText}` : transcribedText);
      } else { alert('No speech was detected in the recording. Please try again.'); }
    } catch (err: unknown) { const error = err as Error; console.error('Transcription error:', err); alert(`Transcription failed: ${error.message}`); }
    finally { setIsTranscribing(false); }
  }, []);

  useEffect(() => {
    return () => {
      if (wakeLockRef.current) { wakeLockRef.current.release(); wakeLockRef.current = null; }
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') { mediaRecorderRef.current.stop(); }
    };
  }, []);

  // ════════════════════════════════════════════════════════════
  // Feedback & Thoughts
  // ════════════════════════════════════════════════════════════

  const toggleThought = useCallback((index: number) => {
    setOpenThoughtIds((prev) => ({ ...prev, [index]: !prev[index] }));
  }, []);

  const handleFeedback = useCallback(async (msgIndex: number, rating: 'thumbs_up' | 'thumbs_down') => {
    const messages = currentSessionHash === 'temporary' ? tempHistory : history;
    const aiMsg = messages[msgIndex];
    if (!aiMsg || aiMsg.role !== 'ai') return;
    let userMsg = '';
    for (let i = msgIndex - 1; i >= 0; i--) { if (messages[i].role === 'user') { userMsg = messages[i].content; break; } }
    const ratingKey = `${currentSessionHash}-${msgIndex}`;
    if (ratedMessages[ratingKey] === rating) return;
    setRatedMessages((prev) => ({ ...prev, [ratingKey]: rating }));
    try {
      await fetch(`${API_BASE}/api/feedback`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ user_id: userId, session_hash: currentSessionHash, user_message: userMsg, ai_response: aiMsg.content, rating }) });
    } catch (err) { console.error('Error submitting feedback:', err); }
  }, [currentSessionHash, tempHistory, history, ratedMessages, userId]);

  // ════════════════════════════════════════════════════════════
  // Memory Panel
  // ════════════════════════════════════════════════════════════

  const fetchMemories = async () => {
    try {
      const response = await fetch(`${API_BASE}/api/memories?user_id=${userId}`);
      if (response.ok) { const data = await response.json(); setMemories(data.memories || { stable: [], dynamic: [], pattern: [] }); setMetaPrompt(data.meta_prompt || ''); setInteractionCount(data.interaction_count || 0); }
    } catch (err) { console.error('Error fetching memories:', err); }
  };

  const openMemoryPanel = (tab: 'memory' | 'mirror' = 'memory') => {
    fetchMemories(); setSettingsTab(tab);
    if (tab === 'mirror') { fetchCognitiveProfile(); fetchReflections(); fetchGoals(); }
    setIsMemoryPanelOpen(true);
  };

  const handleSeedProfile = async () => {
    setIsSeedingProfile(true);
    try { const response = await fetch(`${API_BASE}/api/profile/cognitive/seed?user_id=${userId}`, { method: 'POST' }); if (response.ok) { await fetchCognitiveProfile(); await fetchReflections(); await fetchGoals(); } }
    catch (err) { console.error('Error seeding cognitive profile:', err); }
    finally { setIsSeedingProfile(false); }
  };

  const handleDeleteMemory = async (memoryId: number) => {
    try {
      const response = await fetch(`${API_BASE}/api/memories/${memoryId}`, { method: 'DELETE' });
      if (response.ok) { setMemories((prev) => ({ stable: prev.stable.filter((m) => m.id !== memoryId), dynamic: prev.dynamic.filter((m) => m.id !== memoryId), pattern: prev.pattern.filter((m) => m.id !== memoryId) })); }
    } catch (err) { console.error('Error deleting memory:', err); }
  };

  const handleUpdateMemory = async (memoryId: number) => {
    if (!editingMemoryContent.trim()) return;
    try {
      const response = await fetch(`${API_BASE}/api/memories/${memoryId}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ content: editingMemoryContent.trim() }) });
      if (response.ok) {
        setMemories((prev) => ({ stable: prev.stable.map((m) => m.id === memoryId ? { ...m, content: editingMemoryContent.trim() } : m), dynamic: prev.dynamic.map((m) => m.id === memoryId ? { ...m, content: editingMemoryContent.trim() } : m), pattern: prev.pattern.map((m) => m.id === memoryId ? { ...m, content: editingMemoryContent.trim() } : m) }));
        setEditingMemoryId(null); setEditingMemoryContent('');
      }
    } catch (err) { console.error('Error updating memory:', err); }
  };

  const handleSaveMetaPrompt = async () => {
    try { await fetch(`${API_BASE}/api/profile/meta?user_id=${userId}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ meta_prompt: metaPrompt }) }); }
    catch (err) { console.error('Error saving meta prompt:', err); }
  };

  const toggleMemorySection = (section: string) => {
    setMemoryCollapsedSections((prev) => ({ ...prev, [section]: !prev[section] }));
  };

  const renderMemorySection = (title: string, type: string, items: MemoryItem[], icon: React.ReactNode) => (
    <div className="memory-section" key={type}>
      <div className="memory-section-header" onClick={() => toggleMemorySection(type)}>
        <span className="memory-section-icon">{icon}</span>
        <span className="memory-section-title">{title}</span>
        <span className="memory-section-count">{items.length}</span>
        <span className={`memory-section-arrow ${memoryCollapsedSections[type] ? '' : 'open'}`}>
          <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="m6 9 6 6 6-6" /></svg>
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
                    <input type="text" className="memory-edit-input" value={editingMemoryContent} onChange={(e) => setEditingMemoryContent(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') handleUpdateMemory(m.id); if (e.key === 'Escape') { setEditingMemoryId(null); setEditingMemoryContent(''); } }} autoFocus />
                    <button className="memory-action-btn save" onClick={() => handleUpdateMemory(m.id)} title="Save"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><polyline points="20 6 9 17 4 12" /></svg></button>
                    <button className="memory-action-btn cancel" onClick={() => { setEditingMemoryId(null); setEditingMemoryContent(''); }} title="Cancel"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg></button>
                  </div>
                ) : (
                  <>
                    <div className="memory-item-content">{m.content}</div>
                    <div className="memory-item-meta">
                      <span className="memory-confidence" title="Confidence">{Math.round(m.confidence * 100)}%</span>
                      <button className="memory-action-btn edit" onClick={() => { setEditingMemoryId(m.id); setEditingMemoryContent(m.content); }} title="Edit"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" /></svg></button>
                      <button className="memory-action-btn delete" onClick={() => handleDeleteMemory(m.id)} title="Delete"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polyline points="3 6 5 6 21 6" /><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" /></svg></button>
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

  // ════════════════════════════════════════════════════════════
  // Cognitive Mirror Render
  // ════════════════════════════════════════════════════════════

  const renderCognitiveMirror = () => {
    const profile = {
      mindset: cognitiveProfile?.mindset || 'Not yet analyzed. Chat with your mentor to build your profile.',
      capabilities: { strengths: cognitiveProfile?.capabilities?.strengths || [], emerging_skills: cognitiveProfile?.capabilities?.emerging_skills || [], friction_points: cognitiveProfile?.capabilities?.friction_points || [] },
      cognitive_style: { abstraction_level: cognitiveProfile?.cognitive_style?.abstraction_level ?? 0.5, problem_solving_style: cognitiveProfile?.cognitive_style?.problem_solving_style || 'unclassified', motivation_profile: cognitiveProfile?.cognitive_style?.motivation_profile || 'unclassified' },
      coaching_strategy: cognitiveProfile?.coaching_strategy || '',
      probing_questions: cognitiveProfile?.probing_questions || [],
      life_balance: cognitiveProfile?.life_balance || { Career: 70, Health: 65, Mindset: 75, Habits: 60, Relationships: 70 },
      last_updated: cognitiveProfile?.last_updated || ''
    };

    return (
      <div className="mirror-dashboard">
        <div className="mirror-header">
          <div className="mirror-title-section">
            <h2 className="mirror-dashboard-title">Cognitive Mirror & Growth</h2>
            <p className="mirror-subtitle">Built by your AI Mentor from your chats &mdash; and used to personalize every response.</p>
          </div>
          <div className="mirror-header-actions">
            <button className="seed-profile-btn" onClick={handleSeedProfile} disabled={isSeedingProfile} title="Analyze all past chats to build your cognitive profile">
              {isSeedingProfile ? (<><span className="seed-spinner" /> Analyzing...</>) : (<><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" style={{ marginRight: '6px', verticalAlign: '-1px' }}><path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0 1 18.8-4.3M22 12.5a10 10 0 0 1-18.8 4.2" /></svg>Analyze Past Chats</>)}
            </button>
            <button className="add-goal-btn-header" onClick={() => setIsAddingGoal(true)}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" style={{ marginRight: '6px' }}><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>Add Goal
            </button>
          </div>
        </div>

        <div className="mirror-metrics-row">
          <div className="metric-card"><div className="metric-num">{goals.filter(g => g.status === 'completed').length}</div><div className="metric-label">Completed Goals</div></div>
          <div className="metric-card"><div className="metric-num">{goals.filter(g => g.status === 'active').length}</div><div className="metric-label">Active Focuses</div></div>
          <div className="metric-card"><div className="metric-num">{reflections.length}</div><div className="metric-label">Mentoring Milestones</div></div>
          <div className="metric-card"><div className="metric-num">{profile.cognitive_style.problem_solving_style !== 'unclassified' ? 'Active' : 'Analyzing'}</div><div className="metric-label">Profile Status</div></div>
        </div>

        <div className="mirror-section-tabs">
          <button type="button" className={`mirror-section-tab ${mirrorSection === 'today' ? 'active' : ''}`} onClick={() => setMirrorSection('today')}>Today &amp; Goals</button>
          <button type="button" className={`mirror-section-tab ${mirrorSection === 'growth' ? 'active' : ''}`} onClick={() => setMirrorSection('growth')}>Your Growth</button>
          <button type="button" className={`mirror-section-tab ${mirrorSection === 'reflections' ? 'active' : ''}`} onClick={() => setMirrorSection('reflections')}>Reflections &amp; Timeline</button>
        </div>

        {mirrorSection === 'growth' && (
          <div className="mirror-section-panel mirror-growth-grid">
            <div className="dashboard-card life-balance-card">
              <div className="card-header-with-icon">
                <span className="card-icon">
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                    <circle cx="12" cy="12" r="10" />
                    <polygon points="12 6 12 12 16 14" />
                  </svg>
                </span>
                <h3>Life Balance & Momentum</h3>
              </div>
              <div className="card-body">
                {Object.entries(profile.life_balance).map(([dim, score]) => (
                  <div key={dim} style={{ marginBottom: '10px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '13px', marginBottom: '4px', fontWeight: 500 }}>
                      <span>{dim}</span>
                      <span style={{ color: score >= 75 ? '#10b981' : score >= 60 ? '#6366f1' : '#f59e0b' }}>{score}%</span>
                    </div>
                    <div style={{ background: 'rgba(255,255,255,0.06)', borderRadius: '4px', height: '6px', overflow: 'hidden' }}>
                      <div style={{ width: `${score}%`, background: score >= 75 ? 'linear-gradient(90deg, #10b981, #34d399)' : score >= 60 ? 'linear-gradient(90deg, #6366f1, #818cf8)' : 'linear-gradient(90deg, #f59e0b, #fbbf24)', height: '100%', borderRadius: '4px', transition: 'width 0.5s ease' }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="dashboard-card mindset-card">
              <div className="card-header-with-icon"><span className="card-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" /><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" /></svg></span><h3>Current Psychological Mindset</h3></div>
              <div className="card-body"><p className="mindset-text">{profile.mindset || 'AI is observing your chat style to evaluate motivators and focus barriers.'}</p>
                {profile.coaching_strategy && (<div className="coaching-strategy-box"><span className="strategy-tag">AI Coaching Playbook</span><p className="strategy-text">{profile.coaching_strategy}</p></div>)}
              </div>
            </div>
            <div className="dashboard-card capabilities-card">
              <div className="card-header-with-icon"><span className="card-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10" /><circle cx="12" cy="12" r="6" /><circle cx="12" cy="12" r="2" /></svg></span><h3>Aptitude & Capability Matrix</h3></div>
              <div className="card-body">
                <div className="matrix-section"><span className="matrix-label strengths">Inferred Strengths (Where you are better)</span>{profile.capabilities.strengths.length === 0 ? (<div className="empty-badge-text">Share your work patterns to map strengths</div>) : (<div className="badge-grid">{profile.capabilities.strengths.map((str, idx) => (<span key={idx} className="strength-badge">✓ {str}</span>))}</div>)}</div>
                <div className="matrix-section"><span className="matrix-label emerging">Emerging Capabilities (What you can do)</span>{profile.capabilities.emerging_skills.length === 0 ? (<div className="empty-badge-text">Developing skills will appear here</div>) : (<div className="badge-grid">{profile.capabilities.emerging_skills.map((skill, idx) => (<span key={idx} className="skill-badge">● {skill}</span>))}</div>)}</div>
                <div className="matrix-section"><span className="matrix-label friction">Friction points (Growth barriers)</span>{profile.capabilities.friction_points.length === 0 ? (<div className="empty-badge-text">Friction points & blockers analyzed by AI</div>) : (<div className="badge-grid">{profile.capabilities.friction_points.map((fric, idx) => (<span key={idx} className="friction-badge"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" style={{ marginRight: '4px', verticalAlign: '-1px' }}><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z" /><line x1="12" y1="9" x2="12" y2="13" /><line x1="12" y1="17" x2="12.01" y2="17" /></svg>{fric}</span>))}</div>)}</div>
              </div>
            </div>
            <div className="dashboard-card cognitive-styles-card">
              <div className="card-header-with-icon"><span className="card-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="18" y1="20" x2="18" y2="10" /><line x1="12" y1="20" x2="12" y2="4" /><line x1="6" y1="20" x2="6" y2="14" /></svg></span><h3>Mental Processing & Cognitive Styles</h3></div>
              <div className="card-body">
                <div className="style-gauge-group"><div className="gauge-label-row"><span>Abstraction Level</span><span className="gauge-val-text">{profile.cognitive_style.abstraction_level > 0.7 ? 'Conceptual / Systems' : profile.cognitive_style.abstraction_level < 0.3 ? 'Detail / Syntax' : 'Balanced'}</span></div><div className="slider-track"><div className="slider-pointer abstraction" style={{ left: `${(profile.cognitive_style.abstraction_level ?? 0.5) * 100}%` }} /><div className="slider-labels"><span>Concrete Syntax</span><span>System Architecture</span></div></div></div>
                <div className="style-meta-row"><div className="meta-item"><span className="meta-label">Problem-Solving Style</span><span className="meta-val capitalize">{profile.cognitive_style.problem_solving_style || 'Analyzing'}</span></div><div className="meta-item"><span className="meta-label">Motivation Profile</span><span className="meta-val capitalize">{profile.cognitive_style.motivation_profile || 'Analyzing'}</span></div></div>
              </div>
            </div>
          </div>
        )}

        {mirrorSection === 'today' && (
          <div className="mirror-section-panel">
            <p className="mirror-section-hint">Your mentor actively reads these goals and action plans and uses them to guide you in every chat.</p>
            <div className="dashboard-card goals-list-card">
              <div className="card-header-with-icon"><span className="card-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" /></svg></span><h3>Action Plan & Focus Goals</h3></div>
              <div className="card-body scrollable-goals">
                {goals.length === 0 ? (<div className="empty-state"><p>No active goals yet. Add one manually or chat with the AI Mentor to auto-extract action goals.</p></div>) : (
                  goals.map((goal) => (
                    <div key={goal.id} className={`goal-card-item ${goal.status}`}>
                      <div className="goal-card-top"><div className="goal-title-wrapper"><input type="checkbox" checked={goal.status === 'completed'} onChange={() => handleToggleGoalStatus(goal.id)} className="goal-main-checkbox" /><div><h4 className="goal-item-title">{goal.title}</h4><span className={`goal-cat-tag ${goal.category.toLowerCase()}`}>{goal.category}</span>{goal.due_date && (<span className="goal-due-date"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '4px', verticalAlign: '-1px' }}><rect x="3" y="4" width="18" height="18" rx="2" ry="2" /><line x1="16" y1="2" x2="16" y2="6" /><line x1="8" y1="2" x2="8" y2="6" /><line x1="3" y1="10" x2="21" y2="10" /></svg>Due: {goal.due_date}</span>)}</div></div><button className="delete-goal-btn" onClick={() => handleDeleteGoal(goal.id)} title="Delete Goal"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg></button></div>
                      <div className="goal-progress-section"><div className="goal-progress-bar-container"><div className="goal-progress-bar-fill" style={{ width: `${goal.progress * 100}%` }} /></div><span className="goal-progress-percent">{Math.round(goal.progress * 100)}%</span></div>
                      {goal.checklist && goal.checklist.length > 0 && (<div className="goal-checklist-items">{goal.checklist.map((sub, sIdx) => (<label key={sIdx} className="subtask-checkbox-label"><input type="checkbox" checked={sub.done} onChange={() => handleToggleSubtask(goal.id, sIdx)} /><span className={sub.done ? 'completed-text' : ''}>{sub.text}</span></label>))}</div>)}
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        {mirrorSection === 'reflections' && (
          <div className="mirror-section-panel">
            <p className="mirror-section-hint">These reflections form your growth timeline. Your mentor uses them to remember your journey and keep continuity.</p>
            <div className="dashboard-card reflections-timeline-card">
              <div className="card-header-with-icon"><span className="card-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="4" width="18" height="18" rx="2" ry="2" /><line x1="16" y1="2" x2="16" y2="6" /><line x1="8" y1="2" x2="8" y2="6" /><line x1="3" y1="10" x2="21" y2="10" /></svg></span><h3>Mentor Reflection Logs & Timeline</h3></div>
              <div className="card-body scrollable-reflections">
                {reflections.length === 0 ? (<div className="empty-state"><p>Milestones and breakthroughs analyzed during your idle periods will be logged here.</p></div>) : (
                  <div className="timeline-container">{reflections.map((ref) => (<div key={ref.id} className="timeline-node"><div className="timeline-dot" /><div className="timeline-content-box"><span className="timeline-date">{new Date(ref.created_at.replace(' ', 'T') + 'Z').toLocaleDateString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</span><h4 className="timeline-insights-title">Session Key Takeaways & Milestones</h4><div className="timeline-body-text">{ref.key_insights.split('\n').map((line, lIdx) => (<p key={lIdx} style={{ margin: '4px 0' }}>{line}</p>))}</div></div></div>))}</div>
                )}
              </div>
            </div>
          </div>
        )}

        {isAddingGoal && (
          <div className="modal-backdrop" onClick={() => setIsAddingGoal(false)}>
            <div className="goal-modal-container" onClick={(e) => e.stopPropagation()}>
              <div className="modal-header"><h3>Add New Focus Goal</h3><button className="modal-close" onClick={() => setIsAddingGoal(false)}>✕</button></div>
              <form onSubmit={handleAddGoalSubmit} className="goal-modal-form">
                <div className="form-group"><label>Goal Title</label><input type="text" placeholder="e.g. Design modular database services" value={newGoalTitle} onChange={(e) => setNewGoalTitle(e.target.value)} required /></div>
                <div className="form-row"><div className="form-group"><label>Category</label><select value={newGoalCategory} onChange={(e) => setNewGoalCategory(e.target.value)}><option value="Learning">Learning</option><option value="Career">Career</option><option value="Health">Health</option><option value="Personal">Personal</option></select></div><div className="form-group"><label>Due Date</label><input type="date" value={newGoalDueDate} onChange={(e) => setNewGoalDueDate(e.target.value)} /></div></div>
                <div className="form-group"><label>Checklist Tasks (one task per line)</label><textarea rows={4} placeholder={"e.g.\nWrite schema migrations\nTest relationships\nExport test seed data"} value={newGoalChecklistInput} onChange={(e) => setNewGoalChecklistInput(e.target.value)} /></div>
                <div className="modal-footer"><button type="button" className="cancel-btn" onClick={() => setIsAddingGoal(false)}>Cancel</button><button type="submit" className="save-btn" disabled={!newGoalTitle.trim()}>Create Goal</button></div>
              </form>
            </div>
          </div>
        )}
      </div>
    );
  };

  // ════════════════════════════════════════════════════════════
  // Derived State for Render
  // ════════════════════════════════════════════════════════════

  const activeSession = sessions.find((s) => s.session_hash === currentSessionHash);
  const currentMessages = currentSessionHash === 'temporary' ? tempHistory : history;
  // eslint-disable-next-line react-hooks/refs
  const currentStream = streamingSessionsRef.current.get(currentSessionHash);
  const isCurrentSessionStreaming = !!currentStream;

  const updateMessageStatusOnServer = async (index: number, task_status?: string, action_bridge_status?: string) => {
    if (!currentSessionHash || currentSessionHash === 'temporary') return;
    const msg = currentMessages[index];
    try {
      const res = await fetch(`${API_BASE}/api/messages/status`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_hash: currentSessionHash,
          message_id: msg?.id,
          message_index: index,
          task_status,
          action_bridge_status
        })
      });
      if (!res.ok) {
        console.warn('Failed to persist message status to server:', res.status);
      }
    } catch (err) {
      console.error('Failed to sync message status to server:', err);
    }
  };

  const handleApproveTask = async (index: number) => {
    const msg = currentMessages[index];
    if (!msg || !msg.task_proposal) return;
    try {
      const response = await fetch(`${API_BASE}/api/tasks/`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ user_id: userId, title: msg.task_proposal.title, description: msg.task_proposal.description, schedule_time: msg.task_proposal.schedule_time, context: `Session: ${currentSessionHash}, Context: Auto-extracted from chat.` }) });
      if (response.ok) {
        const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
        updateFn(prev => { const newArr = [...prev]; newArr[index] = { ...newArr[index], task_status: 'scheduled' }; return newArr; });
        updateMessageStatusOnServer(index, 'scheduled');
      }
    } catch (err) { console.error('Failed to schedule task:', err); }
  };

  const handleDeclineTask = (index: number) => {
    const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
    updateFn(prev => { const newArr = [...prev]; newArr[index] = { ...newArr[index], task_status: 'declined' }; return newArr; });
    updateMessageStatusOnServer(index, 'declined');
  };

  const handleApproveActionBridge = async (index: number) => {
    const msg = currentMessages[index];
    if (!msg || !msg.action_bridge) return;
    try {
      const response = await fetch(`${API_BASE}/api/profile/goals`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          user_id: userId,
          title: msg.action_bridge.suggested_goal_title,
          category: 'Personal',
          due_date: '',
          checklist: [{ text: msg.action_bridge.core_desire, done: false }]
        })
      });
      if (response.ok) {
        fetchGoals();
        const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
        updateFn(prev => {
          const newArr = [...prev];
          if (newArr[index] && newArr[index].action_bridge) {
            newArr[index] = {
              ...newArr[index],
              action_bridge: { ...newArr[index].action_bridge!, status: 'added' }
            };
          }
          return newArr;
        });
        updateMessageStatusOnServer(index, undefined, 'added');
      }
    } catch (err) {
      console.error('Failed to add goal from action bridge:', err);
    }
  };

  const handleDeclineActionBridge = (index: number) => {
    const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
    updateFn(prev => {
      const newArr = [...prev];
      if (newArr[index] && newArr[index].action_bridge) {
        newArr[index] = {
          ...newArr[index],
          action_bridge: { ...newArr[index].action_bridge!, status: 'declined' }
        };
      }
      return newArr;
    });
    updateMessageStatusOnServer(index, undefined, 'declined');
  };

  const startRenameMode = () => {
    if (currentSessionHash === 'temporary') return;
    setEditTitleValue(activeSession?.title || '');
    setIsEditingTitle(true);
  };

  const handleRenameSubmit = () => {
    const newTitle = editTitleValue.trim();
    const currentTitle = activeSession?.title || '';
    if (!newTitle || newTitle === currentTitle) { setIsEditingTitle(false); return; }
    handleRenameSession();
  };

  // ════════════════════════════════════════════════════════════
  // RENDER
  // ════════════════════════════════════════════════════════════

  if (!isAuthenticated) {
    return <PasscodeGate onSuccess={() => setIsAuthenticated(true)} />;
  }

  return (
    <div className="app-container">
      <ToastStack items={toasts} onDismiss={dismissToast} />
      {/* ── Sidebar ── */}
      <Sidebar
        sessions={sessions}
        currentSessionHash={currentSessionHash}
        isSidebarOpen={isSidebarOpen}
        routinesUpdateTick={routinesUpdateTick}
        userId={userId}
        onCloseSidebar={() => setIsSidebarOpen(false)}
        onToggleSidebar={() => setIsSidebarOpen(!isSidebarOpen)}
        onSwitchSession={handleSwitchSession}
        onNewSession={handleNewSession}
        onNewTemporarySession={handleNewTemporarySession}
        onDeleteSession={handleDeleteSession}
        onOpenMemoryPanel={() => openMemoryPanel()}
        onOpenLifeAudit={() => setShowAuditWizard(true)}
        onToggleCalendar={() => setShowCalendar(!showCalendar)}
        onTriggerRoutine={handleTriggerRoutine}
      />

      {/* ── Settings Page (Memory / Cognitive Mirror / Custom Features) ── */}
      {isMemoryPanelOpen && (
        <div className="settings-page">
          <div className="settings-page-header">
            <button className="settings-back-btn" onClick={() => setIsMemoryPanelOpen(false)} aria-label="Back to chat">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"><line x1="19" y1="12" x2="5" y2="12" /><polyline points="12 19 5 12 12 5" /></svg>
              <span className="settings-back-label">Chat</span>
            </button>
            <h2 className="settings-page-title">
              {settingsTab === 'memory' ? 'Memory & Voice' : settingsTab === 'mirror' ? 'Cognitive Mirror' : 'Custom Features'}
            </h2>
            <span className="settings-header-spacer" />
          </div>

          <div className="settings-tab-bar">
            <button className={`settings-tab-btn ${settingsTab === 'memory' ? 'active' : ''}`} onClick={() => setSettingsTab('memory')}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '6px', verticalAlign: '-2px' }}><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" /><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" /></svg>
              Memory & Voice
            </button>
            <button className={`settings-tab-btn ${settingsTab === 'mirror' ? 'active' : ''}`} onClick={() => { setSettingsTab('mirror'); fetchCognitiveProfile(); fetchReflections(); fetchGoals(); }}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '6px', verticalAlign: '-2px' }}><circle cx="12" cy="12" r="10" /><path d="M12 2a14.5 14.5 0 0 0 0 20M12 2a14.5 14.5 0 0 1 0 20" /></svg>
              Cognitive Mirror
            </button>
            <button className={`settings-tab-btn ${settingsTab === 'routines' ? 'active' : ''}`} onClick={() => setSettingsTab('routines')}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '6px', verticalAlign: '-2px' }}><rect x="3" y="3" width="18" height="18" rx="2" /><path d="M21 12H3M12 3v18" /></svg>
              Custom Features
            </button>
          </div>

          <div className="settings-page-content">
            {settingsTab === 'memory' && (
              <>
                <div className="memory-meta-section">
                  <label className="memory-meta-label">Adaptive Style Notes</label>
                  <p className="memory-meta-desc">How the AI adjusts its communication style based on your interactions.</p>
                  <textarea className="memory-meta-textarea" value={metaPrompt} onChange={(e) => setMetaPrompt(e.target.value)} rows={4} placeholder="No style notes learned yet..." />
                  <button className="memory-save-btn" onClick={handleSaveMetaPrompt}>Save Notes</button>
                </div>
                <div className="memory-meta-section voice-settings-section">
                  <label className="memory-meta-label">Voice Settings</label>
                  <p className="memory-meta-desc">Select your preferred English female voice and play a preview sample.</p>
                  <div className="voice-selector-wrapper">
                    <select className="voice-select" value={selectedVoice} onChange={(e) => handleVoiceChange(e.target.value)}>
                      {voicesList.map((v) => (<option key={v.ShortName} value={v.ShortName}>{v.FriendlyName} ({v.Locale})</option>))}
                    </select>
                    <button className={`btn-play-preview ${isPlayingSample ? 'playing' : ''}`} onClick={playVoiceSample} disabled={isPlayingSample}>{isPlayingSample ? 'Playing...' : 'Play Preview'}</button>
                  </div>
                </div>
                <div className="memory-meta-section auto-speak-section">
                  <div className="auto-speak-left"><label className="memory-meta-label">Auto Speak Responses</label><p className="memory-meta-desc">Read incoming AI responses aloud automatically using text-to-speech.</p></div>
                  <label className="switch"><input type="checkbox" checked={autoSpeakEnabled} onChange={handleAutoSpeakToggle} /><span className="slider round"></span></label>
                </div>
                <div className="memory-meta-section auto-speak-section">
                  <div className="auto-speak-left">
                    <label className="memory-meta-label">Push Notifications</label>
                    <p className="memory-meta-desc">Enable scheduled check-ins and mentor notifications on your device.</p>
                  </div>
                  <div className="push-status-wrapper" style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '6px' }}>
                    {pushPermission === 'granted' ? (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span className="status-chip active" style={{ padding: '4px 10px', borderRadius: '12px', background: 'rgba(16, 185, 129, 0.15)', color: '#10b981', fontSize: '12px', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          ✓ Notifications Active
                        </span>
                        <button className="btn-enable-push" onClick={handleEnablePush} style={{ padding: '4px 8px', fontSize: '11px', background: 'rgba(255, 255, 255, 0.08)', border: '1px solid rgba(255, 255, 255, 0.15)' }} title="Re-send subscription to server">
                          Re-sync
                        </button>
                      </div>
                    ) : (
                      <button className="btn-enable-push" onClick={handleEnablePush}>
                        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '6px', verticalAlign: '-2px' }}>
                          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9m11 13a3 3 0 0 1-6 0" />
                        </svg>
                        {pushPermission === 'denied' ? 'Permission Denied' : 'Enable Notifications'}
                      </button>
                    )}
                  </div>
                </div>
                {pushMessage && (
                  <div className="push-message-banner" style={{ padding: '8px 12px', borderRadius: '8px', background: pushPermission === 'granted' ? 'rgba(16, 185, 129, 0.1)' : 'rgba(239, 68, 68, 0.1)', color: pushPermission === 'granted' ? '#10b981' : '#f87171', fontSize: '12px', marginTop: '6px' }}>
                    {pushMessage}
                  </div>
                )}
                {pushPermission === 'denied' && (
                  <div className="push-hint-box" style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.08)', fontSize: '12px', color: 'rgba(255,255,255,0.7)', marginTop: '8px', lineHeight: 1.4 }}>
                    💡 <strong>iPhone / iOS Notice:</strong> Notifications are blocked in your browser settings. To enable proactive check-ins, open iOS <em>Settings &gt; Notifications &gt; Mentor AI</em> and select <em>Allow Notifications</em>.
                  </div>
                )}
                <div className="memory-meta-section"><span className="memory-interaction-count">{interactionCount} total interactions</span></div>
                <div className="memory-sections-container">
                  {renderMemorySection('Core Context', 'stable', memories.stable, (<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" /><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" /></svg>))}
                  {renderMemorySection('Current Situation', 'dynamic', memories.dynamic, (<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10" /><circle cx="12" cy="12" r="6" /><circle cx="12" cy="12" r="2" /></svg>))}
                  {renderMemorySection('Communication Patterns', 'pattern', memories.pattern, (<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></svg>))}
                </div>
              </>
            )}

            {settingsTab === 'mirror' && (
              <div className="settings-mirror-container">{renderCognitiveMirror()}</div>
            )}

            {settingsTab === 'routines' && (
              <RoutineSettings
                userId={userId}
                onTriggerRoutine={handleTriggerRoutine}
                onClose={() => { setIsMemoryPanelOpen(false); setRoutinesUpdateTick(t => t + 1); }}
              />
            )}
          </div>
        </div>
      )}

      {/* ── Calendar Overlay ── */}
      {showCalendar && (
        <div className="memory-panel-overlay" onClick={() => setShowCalendar(false)}>
          <div className="memory-panel" onClick={(e) => e.stopPropagation()}>
            <div className="memory-panel-header">
              <h2 className="memory-panel-title">
                <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ marginRight: '8px', verticalAlign: '-3px' }}><rect x="3" y="4" width="18" height="18" rx="2" ry="2" /><line x1="16" y1="2" x2="16" y2="6" /><line x1="8" y1="2" x2="8" y2="6" /><line x1="3" y1="10" x2="21" y2="10" /></svg>
                Scheduled Check-ins
              </h2>
              <button className="memory-close-btn" onClick={() => setShowCalendar(false)}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
              </button>
            </div>
            <CalendarView />
          </div>
        </div>
      )}

      {/* ── Main Chat Workspace ── */}
      <main className="chat-space">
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
                <input type="text" className="rename-input" value={editTitleValue} onChange={(e) => setEditTitleValue(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter') handleRenameSubmit(); if (e.key === 'Escape') setIsEditingTitle(false); }} autoFocus />
                <button className="rename-confirm-btn" onClick={handleRenameSubmit}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><polyline points="20 6 9 17 4 12" /></svg></button>
                <button className="rename-cancel-btn" onClick={() => setIsEditingTitle(false)}><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg></button>
              </div>
            ) : (
              <div className="active-chat-title-row">
                <span className="active-chat-title" onDoubleClick={startRenameMode}>
                  {currentSessionHash === 'temporary' ? 'Temporary Space (Memory Only)' : (activeSession ? activeSession.title : 'Chat')}
                </span>
                {currentSessionHash !== 'temporary' && (
                  <div className="active-chat-actions">
                    <button className="new-chat-top-btn" onClick={handleNewSession} title="Start New Chat">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" /></svg>
                      <span className="btn-label">New Chat</span>
                    </button>
                    <button className="rename-toggle-btn secondary" onClick={startRenameMode} title="Rename Chat">
                      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" /></svg>
                    </button>
                  </div>
                )}
                {currentSessionHash === 'temporary' && (<span className="temp-chat-badge">Temporary</span>)}
              </div>
            )}
          </div>
        </header>

        {/* Mentor Authority Status & Directives Banner */}
        <MentorDirectivesBanner userId={userId} onSendMessage={handleSendMessage} />

        {/* Daily Progress Briefing (uses the backend daily analysis) */}
        <DailyBriefingCard userId={userId} onActionAccepted={fetchGoals} onNotify={pushToast} />

        {/* Life Audit Prompt Banner for existing users */}
        {showAuditPrompt && (
          <LifeAuditPromptBanner onStartAudit={() => setShowAuditWizard(true)} />
        )}

        {/* Life Audit Wizard Overlay Modal */}
        {showAuditWizard && (
          <LifeAuditWizard
            userId={userId}
            isModal={true}
            onComplete={() => {
              setShowAuditWizard(false);
              setShowAuditPrompt(false);
              checkAuditStatus();
            }}
            onClose={() => setShowAuditWizard(false)}
          />
        )}

        <div className="messages-container" ref={scrollContainerRef} onScroll={handleScroll}>
          {currentMessages.length === 0 && !isCurrentSessionStreaming ? (
            <div className="welcome-screen">
              <div className="welcome-logo">
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2">
                  <path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z" />
                  <path d="M12 16v-4" /><path d="M12 8h.01" />
                </svg>
              </div>
              <h2 className="welcome-title">
                {currentSessionHash === 'temporary' ? 'Temporary AI Mentoring' : `Hey ${userName}, I'm your AI Mentor`}
              </h2>
              <p className="welcome-desc">
                {currentSessionHash === 'temporary'
                  ? "This conversation is held in temporary memory. Nothing you say here will be saved to your permanent history."
                  : "What's on your mind today? Ask questions, brainstorm ideas, or review your focus goals."}
              </p>
              {currentSessionHash !== 'temporary' && (
                <div className="welcome-starter-chips" style={{ display: 'flex', flexWrap: 'wrap', gap: '10px', justifyContent: 'center', marginTop: '20px', maxWidth: '560px' }}>
                  <button className="welcome-chip" onClick={() => handleSendMessage("Help me structure my main focus goals for today.")} style={{ padding: '8px 14px', borderRadius: '20px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', color: '#e2e8f0', fontSize: '13px', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '6px', transition: 'all 0.2s ease' }}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#818cf8" strokeWidth="2"><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></svg>
                    Structure today's focus
                  </button>
                  <button className="welcome-chip" onClick={() => handleSendMessage("Let's review my active goals and habits.")} style={{ padding: '8px 14px', borderRadius: '20px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', color: '#e2e8f0', fontSize: '13px', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '6px', transition: 'all 0.2s ease' }}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#34d399" strokeWidth="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" /><polyline points="22 4 12 14.01 9 11.01" /></svg>
                    Review focus goals
                  </button>
                  <button className="welcome-chip" onClick={() => handleSendMessage("Remind me to check in tonight at 8 PM for an evening review.")} style={{ padding: '8px 14px', borderRadius: '20px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)', color: '#e2e8f0', fontSize: '13px', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: '6px', transition: 'all 0.2s ease' }}>
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#f59e0b" strokeWidth="2"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9m11 13a3 3 0 0 1-6 0" /></svg>
                    Set evening check-in
                  </button>
                </div>
              )}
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
                  onApproveActionBridge={handleApproveActionBridge}
                  onDeclineActionBridge={handleDeclineActionBridge}
                  onActionClick={(action, msgIndex) => {
                    // Just send the action as a message and update status to hide buttons
                    handleSendMessage(`[Check-in Response] ${action}`);
                    const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
                    updateFn(prev => { const newArr = [...prev]; newArr[msgIndex] = { ...newArr[msgIndex], task_status: 'responded' }; return newArr; });
                    updateMessageStatusOnServer(msgIndex, 'responded');
                  }}
                />
              ))}

              {/* Streaming UI */}
              {isCurrentSessionStreaming && currentStream && (
                <div className="message-row ai">
                  <div className="message-bubble">
                    {/* Research Plan Approval Card */}
                    {currentStream.research_plan && (
                      <div className="research-plan-card">
                        <div className="research-plan-header">
                          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                            <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/>
                            <polyline points="3.27 6.96 12 12.01 20.73 6.96"/>
                            <line x1="12" y1="22.08" x2="12" y2="12"/>
                          </svg>
                          <span>Deep Research Plan</span>
                        </div>
                        <div className="research-plan-body">
                          <h4 className="research-plan-title">{currentStream.research_plan.title}</h4>
                          <p className="research-plan-summary">{currentStream.research_plan.summary}</p>
                          <div className="research-plan-queries">
                            <span className="research-queries-label">Search Queries:</span>
                            <ul className="research-query-list">
                              {currentStream.research_plan.sub_queries.map((q, i) => (
                                <li key={i}><span className="query-index">{i + 1}.</span> {q}</li>
                              ))}
                            </ul>
                          </div>
                        </div>
                        <div className="research-plan-actions">
                          <button
                            className="research-proceed-btn"
                            onClick={() => {
                              const plan = currentStream.research_plan!;
                              const query = currentStream.research_query || '';
                              streamingSessionsRef.current.delete(currentSessionHash);
                              setStreamTick(t => t + 1);
                              handleProceedResearch(plan, query);
                            }}
                          >
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                              <polygon points="5 3 19 12 5 21 5 3"/>
                            </svg>
                            Proceed with Research
                          </button>
                          <button
                            className="research-cancel-btn"
                            onClick={() => {
                              streamingSessionsRef.current.delete(currentSessionHash);
                              setStreamTick(t => t + 1);
                            }}
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}

                    {!currentStream.research_plan && (
                      <>
                        {currentStream.phase === 'thinking' && !currentStream.thought && (
                          <div className="thinking-indicator">
                            <svg className="thinking-brain" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" /><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" /></svg>
                            <span className="thinking-text">Generating research plan</span>
                            <span className="thinking-dots"><span>.</span><span>.</span><span>.</span></span>
                          </div>
                        )}
                        {currentStream.thought && (
                          <div className="thought-log-container">
                            <div className="thought-log-header" onClick={() => toggleThought(999999)}>
                              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96-.44 2.5 2.5 0 0 1 0-3.12 3 3 0 0 1 0-3.88 2.5 2.5 0 0 1 0-3.12A2.5 2.5 0 0 1 9.5 2Z" /><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96-.44 2.5 2.5 0 0 0 0-3.12 3 3 0 0 0 0-3.88 2.5 2.5 0 0 0 0-3.12A2.5 2.5 0 0 0 14.5 2Z" /></svg>
                              Internal Monologue
                              <span className={`thought-log-arrow ${openThoughtIds[999999] !== false ? 'open' : ''}`}><svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="m6 9 6 6 6-6" /></svg></span>
                            </div>
                            {openThoughtIds[999999] !== false && (<div className="thought-log-body">{currentStream.thought}</div>)}
                          </div>
                        )}
                        {currentStream.task_proposal && (
                          <div className="task-proposal-card">
                            <div className="task-proposal-header"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg><span>Schedule Reminder?</span></div>
                            <div className="task-proposal-body"><strong>{currentStream.task_proposal.title}</strong></div>
                          </div>
                        )}
                        {currentStream.displayedContent && parseMarkdown(currentStream.displayedContent)}
                        {currentStream.phase === 'streaming' && <span className="typing-cursor" />}
                        {currentStream.displayedContent && (
                          <div className="feedback-row">
                            <button className={`feedback-btn speak ${currentlySpeakingIndex === 999999 ? 'active-speech' : ''}`} onClick={() => { if (currentlySpeakingIndex === 999999) { if (audioPlayerRef.current) audioPlayerRef.current.stop(); setCurrentlySpeakingIndex(null); } else { handleToggleSpeakMessage(999999, currentStream.rawContent); } }} title={currentlySpeakingIndex === 999999 ? "Stop speaking" : "Speak response"}>
                              {currentlySpeakingIndex === 999999 ? (<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="speaking-wave-icon"><rect x="6" y="6" width="12" height="12" rx="2" /></svg>) : (<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M11 5L6 9H2v6h4l5 4V5z" /><path d="M15.54 8.46a5 5 0 0 1 0 7.07" /><path d="M19.07 4.93a10 10 0 0 1 0 14.14" /></svg>)}
                            </button>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
          <div ref={messagesEndRef} />
        </div>

        {showScrollButton && (
          <button className="scroll-to-bottom-btn" onClick={() => { isNearBottomRef.current = true; scrollToBottom(true); }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 5v14M19 12l-7 7-7-7" />
            </svg>
          </button>
        )}

        <ChatInput
          inputValue={inputValue}
          isRecording={isRecording}
          isTranscribing={isTranscribing}
          recordingTime={recordingTime}
          isStreaming={isCurrentSessionStreaming}
          currentSessionHash={currentSessionHash}
          webSearchEnabled={webSearchEnabled}
          deepSearchEnabled={deepSearchEnabled}
          onInputChange={handleInputChange}
          onKeyDown={handleKeyDown}
          onSend={handleSendMessage}
          onStop={handleStopMessage}
          onStartRecording={startRecording}
          onCancelRecording={cancelRecording}
          onStopAndTranscribe={stopAndTranscribe}
          onToggleWebSearch={() => { setWebSearchEnabled(!webSearchEnabled); setDeepSearchEnabled(false); }}
          onToggleDeepSearch={() => { setDeepSearchEnabled(!deepSearchEnabled); setWebSearchEnabled(false); }}
          textareaRef={textareaRef}
        />
      </main>
    </div>
  );
}
