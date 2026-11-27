import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE } from '../../config';
import { useBackClose } from '../../hooks/useBackClose';
import { fetchJsonWithRetry, getErrorMessage } from '../../utils/apiClient';
import { playCue } from '../../utils/cues';
import { encodeWav } from '../../utils/wav';

export interface VoiceModeProps {
  /** The mentor is writing a reply. */
  isThinking: boolean;
  /** The mentor's voice is playing or about to play. */
  isSpeaking: boolean;
  /** Latest mentor reply text, shown as captions. */
  caption: string;
  onUtterance: (text: string) => void;
  /** Silence the mentor because the owner started talking or tapped. */
  onInterrupt: () => void;
  onClose: () => void;
}

type Phase = 'starting' | 'listening' | 'hearing' | 'holding' | 'transcribing' | 'thinking' | 'speaking' | 'muted' | 'error';

const LABELS: Record<Phase, string> = {
  starting: 'Getting ready…',
  listening: 'Listening',
  hearing: 'Go on, I’m with you',
  holding: 'Take your time · I’ll wait',
  transcribing: 'Got it…',
  thinking: 'Thinking…',
  speaking: 'Speaking · talk or tap to interrupt',
  muted: 'Microphone off',
  error: 'Voice is unavailable',
};

/** In automatic mode, a pause this long ends your turn. */
const END_OF_TURN_MS = 1800;
// While the mentor speaks, require a clearer voice so speaker echo does not interrupt it.
const THRESHOLD = 0.5;
const THRESHOLD_WHILE_SPEAKING = 0.85;

const stored = (key: string, fallback: boolean) => {
  try {
    const value = localStorage.getItem(key);
    return value === null ? fallback : value === 'true';
  } catch { return fallback; }
};
const store = (key: string, value: boolean) => {
  try { localStorage.setItem(key, String(value)); } catch { /* private window */ }
};

interface Detector {
  start: () => Promise<void>;
  pause: () => Promise<void>;
  destroy: () => Promise<void>;
  setOptions: (options: object) => void;
}

export function VoiceMode({ isThinking, isSpeaking, caption, onUtterance, onInterrupt, onClose }: VoiceModeProps) {
  const [ready, setReady] = useState(false);
  const [muted, setMuted] = useState(false);
  const [hearing, setHearing] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [heard, setHeard] = useState('');
  const [held, setHeld] = useState('');
  const [error, setError] = useState('');
  const [waitForMe, setWaitForMe] = useState(() => stored('mentor_voice_wait', false));
  const [sounds, setSounds] = useState(() => stored('mentor_voice_sounds', true));
  const vadRef = useRef<Detector | null>(null);
  const orbRef = useRef<HTMLButtonElement>(null);
  const queueRef = useRef<Promise<void>>(Promise.resolve());
  const heldRef = useRef('');
  const waitRef = useRef(waitForMe);
  const callbacks = useRef({ onUtterance, onInterrupt, isSpeaking, sounds });
  useEffect(() => { callbacks.current = { onUtterance, onInterrupt, isSpeaking, sounds }; });
  useBackClose(true, onClose);

  const deliver = useCallback((text: string) => {
    setHeard(text);
    if (callbacks.current.sounds) playCue('sent');
    callbacks.current.onUtterance(text);
  }, []);

  /** Sends everything said while the mentor was waiting. */
  const sendHeld = useCallback(() => {
    const text = heldRef.current.trim();
    heldRef.current = '';
    setHeld('');
    if (text) deliver(text);
  }, [deliver]);

  const transcribe = useCallback((samples: Float32Array) => {
    // One at a time, so sentences stay in the order they were said.
    queueRef.current = queueRef.current.then(async () => {
      setTranscribing(true);
      try {
        const form = new FormData();
        form.append('file', encodeWav(samples), 'speech.wav');
        const data = await fetchJsonWithRetry<{ text?: string }>(`${API_BASE}/api/audio/transcribe`, { method: 'POST', body: form });
        const text = data.text?.trim();
        setError('');
        if (!text) return;
        if (waitRef.current) {
          heldRef.current = `${heldRef.current} ${text}`.trim();
          setHeld(heldRef.current);
        } else {
          deliver(text);
        }
      } catch (failure) {
        setError(getErrorMessage(failure, 'I could not hear that. Please say it again.'));
      } finally {
        setTranscribing(false);
      }
    });
  }, [deliver]);

  useEffect(() => {
    let cancelled = false;
    let wakeLock: WakeLockSentinel | null = null;
    (async () => {
      try {
        if (!window.isSecureContext || !navigator.mediaDevices) throw new Error('The microphone needs HTTPS or this laptop (127.0.0.1).');
        const library = await import('@ricky0123/vad-web');
        // The package is CommonJS: the dev server exposes it only as a default export.
        type Library = { MicVAD: (typeof import('@ricky0123/vad-web'))['MicVAD'] };
        const loaded = library as unknown as Partial<Library> & { default?: Partial<Library> };
        const MicVAD = (loaded.default?.MicVAD ?? loaded.MicVAD)!;
        const vad = await MicVAD.new({
          model: 'v5',
          baseAssetPath: '/vad/',
          onnxWASMBasePath: '/vad/',
          positiveSpeechThreshold: THRESHOLD,
          negativeSpeechThreshold: THRESHOLD - 0.15,
          redemptionMs: END_OF_TURN_MS,
          preSpeechPadMs: 320,
          minSpeechMs: 320,
          // Pausing (to send or mute) keeps the words already spoken.
          submitUserSpeechOnPause: true,
          getStream: () => navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
          }),
          onSpeechStart: () => setHearing(true),
          // Interrupt only once it is clearly speech, not a cough or a click.
          onSpeechRealStart: () => { if (callbacks.current.isSpeaking) callbacks.current.onInterrupt(); },
          onVADMisfire: () => setHearing(false),
          onSpeechEnd: (samples: Float32Array) => { setHearing(false); transcribe(samples); },
          onFrameProcessed: (probabilities: { isSpeech: number }) => {
            orbRef.current?.style.setProperty('--voice-level', probabilities.isSpeech.toFixed(2));
          },
        });
        if (cancelled) { await vad.destroy(); return; }
        vadRef.current = vad;
        await vad.start();
        setReady(true);
        wakeLock = (await navigator.wakeLock?.request('screen').catch(() => null)) ?? null;
      } catch (failure) {
        console.error('Voice mode could not start:', failure);
        if (!cancelled) {
          setError(failure instanceof DOMException && failure.name === 'NotAllowedError'
            ? 'Allow microphone access for this page, then open voice mode again.'
            : getErrorMessage(failure, 'Could not start the microphone.'));
        }
      }
    })();
    return () => {
      cancelled = true;
      void vadRef.current?.destroy();
      vadRef.current = null;
      void wakeLock?.release();
    };
  }, [transcribe]);

  useEffect(() => {
    const threshold = isSpeaking ? THRESHOLD_WHILE_SPEAKING : THRESHOLD;
    vadRef.current?.setOptions({ positiveSpeechThreshold: threshold, negativeSpeechThreshold: threshold - 0.15 });
  }, [isSpeaking, ready]);

  const toggleWait = () => {
    const next = !waitForMe;
    waitRef.current = next;
    setWaitForMe(next);
    store('mentor_voice_wait', next);
    if (!next) sendHeld();
  };

  /** Finish the sentence in progress, then send the whole story. */
  const finishTurn = async () => {
    if (hearing && vadRef.current) {
      await vadRef.current.pause();
      if (!muted) await vadRef.current.start();
      setHearing(false);
    }
    await queueRef.current;
    sendHeld();
  };

  const toggleMute = () => {
    const next = !muted;
    setMuted(next);
    setHearing(false);
    void (next ? vadRef.current?.pause() : vadRef.current?.start());
  };

  const toggleSounds = () => {
    setSounds(!sounds);
    store('mentor_voice_sounds', !sounds);
  };

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') { event.stopPropagation(); onClose(); } };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [onClose]);

  const phase: Phase = !ready ? (error ? 'error' : 'starting')
    : hearing ? 'hearing'
    : isSpeaking ? 'speaking'
    : transcribing ? 'transcribing'
    : isThinking ? 'thinking'
    : muted ? 'muted'
    : waitForMe && held ? 'holding'
    : 'listening';

  // A sound when it becomes your turn, and when the mentor starts to answer.
  const previousPhase = useRef<Phase>('starting');
  useEffect(() => {
    const before = previousPhase.current;
    previousPhase.current = phase;
    if (!sounds || before === phase) return;
    if (phase === 'listening' && ['starting', 'speaking', 'thinking', 'muted'].includes(before)) playCue('listening');
    if (phase === 'speaking' && before === 'thinking') playCue('speaking');
  }, [phase, sounds]);

  const canSend = waitForMe && (held !== '' || hearing || transcribing);

  return (
    <div className="voice-overlay" role="dialog" aria-modal="true" aria-label="Voice conversation">
      <div className="voice-top">
        <button type="button" className="voice-pill" onClick={onClose} aria-label="Back to chat">‹ Back</button>
        <button type="button" className="voice-pill" onClick={toggleSounds} aria-pressed={sounds}>
          Sounds {sounds ? 'on' : 'off'}
        </button>
      </div>
      <div className="voice-stage">
        <button
          ref={orbRef}
          type="button"
          className={`voice-orb voice-orb--${phase}`}
          onClick={() => { if (isSpeaking) onInterrupt(); else if (canSend) void finishTurn(); }}
          aria-label={isSpeaking ? 'Interrupt the mentor' : LABELS[phase]}
        >
          <span className="voice-orb-core" />
        </button>
        <p className="voice-status" role="status">{LABELS[phase]}</p>
        <div className="voice-captions">
          {held ? <p className="voice-caption voice-caption--held">{held}</p> : (
            <>
              {heard && <p className="voice-caption voice-caption--you">{heard}</p>}
              {caption && <p className="voice-caption">{caption}</p>}
            </>
          )}
        </div>
        {error && <p className="voice-error" role="alert">{error}</p>}
      </div>

      <div className="voice-footer">
        {canSend && (
          <button type="button" className="voice-send" onClick={() => void finishTurn()}>
            I’m done, reply
          </button>
        )}
        <button type="button" className={`voice-wait ${waitForMe ? 'is-active' : ''}`} onClick={toggleWait} aria-pressed={waitForMe}>
          <strong>{waitForMe ? '✓ Wait until I’m done' : 'Wait until I’m done'}</strong>
          <span>{waitForMe ? 'I listen through your pauses until you press “I’m done”.' : 'Off: I reply after a short pause.'}</span>
        </button>
        <div className="voice-controls">
          <button type="button" className={`voice-btn ${muted ? 'is-active' : ''}`} onClick={toggleMute} disabled={!ready} aria-pressed={muted}>
            {muted ? 'Unmute' : 'Mute'}
          </button>
          <button type="button" className="voice-btn voice-btn--end" onClick={onClose} autoFocus>
            End
          </button>
        </div>
      </div>
    </div>
  );
}

export default VoiceMode;
