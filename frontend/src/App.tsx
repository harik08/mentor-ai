import React, { useState, useEffect, useRef, useCallback } from 'react';
import { API_BASE } from './config';
import { fetchJsonWithRetry, fetchWithRetry, getErrorMessage } from './utils/apiClient';
import { filterTextForTTS, detectSentences } from './utils/audioPlayer';
import {
  DeviceSpeechEngine,
  ServerSpeechEngine,
  isDeviceSpeechSupported,
  type SpeechSink,
} from './utils/speech';
import type {
  ChatSession, Message, ResearchPlan
} from './types';
import MessageItem from './components/chat/MessageItem';
import StreamingMessage from './components/chat/StreamingMessage';
import { Composer } from './components/chat/Composer';
import { ToastStack, type ToastMessage } from './components/Toast';
import Sidebar from './components/layout/Sidebar';
import { MentorDirectivesBanner } from './components/MentorDirectivesBanner';
import { LifeAuditWizard } from './components/LifeAuditWizard';
import { LifeAuditPromptBanner } from './components/LifeAuditPromptBanner';
import { DailyBriefingCard } from './components/DailyBriefingCard';
import { PasscodeGate } from './components/PasscodeGate';
import { useStream } from './context/StreamContext';
import { useMediaQuery } from './hooks/useMediaQuery';
import { AppShell } from './components/layout/AppShell';
import { ChatHeader } from './components/layout/ChatHeader';
import { SettingsDialog } from './components/settings/SettingsDialog';
import type { SettingsSectionId } from './components/settings/SettingsNav';
import { useSettings } from './hooks/useSettings';
import { useHotkeys } from './hooks/useHotkeys';
import { WelcomeScreen } from './components/chat/WelcomeScreen';
import { CommandPalette } from './components/layout/CommandPalette';
import { ShortcutsDialog } from './components/layout/ShortcutsDialog';
import CalendarDialog from './components/Calendar';

export default function App() {
  const streamApi = useStream();
  const {
    autoSpeak: autoSpeakEnabled,
    autoSpeakProactiveOnly,
    selectedVoice,
    speechEngine,
    deviceVoiceURI,
    speechRate,
    speechPitch,
  } = useSettings();

  // ── Responsive Layout & Shell State ──────────────────────────
  const isDesktop = useMediaQuery('(min-width: 768px)');
  const isMobile = !isDesktop;
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(() => {
    return localStorage.getItem('mentor_sidebar_collapsed') === 'true';
  });
  const [isMobileDrawerOpen, setIsMobileDrawerOpen] = useState<boolean>(false);
  const [isScrolled, setIsScrolled] = useState<boolean>(false);
  const [showRenameModal, setShowRenameModal] = useState<boolean>(false);
  const [renameTargetSession, setRenameTargetSession] = useState<{ hash: string; title: string } | null>(null);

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
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [inputValue, setInputValue] = useState<string>('');
  const [editTitleValue, setEditTitleValue] = useState<string>('');
  const [openThoughtIds, setOpenThoughtIds] = useState<Record<number, boolean>>({});
  const [webSearchEnabled, setWebSearchEnabled] = useState<boolean>(false);
  const [deepSearchEnabled, setDeepSearchEnabled] = useState<boolean>(false);
  const userName = 'Hari';

  const userId = 12345;

  // ── Feedback State ───────────────────────────────────────────
  const [ratedMessages, setRatedMessages] = useState<Record<string, 'thumbs_up' | 'thumbs_down'>>({});



  // ── Unified Settings State ───────────────────────────────────
  const [settingsOpen, setSettingsOpen] = useState<boolean>(false);
  const [settingsSection, setSettingsSection] = useState<SettingsSectionId>('general');
  const [calendarOpen, setCalendarOpen] = useState<boolean>(false);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState<boolean>(false);
  const [shortcutsOpen, setShortcutsOpen] = useState<boolean>(false);

  const openSettings = useCallback((section: SettingsSectionId = 'general') => {
    setSettingsSection(section);
    setSettingsOpen(true);
  }, []);

  const handleClearAllChats = useCallback(() => {
    setSessions([]);
    setHistory([]);
    setTempHistory([]);
    setCurrentSessionHash('');
    localStorage.removeItem('mentor_sessions');
    localStorage.removeItem('mentor_current_session');
  }, []);

  // ── Voice Recording State ────────────────────────────────────
  const [isRecording, setIsRecording] = useState<boolean>(false);
  const [isTranscribing, setIsTranscribing] = useState<boolean>(false);
  const [recordingTime, setRecordingTime] = useState<number>(0);

  // ── TTS State ────────────────────────────────────────────────
  const [currentlySpeakingIndex, setCurrentlySpeakingIndex] = useState<number | null>(null);

  // ── Routines & UI State ──────────────────────────────────────
  const [routinesUpdateTick, setRoutinesUpdateTick] = useState<number>(0);
  const [showScrollButton, setShowScrollButton] = useState<boolean>(false);

  // ── Refs ─────────────────────────────────────────────────────
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const wakeLockRef = useRef<WakeLockSentinel | null>(null);
  const isNearBottomRef = useRef<boolean>(true);
  const currentSessionHashRef = useRef<string>('');
  const preTemporaryHashRef = useRef<string>('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const speechRef = useRef<SpeechSink | null>(null);
  const spokenProactiveRef = useRef<Set<string>>(new Set());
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
  // Audio / TTS
  // ════════════════════════════════════════════════════════════

  useEffect(() => {
    const handleEnded = () => setCurrentlySpeakingIndex(null);
    const handleError = (message: string) => pushToast(message, 'info');

    let engine: SpeechSink;
    if (speechEngine === 'device' && isDeviceSpeechSupported()) {
      const device = new DeviceSpeechEngine(handleEnded, handleError);
      device.setPrefs({ voiceURI: deviceVoiceURI, rate: speechRate, pitch: speechPitch, volume: 1 });
      engine = device;
    } else {
      engine = new ServerSpeechEngine(API_BASE, selectedVoice, handleEnded, handleError);
    }
    speechRef.current = engine;

    // iOS refuses to speak until speak() has been called once inside a user gesture.
    const prime = () => engine.primeOnce();
    window.addEventListener('pointerdown', prime);
    window.addEventListener('keydown', prime);

    return () => {
      window.removeEventListener('pointerdown', prime);
      window.removeEventListener('keydown', prime);
      engine.stop();
      if (engine instanceof DeviceSpeechEngine) engine.dispose();
      speechRef.current = null;
    };
  }, [speechEngine, deviceVoiceURI, speechRate, speechPitch, selectedVoice, pushToast]);

  // Global Hotkeys (Alt + C or Cmd/Ctrl + Shift + C for Calendar Hub)
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.altKey && e.key.toLowerCase() === 'c') || ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'c')) {
        e.preventDefault();
        setCalendarOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const speakText = useCallback((text: string) => {
    const cleaned = filterTextForTTS(text);
    if (cleaned) speechRef.current?.speak(cleaned);
  }, []);

  useEffect(() => {
    processedLengthRef.current = 0;
    if (!autoSpeakEnabled) speechRef.current?.stop();
  }, [autoSpeakEnabled]);

  const processStreamingText = useCallback((rawContent: string, isDone: boolean) => {
    if (!autoSpeakEnabled || autoSpeakProactiveOnly || !speechRef.current) return;
    const textToProcess = rawContent.substring(processedLengthRef.current);
    const { sentences, remaining } = detectSentences(textToProcess, isDone);
    if (sentences.length > 0) {
      processedLengthRef.current = rawContent.length - remaining.length;
      sentences.forEach((sentence) => speakText(sentence));
    }
  }, [autoSpeakEnabled, autoSpeakProactiveOnly, speakText]);

  useEffect(() => {
    if (!autoSpeakEnabled || !speechRef.current) return;
    const last = history[history.length - 1];
    if (!last || last.role !== 'ai' || !last.is_proactive) return;
    const key = `${currentSessionHash}:${history.length - 1}`;
    if (spokenProactiveRef.current.has(key)) return;
    spokenProactiveRef.current.add(key);
    const { sentences } = detectSentences(filterTextForTTS(last.content), true);
    sentences.forEach((s) => { if (s.trim()) speakText(s); });
  }, [history, autoSpeakEnabled, currentSessionHash, speakText]);

  const handleToggleSpeakMessage = useCallback((index: number, content: string) => {
    // This runs from a click, so it also satisfies the iOS gesture requirement.
    speechRef.current?.primeOnce();
    if (currentlySpeakingIndex === index) {
      speechRef.current?.stop();
      setCurrentlySpeakingIndex(null);
      return;
    }
    speechRef.current?.stop();
    const cleanedText = filterTextForTTS(content);
    if (!cleanedText) { setCurrentlySpeakingIndex(null); return; }
    setCurrentlySpeakingIndex(index);
    const { sentences } = detectSentences(cleanedText, true);
    sentences.forEach((sentence) => { if (sentence.trim()) speechRef.current?.speak(sentence); });
  }, [currentlySpeakingIndex]);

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
            } : undefined
          };
        });
      });
    } catch (err) {
      console.error('Error fetching history:', err);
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
      if (!streamApi.isStreaming(currentSessionHash)) {
        fetchHistory(currentSessionHash, false);
      }
    }, 15000);
    return () => clearInterval(interval);
  }, [currentSessionHash, fetchHistory, streamApi]);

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
    setIsScrolled(container.scrollTop > 8);
    const threshold = 150;
    const isNear = container.scrollHeight - container.scrollTop - container.clientHeight <= threshold;
    isNearBottomRef.current = isNear;
    setShowScrollButton((prev) => (prev !== !isNear ? !isNear : prev));
  }, []);

  const handleToggleSidebar = useCallback(() => {
    if (isMobile) {
      setIsMobileDrawerOpen((prev) => !prev);
    } else {
      setIsSidebarCollapsed((prev) => {
        const next = !prev;
        localStorage.setItem('mentor_sidebar_collapsed', String(next));
        return next;
      });
    }
  }, [isMobile]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (currentSessionHash && currentSessionHash !== 'temporary') { void fetchHistory(currentSessionHash, true); }
    isNearBottomRef.current = true;
    setShowScrollButton(false);
    const timer = setTimeout(() => { scrollToBottom(true); }, 100);
    return () => clearTimeout(timer);
  }, [currentSessionHash, fetchHistory, scrollToBottom]);

  useEffect(() => { 
    if (isNearBottomRef.current) {
      scrollToBottom(); 
    }
  }, [history, tempHistory, scrollToBottom]);

  const cleanupCurrentIfEmpty = useCallback(() => {
    if (currentSessionHash && currentSessionHash !== 'temporary' && history.length === 0 && !streamApi.isStreaming(currentSessionHash)) {
      const oldHash = currentSessionHash;
      setSessions((prev) => prev.filter((s) => s.session_hash !== oldHash));
      fetch(`${API_BASE}/api/sessions/${oldHash}`, { method: 'DELETE' }).catch((err) => console.error('Error deleting empty session:', err));
    }
  }, [currentSessionHash, history, streamApi]);

  const handleSwitchSession = useCallback(async (hash: string) => {
    if (hash === currentSessionHash) { setIsMobileDrawerOpen(false); return; }
    cleanupCurrentIfEmpty();
    try {
      await fetchWithRetry(`${API_BASE}/api/sessions/switch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: hash })
      }, { retries: 1 });
      setCurrentSessionHash(hash);
      setIsMobileDrawerOpen(false);
    } catch (err) {
      console.error('Error switching session:', err);
      pushToast(getErrorMessage(err, 'Could not switch to that session.'));
    }
  }, [userId, currentSessionHash, cleanupCurrentIfEmpty, pushToast]);

  const handleNewSession = useCallback(async () => {
    if (currentSessionHash !== 'temporary' && history.length === 0 && !streamApi.isStreaming(currentSessionHash)) {
      setIsMobileDrawerOpen(false);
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
        setIsMobileDrawerOpen(false);
      }
    } catch (err) {
      console.error('Error creating new session:', err);
      pushToast(getErrorMessage(err, 'Could not start a new session.'));
    }
  }, [userId, currentSessionHash, history, pushToast, streamApi]);

  const handleNewTemporarySession = useCallback(() => {
    cleanupCurrentIfEmpty();
    setCurrentSessionHash('temporary');
    setTempHistory([]);
    setIsMobileDrawerOpen(false);
  }, [cleanupCurrentIfEmpty]);

  const handleToggleTemporary = useCallback(() => {
    if (currentSessionHash === 'temporary') {
      const target = preTemporaryHashRef.current || sessions[0]?.session_hash || '';
      setTempHistory([]);
      streamApi.clear('temporary');
      if (target) {
        handleSwitchSession(target);
      } else {
        handleNewSession();
      }
      preTemporaryHashRef.current = '';
      return;
    }
    preTemporaryHashRef.current = currentSessionHash;
    handleNewTemporarySession();
  }, [currentSessionHash, sessions, streamApi, handleSwitchSession, handleNewSession, handleNewTemporarySession]);

  const handleTriggerRoutine = useCallback((hash: string, session: ChatSession) => {
    cleanupCurrentIfEmpty();
    setCurrentSessionHash(hash);
    setSessions((prev) => { if (prev.some((s) => s.session_hash === hash)) return prev; return [session, ...prev]; });
    setIsMobileDrawerOpen(false);
  }, [cleanupCurrentIfEmpty]);

  const handleRenameSession = useCallback(async (targetHash?: string, customTitle?: string) => {
    const hash = targetHash || currentSessionHash;
    const title = (customTitle !== undefined ? customTitle : editTitleValue).trim();
    if (!title || hash === 'temporary') return;
    try {
      await fetchWithRetry(`${API_BASE}/api/sessions/${hash}/rename`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title })
      }, { retries: 1 });
      setSessions((prev) => prev.map((s) => s.session_hash === hash ? { ...s, title } : s));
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

  const handleStreamComplete = useCallback((finalMessage: Message) => {
    const isTemp = currentSessionHash === 'temporary';
    if (isTemp) {
      setTempHistory((prev) => [...prev, finalMessage]);
    } else {
      setHistory((prev) => [...prev, finalMessage]);
      fetchSessions(false);
    }
    setTimeout(() => { scrollToBottom(true); }, 50);
  }, [currentSessionHash, fetchSessions, scrollToBottom]);

  const handleCancelResearch = useCallback(() => {
    if (currentSessionHash) {
      streamApi.clear(currentSessionHash);
    }
  }, [currentSessionHash, streamApi]);

  const handleSendMessage = useCallback(async (customText?: string) => {
    const text = (typeof customText === 'string' ? customText : inputValue).trim();
    if (!text || streamApi.isStreaming(currentSessionHash) || !currentSessionHash) return;
    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';

    speechRef.current?.stop();
    processedLengthRef.current = 0;
    if (autoSpeakEnabled) { setCurrentlySpeakingIndex(999999); }

    if (isTemp) { setTempHistory((prev) => [...prev, { role: 'user', content: text }]); }
    else { setHistory((prev) => [...prev, { role: 'user', content: text }]); }

    setInputValue('');
    if (textareaRef.current) { textareaRef.current.style.height = 'auto'; }
    setTimeout(() => { scrollToBottom(true); }, 50);

    streamApi.set(capturedHash, { phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined });

    try {
      abortControllerRef.current = new AbortController();
      const historyContext = isTemp ? tempHistory.map((m) => ({ role: m.role, content: m.content })) : [];
      const response = await fetchWithRetry(`${API_BASE}/api/chat/stream`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: capturedHash, message: text, chat_history: isTemp ? historyContext : undefined, web_search: webSearchEnabled, deep_search: deepSearchEnabled }),
        signal: abortControllerRef.current.signal,
      }, { retries: 0 });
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
          const stream = streamApi.get(capturedHash) || { phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined };

          if (accumulatedText.includes('[RESEARCH_PLAN]')) {
            const planStart = accumulatedText.indexOf('[RESEARCH_PLAN]') + 15;
            const planStr = accumulatedText.substring(planStart).trim();
            if (planStr) {
              try {
                const plan: ResearchPlan = JSON.parse(planStr);
                stream.research_plan = plan;
                stream.research_query = text;
                stream.isNetworkDone = true;
                stream.phase = 'streaming';
                setDeepSearchEnabled(false);
                streamApi.set(capturedHash, { ...stream });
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
          if (accumulatedText.includes('[CONTENT]')) {
            let contentStr = accumulatedText.substring(accumulatedText.indexOf('[CONTENT]') + 9);
            if (contentStr.includes('[STREAM_END]')) {
              contentStr = contentStr.replace('[STREAM_END]', '').trimEnd();
            }
            stream.rawContent = contentStr;
            stream.phase = 'streaming';
          }
          else if (!accumulatedText.includes('[THOUGHT]') && !accumulatedText.includes('[TASK_PROPOSAL]') && !accumulatedText.includes('[ACTION_BRIDGE]')) {
            let contentStr = accumulatedText;
            if (contentStr.includes('[STREAM_END]')) {
              contentStr = contentStr.replace('[STREAM_END]', '').trimEnd();
            }
            stream.rawContent = contentStr;
            stream.phase = 'streaming';
          }

          processStreamingText(stream.rawContent, false);
          streamApi.set(capturedHash, { ...stream });
        }
      }

      const stream = streamApi.get(capturedHash);
      if (stream) {
        let finalContent = stream.rawContent || accumulatedText;
        if (finalContent.includes('[STREAM_END]')) {
          finalContent = finalContent.replace('[STREAM_END]', '').trimEnd();
        }
        stream.rawContent = finalContent;
        stream.isNetworkDone = true;
        streamApi.set(capturedHash, { ...stream });
        processStreamingText(finalContent, true);
      }
    } catch (err: unknown) {
      const error = err as Error;
      if (error.name === 'AbortError') {
        const stream = streamApi.get(capturedHash);
        if (stream && stream.rawContent && stream.rawContent.trim().length > 0) {
          const partialMsg: Message = { role: 'ai', content: stream.rawContent };
          if (isTemp) { setTempHistory((prev) => [...prev, partialMsg]); }
          else if (currentSessionHashRef.current === capturedHash) { setHistory((prev) => [...prev, partialMsg]); }
        }
        streamApi.clear(capturedHash);
        return;
      }
      console.error('Error in chat stream:', err);
      pushToast(getErrorMessage(err, 'Connection lost while streaming.'));
      
      const stream = streamApi.get(capturedHash);
      if (stream && stream.rawContent && stream.rawContent.trim().length > 0) {
        const partialMsg: Message = {
          role: 'ai',
          content: `${stream.rawContent}\n\n*[Connection interrupted]*`
        };
        if (isTemp) { setTempHistory((prev) => [...prev, partialMsg]); }
        else if (currentSessionHashRef.current === capturedHash) { setHistory((prev) => [...prev, partialMsg]); }
      } else {
        const errorDetail = getErrorMessage(err, 'Sorry, I lost my connection. Please check if the backend is running.');
        const errMsg: Message = {
          role: 'ai',
          content: errorDetail.startsWith('Sorry') ? errorDetail : `⚠️ ${errorDetail}`
        };
        if (isTemp) { setTempHistory((prev) => [...prev, errMsg]); }
        else if (currentSessionHashRef.current === capturedHash) { setHistory((prev) => [...prev, errMsg]); }
      }
      streamApi.clear(capturedHash);
    }
  }, [inputValue, currentSessionHash, tempHistory, userId, scrollToBottom, webSearchEnabled, deepSearchEnabled, autoSpeakEnabled, processStreamingText, pushToast, streamApi]);

  // ════════════════════════════════════════════════════════════
  // Deep Research Execution
  // ════════════════════════════════════════════════════════════

  const handleProceedResearch = useCallback(async (plan: ResearchPlan, query: string) => {
    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';

    // Remove the pending plan message from history and add a user marker
    const updateFn = isTemp ? setTempHistory : setHistory;
    updateFn(prev => prev.filter(m => !m.research_plan));

    speechRef.current?.stop();
    processedLengthRef.current = 0;

    streamApi.set(capturedHash, { phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined });
    setTimeout(() => { scrollToBottom(true); }, 50);

    try {
      abortControllerRef.current = new AbortController();
      const response = await fetchWithRetry(`${API_BASE}/api/chat/research_execute`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ user_id: userId, session_hash: capturedHash, query, plan }),
        signal: abortControllerRef.current.signal,
      }, { retries: 0 });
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
          const stream = streamApi.get(capturedHash) || { phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined };
          if (accumulatedText.includes('[THOUGHT]')) {
            let thoughtEnd = accumulatedText.length;
            if (accumulatedText.includes('[CONTENT]')) { thoughtEnd = accumulatedText.indexOf('[CONTENT]'); }
            stream.thought = accumulatedText.substring(accumulatedText.indexOf('[THOUGHT]') + 9, thoughtEnd).trim();
          }
          if (accumulatedText.includes('[CONTENT]')) {
            let contentStr = accumulatedText.substring(accumulatedText.indexOf('[CONTENT]') + 9);
            if (contentStr.includes('[STREAM_END]')) {
              contentStr = contentStr.replace('[STREAM_END]', '').trimEnd();
            }
            stream.rawContent = contentStr;
            stream.phase = 'streaming';
          }
          else if (!accumulatedText.includes('[THOUGHT]')) {
            let contentStr = accumulatedText;
            if (contentStr.includes('[STREAM_END]')) {
              contentStr = contentStr.replace('[STREAM_END]', '').trimEnd();
            }
            stream.rawContent = contentStr;
            stream.phase = 'streaming';
          }
          processStreamingText(stream.rawContent, false);
          streamApi.set(capturedHash, { ...stream });
        }
      }
      const stream = streamApi.get(capturedHash);
      if (stream) {
        let finalContent = stream.rawContent || accumulatedText;
        if (finalContent.includes('[STREAM_END]')) {
          finalContent = finalContent.replace('[STREAM_END]', '').trimEnd();
        }
        stream.rawContent = finalContent;
        stream.isNetworkDone = true;
        streamApi.set(capturedHash, { ...stream });
        processStreamingText(finalContent, true);
      }
    } catch (err: unknown) {
      const error = err as Error;
      if (error.name === 'AbortError') { streamApi.clear(capturedHash); return; }
      console.error('Error in research stream:', err);
      pushToast(getErrorMessage(err, 'Deep Research connection lost. Please retry.'));
      streamApi.clear(capturedHash);
    }
  }, [currentSessionHash, userId, scrollToBottom, processStreamingText, pushToast, streamApi]);

  const handleStopMessage = useCallback(async () => {
    if (!currentSessionHash) return;
    abortControllerRef.current?.abort();
    streamApi.clear(currentSessionHash);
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
  }, [currentSessionHash, streamApi]);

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

  const micStreamRef = useRef<MediaStream | null>(null);

  const getMicStream = useCallback(async (): Promise<MediaStream> => {
    if (micStreamRef.current && micStreamRef.current.active) {
      return micStreamRef.current;
    }
    if (!window.isSecureContext) {
      pushToast('Microphone needs a secure connection (https). Open the app over HTTPS.', 'error');
      throw new Error('insecure context');
    }
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    micStreamRef.current = stream;
    return stream;
  }, [pushToast]);

  const startRecording = useCallback(async () => {
    try {
      if ('wakeLock' in navigator) {
        try {
          wakeLockRef.current = await navigator.wakeLock.request('screen');
        } catch (err) { console.error('Wake Lock request failed', err); }
      }
      const stream = await getMicStream();
      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus' : MediaRecorder.isTypeSupported('audio/ogg;codecs=opus') ? 'audio/ogg;codecs=opus' : 'audio/wav';
      const recorder = new MediaRecorder(stream, { mimeType });
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];
      recorder.ondataavailable = (e: BlobEvent) => { if (e.data.size > 0) { audioChunksRef.current.push(e.data); } };
      recorder.start(); setIsRecording(true); setRecordingTime(0);
      recordingTimerRef.current = setInterval(() => { setRecordingTime((prev) => prev + 1); }, 1000);
    } catch (err) {
      console.error('Microphone access denied or unavailable:', err);
      pushToast('Could not access your microphone. Please allow microphone permissions and try again.', 'error');
    }
  }, [getMicStream, pushToast]);

  const cancelRecording = useCallback(() => {
    if (wakeLockRef.current) { wakeLockRef.current.release(); wakeLockRef.current = null; }
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.onstop = null;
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
      recorder.onstop = () => { const blob = new Blob(audioChunksRef.current, { type: recorder.mimeType }); resolve(blob); };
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
      } else { pushToast('No speech was detected in the recording. Please try again.', 'info'); }
    } catch (err: unknown) { const error = err as Error; console.error('Transcription error:', err); pushToast(`Transcription failed: ${error.message}`, 'error'); }
    finally { setIsTranscribing(false); }
  }, [pushToast]);

  useEffect(() => {
    return () => {
      if (wakeLockRef.current) { wakeLockRef.current.release(); wakeLockRef.current = null; }
      if (recordingTimerRef.current) clearInterval(recordingTimerRef.current);
      if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') { mediaRecorderRef.current.stop(); }
      micStreamRef.current?.getTracks().forEach((t) => t.stop());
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
  // Derived State for Render
  // ════════════════════════════════════════════════════════════

  const activeSession = sessions.find((s) => s.session_hash === currentSessionHash);
  const currentMessages = currentSessionHash === 'temporary' ? tempHistory : history;
  const isCurrentSessionStreaming = !!(currentSessionHash && streamApi.isStreaming(currentSessionHash));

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

  // ════════════════════════════════════════════════════════════
  // RENDER
  // ════════════════════════════════════════════════════════════

  const handleRegenerateMessage = useCallback((assistantIndex: number) => {
    if (isCurrentSessionStreaming) return;
    const msgs = currentSessionHash === 'temporary' ? tempHistory : history;
    for (let i = assistantIndex - 1; i >= 0; i--) {
      if (msgs[i] && msgs[i].role === 'user') {
        handleSendMessage(msgs[i].content);
        return;
      }
    }
  }, [isCurrentSessionStreaming, currentSessionHash, tempHistory, history, handleSendMessage]);

  // ── Keyboard Shortcuts (ChatGPT Parity) ──────────────────────
  useHotkeys({
    'mod+k': () => setCommandPaletteOpen((prev) => !prev),
    'mod+shift+o': () => handleNewSession(),
    'mod+shift+s': () => handleToggleSidebar(),
    'mod+,': () => openSettings('general'),
    'mod+/': () => setShortcutsOpen((prev) => !prev),
    'esc': () => {
      if (commandPaletteOpen) { setCommandPaletteOpen(false); return; }
      if (shortcutsOpen) { setShortcutsOpen(false); return; }
      if (settingsOpen) { setSettingsOpen(false); return; }
      if (showRenameModal) { setShowRenameModal(false); return; }
      if (showAuditWizard) { setShowAuditWizard(false); return; }
      if (isCurrentSessionStreaming) { handleStopMessage(); return; }
    },
    'shift+esc': () => {
      textareaRef.current?.focus();
    },
  });

  if (!isAuthenticated) {
    return <PasscodeGate onSuccess={() => setIsAuthenticated(true)} />;
  }

  return (
    <>
      <ToastStack items={toasts} onDismiss={dismissToast} />

      <AppShell
        isMobile={isMobile}
        isSidebarCollapsed={isSidebarCollapsed}
        isMobileDrawerOpen={isMobileDrawerOpen}
        onToggleSidebar={handleToggleSidebar}
        onCloseMobileDrawer={() => setIsMobileDrawerOpen(false)}
        sidebar={
          <Sidebar
            sessions={sessions}
            currentSessionHash={currentSessionHash}
            isSidebarOpen={isMobileDrawerOpen}
            routinesUpdateTick={routinesUpdateTick}
            userId={userId}
            userName={userName}
            onCloseSidebar={() => setIsMobileDrawerOpen(false)}
            onToggleSidebar={handleToggleSidebar}
            onSwitchSession={(hash) => {
              handleSwitchSession(hash);
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onNewSession={() => {
              handleNewSession();
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onNewTemporarySession={() => {
              handleNewTemporarySession();
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onDeleteSession={handleDeleteSession}
            onRenameSession={(hash, title) => {
              setRenameTargetSession({ hash, title });
              setEditTitleValue(title);
              setShowRenameModal(true);
            }}
            onDuplicateSessionTitle={(title) => {
              setInputValue(`Continuing from discussion on "${title}":\n\n`);
              if (textareaRef.current) textareaRef.current.focus();
            }}
            onOpenMemoryPanel={() => {
              openSettings('personalization');
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onOpenLifeAudit={() => {
              setShowAuditWizard(true);
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onToggleCalendar={() => {
              setCalendarOpen(true);
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onOpenPasscodeModal={() => {
              openSettings('security');
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
            onTriggerRoutine={(hash, session) => {
              handleTriggerRoutine(hash, session);
              if (isMobile) setIsMobileDrawerOpen(false);
            }}
          />
        }
        header={
          <ChatHeader
            sessionTitle={activeSession ? activeSession.title : ''}
            currentSessionHash={currentSessionHash}
            isTemporary={currentSessionHash === 'temporary'}
            isScrolled={isScrolled}
            isSidebarCollapsed={isSidebarCollapsed}
            isMobile={isMobile}
            onToggleSidebar={handleToggleSidebar}
            onNewChat={handleNewSession}
            onRenameSession={() => {
              if (activeSession) {
                setRenameTargetSession({ hash: activeSession.session_hash, title: activeSession.title });
                setEditTitleValue(activeSession.title);
                setShowRenameModal(true);
              }
            }}
            onDeleteSession={() => {
              if (activeSession) {
                const fakeEvent = { stopPropagation: () => {} } as React.MouseEvent;
                handleDeleteSession(fakeEvent, activeSession.session_hash);
              }
            }}
            onToggleTemporary={handleToggleTemporary}
          />
        }
      >
        {/* In-chat banners inside centered content column */}
        <div className="content-column">
          <MentorDirectivesBanner userId={userId} onSendMessage={handleSendMessage} />
          <DailyBriefingCard userId={userId} onActionAccepted={() => {}} onNotify={pushToast} />
          {showAuditPrompt && (
            <LifeAuditPromptBanner onStartAudit={() => setShowAuditWizard(true)} />
          )}
        </div>

        {/* Messages Container */}
        <div className="messages-container" ref={scrollContainerRef} onScroll={handleScroll}>
          <div className="content-column">
            {currentMessages.length === 0 && !isCurrentSessionStreaming ? (
              <WelcomeScreen
                userName={userName}
                isTemporary={currentSessionHash === 'temporary'}
                onSelectChip={(prompt) => {
                  setInputValue(prompt);
                  if (textareaRef.current) {
                    textareaRef.current.focus();
                  }
                }}
              />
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
                    isStreaming={isCurrentSessionStreaming}
                    onToggleThought={toggleThought}
                    onFeedback={handleFeedback}
                    isSpeaking={currentlySpeakingIndex === index}
                    onSpeakToggle={handleToggleSpeakMessage}
                    onApproveTask={handleApproveTask}
                    onDeclineTask={handleDeclineTask}
                    onApproveActionBridge={handleApproveActionBridge}
                    onDeclineActionBridge={handleDeclineActionBridge}
                    onRegenerate={handleRegenerateMessage}
                    onEditUserMessage={(content) => {
                      setInputValue(content);
                      if (textareaRef.current) textareaRef.current.focus();
                    }}
                    onActionClick={(action, msgIndex) => {
                      handleSendMessage(`[Check-in Response] ${action}`);
                      const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
                      updateFn(prev => { const newArr = [...prev]; newArr[msgIndex] = { ...newArr[msgIndex], task_status: 'responded' }; return newArr; });
                      updateMessageStatusOnServer(msgIndex, 'responded');
                    }}
                  />
                ))}

                {/* Streaming UI */}
                {isCurrentSessionStreaming && (
                  <StreamingMessage
                    sessionHash={currentSessionHash}
                    onStreamComplete={handleStreamComplete}
                    onProceedResearch={handleProceedResearch}
                    onCancelResearch={handleCancelResearch}
                    onSpeakToggle={(content) => handleToggleSpeakMessage(999999, content)}
                    isSpeaking={currentlySpeakingIndex === 999999}
                  />
                )}
              </>
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {showScrollButton && (
          <button className="scroll-to-bottom-btn" onClick={() => { isNearBottomRef.current = true; scrollToBottom(true); }}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 5v14M19 12l-7 7-7-7" />
            </svg>
          </button>
        )}

        <Composer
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
      </AppShell>

      {/* ── Unified Settings Dialog ── */}
      <SettingsDialog
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        initialSection={settingsSection}
        userId={String(userId)}
        onOpenLifeAudit={() => setShowAuditWizard(true)}
        onLockNow={() => setIsAuthenticated(false)}
        onClearAllChats={handleClearAllChats}
        onRoutinesUpdated={() => setRoutinesUpdateTick((t) => t + 1)}
        onNotify={(msg) => pushToast(`${msg.title}: ${msg.desc}`, msg.type === 'error' ? 'error' : 'info')}
      />

      {/* ── Calendar & Daily Task Tracker Dialog ── */}
      <CalendarDialog
        isOpen={calendarOpen}
        onClose={() => setCalendarOpen(false)}
        userId={userId}
        onNotify={(msg) => pushToast(`${msg.title}: ${msg.desc}`, msg.type === 'error' ? 'error' : 'info')}
      />

      {/* ── Life Audit Wizard Overlay Modal ── */}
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

      {/* ── Rename Session Modal Dialog ── */}
      {showRenameModal && renameTargetSession && (
        <div className="memory-panel-overlay" onClick={() => setShowRenameModal(false)}>
          <div className="modal-dialog-box" onClick={(e) => e.stopPropagation()}>
            <h3 className="modal-dialog-title">Rename Chat</h3>
            <input
              type="text"
              className="rename-input"
              value={editTitleValue}
              onChange={(e) => setEditTitleValue(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  handleRenameSession(renameTargetSession.hash, editTitleValue);
                  setShowRenameModal(false);
                }
                if (e.key === 'Escape') setShowRenameModal(false);
              }}
              autoFocus
            />
            <div className="modal-actions-row">
              <button className="btn-secondary" onClick={() => setShowRenameModal(false)}>Cancel</button>
              <button
                className="btn-primary"
                onClick={() => {
                  handleRenameSession(renameTargetSession.hash, editTitleValue);
                  setShowRenameModal(false);
                }}
              >
                Save
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Command Palette (Ctrl+K) ── */}
      <CommandPalette
        isOpen={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        sessions={sessions}
        onSelectSession={(hash) => handleSwitchSession(hash)}
        onNewChat={() => handleNewSession()}
        onNewTemporaryChat={() => handleNewTemporarySession()}
        onOpenSettings={(section) => openSettings(section)}
      />

      {/* ── Shortcuts Cheat Sheet Dialog (Ctrl+/) ── */}
      <ShortcutsDialog
        isOpen={shortcutsOpen}
        onClose={() => setShortcutsOpen(false)}
      />
    </>
  );
}
