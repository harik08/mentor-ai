import React, { useState, useEffect, useRef, useCallback } from 'react';
import { API_BASE } from './config';
import { ApiError, fetchJsonWithRetry, fetchWithRetry, getErrorMessage } from './utils/apiClient';
import { readStreamEvents } from './utils/streamEvents';
import { filterTextForTTS, detectSentences } from './utils/audioPlayer';
import {
  DeviceSpeechEngine,
  ServerSpeechEngine,
  isDeviceSpeechSupported,
  type SpeechSink,
} from './utils/speech';
import type {
  ChatSession, Message, ResearchPlan, Suggestion
} from './types';
import MessageItem from './components/chat/MessageItem';
import StreamingMessage from './components/chat/StreamingMessage';
import { Composer } from './components/chat/Composer';
import { ToastStack, type ToastMessage } from './components/Toast';
import { GameProvider } from './components/game/GameProvider';
import { requestGameRefresh, gameStreamToast } from './utils/gameApi';
import { getOpener, getSuggestions, mergeSuggestions } from './utils/suggestionsApi';
import { SuggestionPrompt } from './components/suggestions/SuggestionPrompt';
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
import { GoalReview } from './components/GoalReview';
import { VoiceMode } from './components/voice/VoiceMode';
import { downloadReminder } from './utils/ics';
import { unlockCues } from './utils/cues';
import { useBackClose } from './hooks/useBackClose';

const messageKey = (hash: string, msg: Message | undefined, index: number) => `${hash}:${msg?.id ?? (msg?.turn_id ? `${msg.turn_id}:${msg.role}` : index)}`;

export default function App() {
  const [authenticated, setAuthenticated] = useState<boolean | null>(null);
  const [authError, setAuthError] = useState('');
  const [loginRequired, setLoginRequired] = useState(false);
  const checkSession = useCallback(async () => {
    setAuthError('');
    try {
      const status = await fetchJsonWithRetry<{ authenticated: boolean; login_required?: boolean }>(`${API_BASE}/api/auth/session`);
      setLoginRequired(status.login_required === true);
      setAuthenticated(status.authenticated === true);
    } catch { setAuthError('Could not reach your mentor. Check that the server is running.'); }
  }, []);
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- loads server data when the view opens
    void checkSession();
    const expired = () => setAuthenticated(false);
    window.addEventListener('mentor-session-expired', expired);
    return () => window.removeEventListener('mentor-session-expired', expired);
  }, [checkSession]);
  // The server takes a few seconds to start; keep trying instead of waiting for a click.
  useEffect(() => {
    if (authenticated !== null || !authError) return;
    const timer = setTimeout(() => void checkSession(), 3000);
    return () => clearTimeout(timer);
  }, [authenticated, authError, checkSession]);
  const logout = async () => {
    try {
      await fetchJsonWithRetry(`${API_BASE}/api/auth/logout`, { method: 'POST' }, { retries: 0 });
      localStorage.removeItem('mentor_authenticated');
      setAuthenticated(false);
    } catch (error) { setAuthError(getErrorMessage(error, 'Could not log out. Please retry.')); }
  };
  if (authenticated === null) return <div role="status" className="app-opening">{authError || 'Opening your private mentor…'}{authError && <button className="btn-secondary" onClick={() => void checkSession()}>Retry</button>}</div>;
  if (!authenticated) return <PasscodeGate onSuccess={() => setAuthenticated(true)} />;
  return <>{authError && <div role="alert">{authError}<button onClick={() => void logout()}>Retry logout</button></div>}<GoalReview /><MentorApp onLogout={() => void logout()} loginRequired={loginRequired} /></>;
}

function MentorApp({ onLogout, loginRequired }: { onLogout: () => void; loginRequired: boolean }) {
  const streamApi = useStream();
  const {
    autoSpeak: autoSpeakEnabled,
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
  const [hasOlderHistory, setHasOlderHistory] = useState(false);
  const [loadingOlderHistory, setLoadingOlderHistory] = useState(false);
  const [startupFailures, setStartupFailures] = useState<Record<string, { turnId: string; text: string; webSearch: boolean; message: string; partial?: string; plan?: ResearchPlan }>>({});
  const [editTitleValue, setEditTitleValue] = useState<string>('');
  const [openThoughtIds, setOpenThoughtIds] = useState<Record<string, boolean>>({});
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

  // ── Voice conversation ───────────────────────────────────────
  const [voiceMode, setVoiceMode] = useState(false);
  const [mentorSpeaking, setMentorSpeaking] = useState(false);
  const [voiceCaption, setVoiceCaption] = useState('');
  const [queuedSpeech, setQueuedSpeech] = useState('');
  const voiceModeRef = useRef(false);
  const voiceSilencedRef = useRef(false);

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
  const historyPageRef = useRef({ hash: '', beforeId: undefined as number | undefined, loading: false, initialized: false });
  const preTemporaryHashRef = useRef<string>('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const recordingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const requestsRef = useRef(new Map<string, { turnId: string; controller: AbortController; text: string; undoing?: boolean }>());
  const undoneTurnsRef = useRef(new Set<string>());
  const actionApprovalsRef = useRef(new Set<string>());
  const speechRef = useRef<SpeechSink | null>(null);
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

  // -- Mentor suggestions (goal / habit / to-do proposals awaiting approval) --
  const [pendingSuggestions, setPendingSuggestions] = useState<Suggestion[]>([]);
  const suggestionTimersRef = useRef<ReturnType<typeof setTimeout>[]>([]);
  const resolvedSuggestionsRef = useRef<Set<number>>(new Set());
  const [opener, setOpener] = useState<{ hash: string; text: string } | null>(null);
  const openerRef = useRef<{ hash: string; text: string } | null>(null);
  const openerFetchedForRef = useRef('');

  const addSuggestions = useCallback((incoming: Suggestion[]) => {
    const fresh = incoming.filter((item) => item && !resolvedSuggestionsRef.current.has(item.id));
    if (fresh.length) setPendingSuggestions((prev) => mergeSuggestions(prev, fresh));
  }, []);

  const refreshSuggestions = useCallback(() => {
    getSuggestions('pending').then(addSuggestions).catch(() => undefined);
  }, [addSuggestions]);

  const clearSuggestionTimers = useCallback(() => {
    suggestionTimersRef.current.forEach(clearTimeout);
    suggestionTimersRef.current = [];
  }, []);

  /** After a reply the mentor may still be spotting goals: look again ~1 s and ~8 s later. */
  const scheduleSuggestionRefresh = useCallback(() => {
    clearSuggestionTimers();
    suggestionTimersRef.current = [setTimeout(refreshSuggestions, 1000), setTimeout(refreshSuggestions, 8000)];
  }, [clearSuggestionTimers, refreshSuggestions]);

  const handleSuggestionResolved = useCallback((id: number) => {
    resolvedSuggestionsRef.current.add(id);
    setPendingSuggestions((prev) => prev.filter((item) => item.id !== id));
  }, []);

  useEffect(() => {
    refreshSuggestions();
    return clearSuggestionTimers;
  }, [refreshSuggestions, clearSuggestionTimers]);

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
    checkAuditStatus();
  }, [checkAuditStatus]);

  // ════════════════════════════════════════════════════════════
  // Audio / TTS
  // ════════════════════════════════════════════════════════════

  // If the server has no voice (laptop mode without the models), fall back to the browser's own voice.
  const [laptopVoiceMissing, setLaptopVoiceMissing] = useState(false);
  useEffect(() => {
    fetchJsonWithRetry<{ server_tts?: boolean }>(`${API_BASE}/api/audio/status`)
      .then((status) => setLaptopVoiceMissing(status.server_tts === false))
      .catch(() => { /* keep the laptop voice; errors are reported when speaking */ });
  }, [voiceMode]);
  const useDeviceVoice = isDeviceSpeechSupported()
    && (laptopVoiceMissing || (!voiceMode && speechEngine === 'device'));

  useEffect(() => {
    const handleEnded = () => { setCurrentlySpeakingIndex(null); setMentorSpeaking(false); };
    const handleError = (message: string) => pushToast(message, 'info');

    let engine: SpeechSink;
    if (useDeviceVoice) {
      const device = new DeviceSpeechEngine(handleEnded, handleError);
      device.setPrefs({ voiceURI: deviceVoiceURI, rate: speechRate, pitch: speechPitch, volume: 1 });
      engine = device;
    } else {
      engine = new ServerSpeechEngine(API_BASE, selectedVoice, handleEnded, handleError, { speed: speechRate });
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
  }, [useDeviceVoice, deviceVoiceURI, speechRate, speechPitch, selectedVoice, pushToast]);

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
    const talking = voiceModeRef.current;
    if (talking) setVoiceCaption(filterTextForTTS(rawContent));
    if ((!talking && !autoSpeakEnabled) || (talking && voiceSilencedRef.current) || !speechRef.current) return;
    const textToProcess = rawContent.substring(processedLengthRef.current);
    const { sentences, remaining } = detectSentences(textToProcess, isDone);
    if (sentences.length > 0) {
      processedLengthRef.current = rawContent.length - remaining.length;
      sentences.forEach((sentence) => {
        if (talking) setMentorSpeaking(true);
        speakText(sentence);
      });
    }
  }, [autoSpeakEnabled, speakText]);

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
  useEffect(() => {
    historyPageRef.current = { hash: currentSessionHash, beforeId: undefined, loading: false, initialized: false };
    setHasOlderHistory(false);
    setLoadingOlderHistory(false);
  }, [currentSessionHash]);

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
    const requestAtFetch = requestsRef.current.get(hash);
    const pageAtFetch = historyPageRef.current;
    try {
      const data = await fetchJsonWithRetry<{ history?: Message[]; has_more?: boolean; next_before_id?: number }>(
        `${API_BASE}/api/sessions/${hash}/history`,
        {},
        { retries: 1 },
      );
      if (currentSessionHashRef.current !== hash || historyPageRef.current !== pageAtFetch || requestsRef.current.get(hash) !== requestAtFetch) return;
      if (!pageAtFetch.initialized) {
        pageAtFetch.initialized = true;
        pageAtFetch.beforeId = data.next_before_id;
        setHasOlderHistory(!!data.has_more);
      }
      const serverHistory = (data.history || []).filter(m => !m.turn_id || !undoneTurnsRef.current.has(m.turn_id));
      setStartupFailures(prev => {
        const failure = prev[hash];
        if (!failure || !serverHistory.some(m => m.role === 'ai' && m.turn_id === failure.turnId && m.content.trim())) return prev;
        const next = { ...prev }; delete next[hash]; return next;
      });
      setHistory((prevHistory) => {
        const pendingUser = prevHistory.filter(m => m.role === 'user' && m.turn_id && m.id == null && !undoneTurnsRef.current.has(m.turn_id) && !serverHistory.some(s => s.turn_id === m.turn_id));
        const oldestReturnedId = serverHistory.find(m => m.id != null)?.id;
        const olderHistory = oldestReturnedId == null ? [] : prevHistory.filter(m => m.id != null && m.id < oldestReturnedId && (!m.turn_id || !undoneTurnsRef.current.has(m.turn_id)));
        return [...olderHistory, ...serverHistory, ...pendingUser].map((serverMsg) => {
          const prevMsg = prevHistory.find(m => (m.id && m.id === serverMsg.id) ||
            (m.turn_id && m.turn_id === serverMsg.turn_id && m.role === serverMsg.role) ||
            (m.role === serverMsg.role && m.content === serverMsg.content));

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

  const loadOlderHistory = async () => {
    const page = historyPageRef.current;
    if (!page.beforeId || page.loading || page.hash !== currentSessionHash) return;
    page.loading = true;
    setLoadingOlderHistory(true);
    const container = scrollContainerRef.current;
    const height = container?.scrollHeight || 0;
    const top = container?.scrollTop || 0;
    try {
      const data = await fetchJsonWithRetry<{ history: Message[]; has_more: boolean; next_before_id?: number }>(
        `${API_BASE}/api/sessions/${page.hash}/history?before_id=${page.beforeId}`,
      );
      if (historyPageRef.current !== page || currentSessionHashRef.current !== page.hash) return;
      page.beforeId = data.next_before_id;
      setHasOlderHistory(data.has_more);
      isNearBottomRef.current = false;
      speechRef.current?.stop();
      setCurrentlySpeakingIndex(null);
      setHistory(prev => {
        const older = data.history.filter(m => (!m.turn_id || !undoneTurnsRef.current.has(m.turn_id)) && !prev.some(p => p.id === m.id));
        return [...older, ...prev];
      });
      requestAnimationFrame(() => {
        if (container && historyPageRef.current === page) container.scrollTop = top + container.scrollHeight - height;
      });
    } catch (err) {
      if (historyPageRef.current === page) pushToast(getErrorMessage(err, 'Could not load older messages. Please retry.'));
    } finally {
      page.loading = false;
      if (historyPageRef.current === page) setLoadingOlderHistory(false);
    }
  };

  useEffect(() => {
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

  useEffect(() => {
    const container = scrollContainerRef.current;
    const content = container?.firstElementChild;
    if (!container || !content || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      if (isNearBottomRef.current) container.scrollTop = container.scrollHeight;
    });
    observer.observe(content);
    return () => observer.disconnect();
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
      fetchWithRetry(`${API_BASE}/api/sessions/${oldHash}`, { method: 'DELETE' }).catch(() => undefined);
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
    if (currentSessionHash === 'temporary' && requestsRef.current.has('temporary')) return;
    cleanupCurrentIfEmpty();
    setCurrentSessionHash('temporary');
    setTempHistory([]);
    setStartupFailures(prev => { const next = { ...prev }; delete next.temporary; return next; });
    setIsMobileDrawerOpen(false);
  }, [cleanupCurrentIfEmpty, currentSessionHash]);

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

  const handleSendMessage = useCallback(async (customText?: string, retry?: { turnId: string; webSearch: boolean }) => {
    const text = (typeof customText === 'string' ? customText : inputValue).trim();
    if (!text || streamApi.isStreaming(currentSessionHash) || requestsRef.current.has(currentSessionHash) || !currentSessionHash) return;
    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';
    const request = { turnId: retry?.turnId || crypto.randomUUID(), controller: new AbortController(), text };
    requestsRef.current.set(capturedHash, request);

    speechRef.current?.stop();
    processedLengthRef.current = 0;
    voiceSilencedRef.current = false;
    setVoiceCaption('');
    if (autoSpeakEnabled) { setCurrentlySpeakingIndex(999999); }
    clearSuggestionTimers();

    // The day opener rides along with the FIRST message of an empty chat only.
    const openerText = !retry && !isTemp && openerRef.current?.hash === capturedHash ? openerRef.current.text : undefined;
    if (openerText) openerRef.current = null;

    setStartupFailures(prev => { const next = { ...prev }; delete next[capturedHash]; return next; });
    if (!retry) {
      if (isTemp) { setTempHistory((prev) => [...prev, { role: 'user', content: text, turn_id: request.turnId }]); }
      else {
        setHistory((prev) => {
          const userMessage: Message = { role: 'user', content: text, turn_id: request.turnId };
          return openerText && prev.length === 0 ? [{ role: 'ai', content: openerText }, userMessage] : [...prev, userMessage];
        });
      }
      setInputValue('');
    }
    if (textareaRef.current) { textareaRef.current.style.height = 'auto'; }
    setTimeout(() => { scrollToBottom(true); }, 50);

    streamApi.set(capturedHash, { turn_id: request.turnId, phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined });

    // The browser also bounds startup if the API itself is unreachable.
    const startupTimer = (retry || !deepSearchEnabled) ? setTimeout(() => {
      if (requestsRef.current.get(capturedHash) !== request || request.controller.signal.aborted) return;
      request.controller.abort();
      requestsRef.current.delete(capturedHash);
      streamApi.clear(capturedHash);
      setStartupFailures(prev => ({ ...prev, [capturedHash]: { turnId: request.turnId, text, webSearch: retry?.webSearch ?? webSearchEnabled, message: 'The mentor did not start replying in time. Please retry.' } }));
      if (currentSessionHashRef.current === capturedHash) {
        speechRef.current?.stop();
        setCurrentlySpeakingIndex(null);
      }
    }, 240000) : undefined;  // the mentor may think for a while before the first word

    try {
      const historyContext = isTemp ? tempHistory.filter(m => !retry || m.turn_id !== retry.turnId).map((m) => ({ role: m.role, content: m.content })) : [];
      const response = await fetchWithRetry(`${API_BASE}/api/chat/stream`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event_stream: true, turn_id: request.turnId, retry: !!retry, user_id: userId, session_hash: capturedHash, message: text, chat_history: isTemp ? historyContext : undefined, web_search: retry?.webSearch ?? webSearchEnabled, deep_search: retry ? false : deepSearchEnabled, ...(openerText ? { opener: openerText } : {}) }),
        signal: request.controller.signal,
      }, { retries: 0 });
      if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request) return;
      if (!response.body) { throw new Error('No readable response body'); }

      if (response.headers.get('X-Mentor-Stream') === 'events') {
        for await (const event of readStreamEvents(response.body)) {
          if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request) return;
          const stream = streamApi.get(capturedHash);
          if (!stream || stream.turn_id !== request.turnId) return;
          if (event.kind === 'token') {
            stream.rawContent += event.data as string;
            stream.phase = 'streaming';
            if (stream.rawContent.trim()) clearTimeout(startupTimer);
            processStreamingText(stream.rawContent, false);
          } else if (event.kind === 'thought') stream.thought = event.data as string;
          else if (event.kind === 'task') stream.task_proposal = event.data as Message['task_proposal'];
          else if (event.kind === 'action') stream.action_bridge = event.data as Message['action_bridge'];
          else if (event.kind === 'game') { const note = gameStreamToast(event.data); if (note) pushToast(note, 'info'); }
          else if (event.kind === 'suggestions') {
            const list = (event.data as { suggestions?: Suggestion[] } | null)?.suggestions;
            if (Array.isArray(list) && !isTemp) addSuggestions(list);
          }
          else if (event.kind === 'plan') {
            stream.research_plan = event.data as ResearchPlan;
            stream.research_query = text;
            stream.phase = 'streaming';
            stream.isNetworkDone = true;
            setDeepSearchEnabled(false);
          } else if (event.kind === 'done') {
            stream.isNetworkDone = true;
            processStreamingText(stream.rawContent, true);
            if (!isTemp) scheduleSuggestionRefresh();
          }
          streamApi.set(capturedHash, { ...stream });
        }
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let done = false;
      let accumulatedText = '';
      while (!done) {
        const { value, done: readerDone } = await reader.read();
        if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request) return;
        done = readerDone;
        if (value) {
          const chunk = decoder.decode(value, { stream: !done });
          accumulatedText += chunk;
          const stream = streamApi.get(capturedHash);
          if (!stream || stream.turn_id !== request.turnId) return;
          const errorOffset = accumulatedText.indexOf('\n[ERROR] ');
          const contentOffset = accumulatedText.indexOf('[CONTENT]');
          if (errorOffset >= 0 && !accumulatedText.substring(contentOffset + 9, errorOffset).trim()) {
            const errorText = accumulatedText.substring(accumulatedText.indexOf('[ERROR]') + 7).split('\n')[0].trim();
            let failure: { code?: string; message?: string } | undefined;
            try { failure = JSON.parse(errorText); } catch { /* Wait for the complete error frame. */ }
            if (failure?.message && (failure.code === 'startup_timeout' || failure.code === 'startup_failed')) throw new ApiError(failure.message, failure.code === 'startup_timeout' ? 504 : 502, failure);
            continue;
          }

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
                  ...parsed,
                  status: parsed.auto_executed ? 'added' : 'pending'
                };
              } catch { /* Not fully streamed yet */ }
            }
          }
          if (accumulatedText.includes('[CONTENT]')) {
            let contentStr = accumulatedText.substring(accumulatedText.indexOf('[CONTENT]') + 9);
            if (contentStr.trim() && '[ERROR]'.startsWith(contentStr.trim())) continue;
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
          if (stream.rawContent.trim()) clearTimeout(startupTimer);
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
      if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request || error.name === 'AbortError') {
        return;
      }
      console.error('Error in chat stream:', err);
      if ((err instanceof ApiError && (err.status === 504 || (err.status === 502 && (err.details as { code?: string })?.code))) || (retry && !streamApi.get(capturedHash)?.rawContent.trim())) {
        const partial = streamApi.get(capturedHash)?.rawContent;
        setStartupFailures(prev => ({ ...prev, [capturedHash]: { turnId: request.turnId, text, webSearch: retry?.webSearch ?? webSearchEnabled, partial, message: getErrorMessage(err, 'Could not start the reply. Please retry.') } }));
        streamApi.clear(capturedHash);
        if (currentSessionHashRef.current === capturedHash) {
          speechRef.current?.stop();
          setCurrentlySpeakingIndex(null);
        }
        return;
      }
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
    } finally {
      clearTimeout(startupTimer);
      requestGameRefresh();
      if (requestsRef.current.get(capturedHash) === request && !request.controller.signal.aborted && !streamApi.get(capturedHash)?.research_plan) {
        requestsRef.current.delete(capturedHash);
      }
    }
  }, [inputValue, currentSessionHash, tempHistory, userId, scrollToBottom, webSearchEnabled, deepSearchEnabled, autoSpeakEnabled, processStreamingText, pushToast, streamApi, clearSuggestionTimers, addSuggestions, scheduleSuggestionRefresh]);

  // ════════════════════════════════════════════════════════════
  // Deep Research Execution
  // ════════════════════════════════════════════════════════════

  const handleProceedResearch = useCallback(async (plan: ResearchPlan, query: string, retryTurn?: string) => {
    const capturedHash = currentSessionHash;
    const isTemp = capturedHash === 'temporary';
    const pending = requestsRef.current.get(capturedHash) ?? (retryTurn ? { turnId: retryTurn, text: query, controller: new AbortController() } : undefined);
    if (!pending || pending.controller.signal.aborted) return;
    const request = { turnId: pending.turnId, controller: new AbortController(), text: pending.text };
    requestsRef.current.set(capturedHash, request);
    setStartupFailures(prev => { const next = { ...prev }; delete next[capturedHash]; return next; });

    // Remove the pending plan message from history and add a user marker
    const updateFn = isTemp ? setTempHistory : setHistory;
    updateFn(prev => prev.filter(m => !m.research_plan));

    speechRef.current?.stop();
    processedLengthRef.current = 0;

    streamApi.set(capturedHash, { turn_id: request.turnId, phase: 'thinking', thought: '', rawContent: '', displayedContent: '', charIndex: 0, task_proposal: undefined });
    setTimeout(() => { scrollToBottom(true); }, 50);

    try {
      const response = await fetchWithRetry(`${API_BASE}/api/chat/research_execute`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ event_stream: true, turn_id: request.turnId, user_id: userId, session_hash: capturedHash, query, plan }),
        signal: request.controller.signal,
      }, { retries: 0 });
      if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request) return;
      if (!response.body) { throw new Error('No readable response body'); }

      if (response.headers.get('X-Mentor-Stream') === 'events') {
        for await (const event of readStreamEvents(response.body)) {
          if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request) return;
          const stream = streamApi.get(capturedHash);
          if (!stream || stream.turn_id !== request.turnId) return;
          if (event.kind === 'token') { stream.rawContent += event.data as string; stream.phase = 'streaming'; processStreamingText(stream.rawContent, false); }
          else if (event.kind === 'thought') stream.thought = event.data as string;
          else if (event.kind === 'done') { stream.isNetworkDone = true; processStreamingText(stream.rawContent, true); }
          streamApi.set(capturedHash, { ...stream });
        }
        return;
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let done = false;
      let accumulatedText = '';
      while (!done) {
        const { value, done: readerDone } = await reader.read();
        if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request) return;
        done = readerDone;
        if (value) {
          const chunk = decoder.decode(value, { stream: !done });
          accumulatedText += chunk;
          const stream = streamApi.get(capturedHash);
          if (!stream || stream.turn_id !== request.turnId) return;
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
      if (request.controller.signal.aborted || requestsRef.current.get(capturedHash) !== request || error.name === 'AbortError') return;
      console.error('Error in research stream:', err);
      pushToast(getErrorMessage(err, 'Deep Research connection lost. Please retry.'));
      const partial = streamApi.get(capturedHash)?.rawContent;
      setStartupFailures(prev => ({ ...prev, [capturedHash]: { turnId: request.turnId, text: query, webSearch: true, plan, partial, message: getErrorMessage(err, 'Research failed. Please retry.') } }));
      streamApi.clear(capturedHash);
    } finally {
      if (requestsRef.current.get(capturedHash) === request && !request.controller.signal.aborted) requestsRef.current.delete(capturedHash);
    }
  }, [currentSessionHash, userId, scrollToBottom, processStreamingText, pushToast, streamApi]);

  const handleStopMessage = useCallback(async () => {
    const capturedHash = currentSessionHash;
    const request = requestsRef.current.get(capturedHash);
    const stream = streamApi.get(capturedHash);
    if (!request || request.undoing || !stream) return;
    request.undoing = true;
    request.controller.abort();
    speechRef.current?.stop();
    setCurrentlySpeakingIndex(null);
    setInputValue(request.text);
    streamApi.set(capturedHash, { ...stream, phase: 'thinking', rawContent: '', thought: 'Undoing this turn…', isNetworkDone: false, research_plan: undefined });
    try {
      await fetchWithRetry(`${API_BASE}/api/sessions/${capturedHash}/revert`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ turn_id: request.turnId }),
      }, { retries: 1, idempotent: true });
      undoneTurnsRef.current.add(request.turnId);
      if (capturedHash === 'temporary') setTempHistory(prev => prev.filter(m => m.turn_id !== request.turnId));
      else if (currentSessionHashRef.current === capturedHash) setHistory(prev => prev.filter(m => m.turn_id !== request.turnId));
      streamApi.clear(capturedHash);
      requestsRef.current.delete(capturedHash);
      fetchSessions(false);
    } catch (err) {
      pushToast(getErrorMessage(err, 'Could not undo this turn. Press Stop to retry.'));
      streamApi.set(capturedHash, { ...stream, phase: 'thinking', rawContent: '', thought: 'Could not undo this turn. Press Stop to retry.', isNetworkDone: false, research_plan: undefined });
    } finally {
      request.undoing = false;
    }
    setTimeout(() => { if (textareaRef.current) { textareaRef.current.style.height = 'auto'; textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`; } }, 0);
  }, [currentSessionHash, streamApi, fetchSessions, pushToast]);

  const handleCancelResearch = handleStopMessage;

  // ── Voice conversation ───────────────────────────────────────
  const openVoiceMode = () => {
    unlockCues();
    speechRef.current?.primeOnce(); // inside the click, so phones allow playback
    speechRef.current?.stop();
    voiceModeRef.current = true;
    voiceSilencedRef.current = true; // do not read a reply that was already on screen
    setQueuedSpeech('');
    setVoiceCaption('');
    setVoiceMode(true);
  };
  const interruptMentor = () => {
    voiceSilencedRef.current = true;
    speechRef.current?.stop();
    setMentorSpeaking(false);
  };
  const closeVoiceMode = useCallback(() => {
    voiceModeRef.current = false;
    speechRef.current?.stop();
    setMentorSpeaking(false);
    setVoiceMode(false);
  }, []);
  const handleUtterance = (text: string) => {
    interruptMentor();
    setQueuedSpeech((previous) => (previous ? `${previous} ${text}` : text));
  };
  const replyInProgress = !!(currentSessionHash && streamApi.isStreaming(currentSessionHash));
  const sendRef = useRef(handleSendMessage);
  useEffect(() => { sendRef.current = handleSendMessage; }, [handleSendMessage]);
  useEffect(() => {
    // Things said while the mentor was still writing are sent as soon as it finishes.
    if (!queuedSpeech || replyInProgress || requestsRef.current.has(currentSessionHash)) return;
    const timer = setTimeout(() => {
      setQueuedSpeech('');
      void sendRef.current(queuedSpeech);
    }, 0);
    return () => clearTimeout(timer);
  }, [queuedSpeech, replyInProgress, currentSessionHash]);
  // Anything left unsent when voice mode closes goes into the message box.
  useEffect(() => {
    if (voiceMode || !queuedSpeech) return;
    setInputValue((previous) => (previous ? `${previous} ${queuedSpeech}` : queuedSpeech));
    setQueuedSpeech('');
  }, [voiceMode, queuedSpeech]);

  const handleToggleTemporary = useCallback(async () => {
    if (currentSessionHash === 'temporary') {
      if (requestsRef.current.has('temporary')) {
        await handleStopMessage();
        if (requestsRef.current.has('temporary')) return;
      }
      const target = preTemporaryHashRef.current || sessions[0]?.session_hash || '';
      setTempHistory([]);
      streamApi.clear('temporary');
      if (target) handleSwitchSession(target);
      else handleNewSession();
      preTemporaryHashRef.current = '';
      return;
    }
    preTemporaryHashRef.current = currentSessionHash;
    handleNewTemporarySession();
  }, [currentSessionHash, sessions, streamApi, handleSwitchSession, handleNewSession, handleNewTemporarySession, handleStopMessage]);

  const handleInputChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInputValue(e.target.value);
    if (textareaRef.current) { textareaRef.current.style.height = 'auto'; textareaRef.current.style.height = `${textareaRef.current.scrollHeight}px`; }
  }, []);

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
      const response = await fetchWithRetry(`${API_BASE}/api/audio/transcribe`, { method: 'POST', body: formData });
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
    const requests = requestsRef.current;
    return () => {
      for (const request of requests.values()) request.controller.abort();
      requests.clear();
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
    const messages = currentSessionHash === 'temporary' ? tempHistory : history;
    const key = messageKey(currentSessionHash, messages[index], index);
    setOpenThoughtIds((prev) => ({ ...prev, [key]: !prev[key] }));
  }, [currentSessionHash, tempHistory, history]);

  const handleFeedback = useCallback(async (msgIndex: number, rating: 'thumbs_up' | 'thumbs_down') => {
    const messages = currentSessionHash === 'temporary' ? tempHistory : history;
    const aiMsg = messages[msgIndex];
    if (!aiMsg || aiMsg.role !== 'ai') return;
    let userMsg = '';
    for (let i = msgIndex - 1; i >= 0; i--) { if (messages[i].role === 'user') { userMsg = messages[i].content; break; } }
    const ratingKey = messageKey(currentSessionHash, aiMsg, msgIndex);
    if (ratedMessages[ratingKey] === rating) return;
    setRatedMessages((prev) => ({ ...prev, [ratingKey]: rating }));
    try {
      await fetchWithRetry(`${API_BASE}/api/feedback`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ user_id: userId, session_hash: currentSessionHash, user_message: userMsg, ai_response: aiMsg.content, rating }) });
    } catch (err) { console.error('Error submitting feedback:', err); }
  }, [currentSessionHash, tempHistory, history, ratedMessages, userId]);

  // ════════════════════════════════════════════════════════════
  // Derived State for Render
  // ════════════════════════════════════════════════════════════

  const activeSession = sessions.find((s) => s.session_hash === currentSessionHash);
  const currentMessages = currentSessionHash === 'temporary' ? tempHistory : history;
  const isCurrentSessionStreaming = !!(currentSessionHash && streamApi.isStreaming(currentSessionHash));

  // Day opener: one short question about their day, fetched once per empty chat.
  const chatIsEmpty = currentMessages.length === 0;
  useEffect(() => {
    if (!currentSessionHash || currentSessionHash === 'temporary') return;
    if (!chatIsEmpty) { openerRef.current = null; return; }
    if (openerFetchedForRef.current === currentSessionHash) return;
    openerFetchedForRef.current = currentSessionHash;
    const hash = currentSessionHash;
    getOpener().then((data) => {
      const text = typeof data?.text === 'string' ? data.text.trim() : '';
      if (!text || openerFetchedForRef.current !== hash) return;
      openerRef.current = { hash, text };
      setOpener({ hash, text });
    }).catch(() => undefined);
  }, [currentSessionHash, chatIsEmpty]);
  const showOpener = opener && opener.hash === currentSessionHash && chatIsEmpty && currentSessionHash !== 'temporary' ? opener.text : undefined;
  const showSuggestions = pendingSuggestions.length > 0 && currentSessionHash !== 'temporary' && !isCurrentSessionStreaming;

  const updateMessageStatusOnServer = async (index: number, task_status?: string, action_bridge_status?: string, sessionHash = currentSessionHash, msg = currentMessages[index]) => {
    if (!sessionHash || sessionHash === 'temporary') return;
    try {
      await fetchWithRetry(`${API_BASE}/api/messages/status`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_hash: sessionHash,
          message_id: msg?.id,
          turn_id: msg?.turn_id,
          message_index: index,
          task_status,
          action_bridge_status
        })
      }, { idempotent: true });
    } catch (err) {
      pushToast(getErrorMessage(err, 'The action status could not be synced.'));
    }
  };

  const approveAction = async (index: number, kind: 'task' | 'goal') => {
    const msg = currentMessages[index];
    const sessionHash = currentSessionHash;
    if (!msg || !sessionHash || sessionHash === 'temporary') return;
    const task = msg.task_proposal;
    const goal = msg.action_bridge;
    if (kind === 'task' ? !task || msg.task_status !== 'pending' : !goal || goal.status !== 'pending') return;
    const actionKey = `${msg.turn_id ? `turn:${msg.turn_id}` : `message:${sessionHash}:${msg.id ?? index}`}:${kind}`;
    if (actionApprovalsRef.current.has(actionKey)) return;
    actionApprovalsRef.current.add(actionKey);
    try {
      const result = await fetchJsonWithRetry<{ task_id?: number; commitment_id?: number; goal_id?: number }>(`${API_BASE}${kind === 'task' ? '/api/tasks/' : '/api/goals'}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(kind === 'task' ? {
          user_id: userId, title: task!.title, description: task!.description,
          schedule_time: task!.schedule_time, cron_expression: task!.cron_expression,
          context: `Session: ${sessionHash}`, action_key: actionKey,
        } : {
          user_id: userId, title: goal!.suggested_goal_title,
          category: goal!.category || 'General', timeline: goal!.timeline || 'short-term',
          checklist: goal!.core_desire ? [{ text: goal!.core_desire, done: false }] : [],
        }),
      });
      const savedId = kind === 'task' ? (result.task_id ?? result.commitment_id) : result.goal_id;
      if (typeof savedId !== 'number' || !Number.isInteger(savedId) || savedId <= 0) throw new Error('The action was not confirmed as saved. Please retry.');
      if (currentSessionHashRef.current === sessionHash) {
        setHistory(prev => prev.map(m => (m === msg || (msg.id != null && m.id === msg.id) || (msg.turn_id && m.turn_id === msg.turn_id && m.role === msg.role))
          ? kind === 'task' ? { ...m, task_status: 'scheduled', task_proposal: { ...task!, execution_error: undefined } }
            : { ...m, action_bridge: { ...goal!, status: 'added', execution_error: undefined } }
          : m));
      }
      await updateMessageStatusOnServer(index, kind === 'task' ? 'scheduled' : undefined, kind === 'goal' ? 'added' : undefined, sessionHash, msg);
    } catch (err) {
      pushToast(getErrorMessage(err, kind === 'task' ? 'Could not schedule the reminder.' : 'Could not add the goal.'));
    } finally {
      actionApprovalsRef.current.delete(actionKey);
    }
  };
  const handleApproveTask = (index: number) => approveAction(index, 'task');

  const handleReminderResponse = async (action: string, index: number, newScheduleTime?: string) => {
    const msg = currentMessages[index];
    const sessionHash = currentSessionHash;
    if (!msg || msg.task_status !== 'pending_checkin' || !msg.id || !sessionHash || sessionHash === 'temporary') return;
    const actionKey = `reminder-response:${msg.id}`;
    if (actionApprovalsRef.current.has(actionKey)) return;
    actionApprovalsRef.current.add(actionKey);
    try {
      const saved = await fetchJsonWithRetry<{ task_status: string }>(`${API_BASE}/api/tasks/check-in/${msg.id}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ action, new_schedule_time: newScheduleTime }),
      }, { idempotent: true });
      if (saved.task_status !== 'responded') throw new Error('The response was not confirmed as saved.');
      if (currentSessionHashRef.current === sessionHash) {
        setHistory(prev => prev.map(m => m.id === msg.id ? { ...m, task_status: 'responded' } : m));
      }
    } catch (error) {
      pushToast(getErrorMessage(error, 'Your reminder response could not be saved. Please retry.'));
    } finally {
      actionApprovalsRef.current.delete(actionKey);
    }
  };

  const handleAddToCalendar = async (index: number) => {
    const msg = currentMessages[index];
    const sessionHash = currentSessionHash;
    if (!msg?.task_proposal) return;
    try {
      downloadReminder(msg.task_proposal);
    } catch (error) {
      pushToast(getErrorMessage(error, 'Could not create the calendar event.'));
      return;
    }
    if (msg.task_status !== 'pending') return;
    const updateFn = sessionHash === 'temporary' ? setTempHistory : setHistory;
    updateFn(prev => prev.map((m, i) => (i === index ? { ...m, task_status: 'calendar' } : m)));
    await updateMessageStatusOnServer(index, 'calendar', undefined, sessionHash, msg);
  };

  const handleDeclineTask = (index: number) => {
    const updateFn = currentSessionHash === 'temporary' ? setTempHistory : setHistory;
    updateFn(prev => { const newArr = [...prev]; newArr[index] = { ...newArr[index], task_status: 'declined' }; return newArr; });
    updateMessageStatusOnServer(index, 'declined');
  };

  const handleApproveActionBridge = (index: number) => approveAction(index, 'goal');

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

  // The phone's back gesture closes the sidebar rather than leaving the app.
  useBackClose(isMobile && isMobileDrawerOpen, () => setIsMobileDrawerOpen(false));
  useBackClose(commandPaletteOpen, () => setCommandPaletteOpen(false));
  useBackClose(shortcutsOpen, () => setShortcutsOpen(false));
  useBackClose(showAuditWizard, () => setShowAuditWizard(false));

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


  return (
    <GameProvider notify={pushToast}>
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
            onOpenPasscodeModal={loginRequired ? () => {
              openSettings('security');
              if (isMobile) setIsMobileDrawerOpen(false);
            } : undefined}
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
            {currentSessionHash !== 'temporary' && hasOlderHistory && (
              <button className="btn-secondary" onClick={loadOlderHistory} disabled={loadingOlderHistory}>
                {loadingOlderHistory ? 'Loading older messages…' : 'Load older messages'}
              </button>
            )}
            {currentMessages.length === 0 && !isCurrentSessionStreaming && !startupFailures[currentSessionHash] ? (
              <WelcomeScreen
                userName={userName}
                isTemporary={currentSessionHash === 'temporary'}
                opener={showOpener}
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
                    key={msg.id ?? (msg.turn_id ? `${msg.turn_id}:${msg.role}` : index)}
                    msg={msg}
                    index={index}
                    currentSessionHash={currentSessionHash}
                    rating={ratedMessages[messageKey(currentSessionHash, msg, index)]}
                    isThoughtOpen={!!openThoughtIds[messageKey(currentSessionHash, msg, index)]}
                    isStreaming={isCurrentSessionStreaming}
                    onToggleThought={toggleThought}
                    onFeedback={handleFeedback}
                    isSpeaking={currentlySpeakingIndex === index}
                    onSpeakToggle={handleToggleSpeakMessage}
                    onApproveTask={handleApproveTask}
                    onDeclineTask={handleDeclineTask}
                    onAddToCalendar={handleAddToCalendar}
                    onApproveActionBridge={handleApproveActionBridge}
                    onDeclineActionBridge={handleDeclineActionBridge}
                    onRegenerate={handleRegenerateMessage}
                    onEditUserMessage={(content) => {
                      setInputValue(content);
                      if (textareaRef.current) textareaRef.current.focus();
                    }}
                    onActionClick={handleReminderResponse}
                  />
                ))}

                {/* Streaming UI */}
                {startupFailures[currentSessionHash] && (
                  <div role="alert">
                    <p>{startupFailures[currentSessionHash].message}</p>
                    {startupFailures[currentSessionHash].partial && <details><summary>Copy unsaved reply</summary><pre style={{ whiteSpace: 'pre-wrap' }}>{startupFailures[currentSessionHash].partial}</pre></details>}
                    <button className="btn-secondary" onClick={() => {
                      const failure = startupFailures[currentSessionHash];
                      if (failure.plan) void handleProceedResearch(failure.plan, failure.text, failure.turnId);
                      else void handleSendMessage(failure.text, failure);
                    }}>Retry</button>
                  </div>
                )}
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

        {showSuggestions && (
          <div className="suggestion-dock">
            <SuggestionPrompt suggestions={pendingSuggestions} onResolved={handleSuggestionResolved} onNotify={pushToast} />
          </div>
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
          onSend={handleSendMessage}
          onStop={handleStopMessage}
          onStartRecording={startRecording}
          onCancelRecording={cancelRecording}
          onStopAndTranscribe={stopAndTranscribe}
          onToggleWebSearch={() => { setWebSearchEnabled(!webSearchEnabled); setDeepSearchEnabled(false); }}
          onToggleDeepSearch={() => { setDeepSearchEnabled(!deepSearchEnabled); setWebSearchEnabled(false); }}
          onStartVoiceMode={openVoiceMode}
          textareaRef={textareaRef}
        />
      </AppShell>

      {voiceMode && (
        <VoiceMode
          isThinking={isCurrentSessionStreaming || !!queuedSpeech}
          isSpeaking={mentorSpeaking}
          caption={voiceCaption}
          onUtterance={handleUtterance}
          onInterrupt={interruptMentor}
          onClose={closeVoiceMode}
        />
      )}

      {/* ── Unified Settings Dialog ── */}
      <SettingsDialog
        isOpen={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        initialSection={settingsSection}
        userId={String(userId)}
        onOpenLifeAudit={() => setShowAuditWizard(true)}
        onLockNow={onLogout}
        loginRequired={loginRequired}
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
    </GameProvider>
  );
}
