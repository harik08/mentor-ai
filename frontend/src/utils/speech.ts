import { privateFetch } from './apiClient';
/**
 * Device-side speech synthesis (Web Speech API) — the primary TTS path.
 * The iOS Safari behaviours this works around are listed in the Workstream B table.
 */

export interface DeviceVoice {
  voiceURI: string;
  name: string;
  lang: string;
  localService: boolean;
  quality: 'premium' | 'enhanced' | 'standard';
}

export interface SpeechPrefs {
  voiceURI: string;
  rate: number;
  pitch: number;
  volume: number;
}

/** Anything the app can speak through. */
export interface SpeechSink {
  speak(text: string): void;
  stop(): void;
  primeOnce(): void;
}

const MAX_CHUNK_CHARS = 200;
const WATCHDOG_PAD_MS = 3000;
const LANG_PREFERENCE = ['en-US', 'en-GB', 'en-IN', 'en-AU', 'en'];

export function isDeviceSpeechSupported(): boolean {
  return (
    typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    typeof SpeechSynthesisUtterance !== 'undefined'
  );
}

function classifyQuality(name: string): DeviceVoice['quality'] {
  const n = name.toLowerCase();
  if (n.includes('premium')) return 'premium';
  if (n.includes('enhanced')) return 'enhanced';
  return 'standard';
}

/** iOS truncates long utterances, so speak in sentence-sized pieces. */
export function chunkForSpeech(text: string, maxChars = MAX_CHUNK_CHARS): string[] {
  const clean = (text || '').replace(/\s+/g, ' ').trim();
  if (!clean) return [];
  if (clean.length <= maxChars) return [clean];

  const out: string[] = [];
  let buf = '';
  const parts = clean.match(/[^.!?;:]+[.!?;:]*\s*/g) || [clean];

  const flush = () => {
    if (buf.trim()) out.push(buf.trim());
    buf = '';
  };

  for (const part of parts) {
    if (buf && (buf + part).length > maxChars) flush();
    if (part.length > maxChars) {
      for (const word of part.split(' ')) {
        if (buf && `${buf} ${word}`.length > maxChars) flush();
        buf = buf ? `${buf} ${word}` : word;
      }
    } else {
      buf += part;
    }
  }
  flush();
  return out;
}

/** Best available English voice: quality first, then locale, then local (offline) voices. */
export function pickDefaultVoice(voices: DeviceVoice[]): string {
  const english = voices.filter((v) => v.lang.toLowerCase().startsWith('en'));
  if (english.length === 0) return voices[0]?.voiceURI || '';

  const qualityRank = { premium: 0, enhanced: 1, standard: 2 } as const;
  const langRank = (lang: string) => {
    const idx = LANG_PREFERENCE.findIndex((l) => lang.toLowerCase().startsWith(l.toLowerCase()));
    return idx === -1 ? LANG_PREFERENCE.length : idx;
  };

  const sorted = [...english].sort((a, b) => {
    if (qualityRank[a.quality] !== qualityRank[b.quality]) {
      return qualityRank[a.quality] - qualityRank[b.quality];
    }
    if (langRank(a.lang) !== langRank(b.lang)) return langRank(a.lang) - langRank(b.lang);
    if (a.localService !== b.localService) return a.localService ? -1 : 1;
    return a.name.localeCompare(b.name);
  });

  return sorted[0].voiceURI;
}

const toDeviceVoice = (v: SpeechSynthesisVoice): DeviceVoice => ({
  voiceURI: v.voiceURI,
  name: v.name,
  lang: v.lang,
  localService: v.localService,
  quality: classifyQuality(v.name),
});

/** getVoices() is empty on the first call in Safari and Chrome; wait for it. */
export function getDeviceVoices(timeoutMs = 2500): Promise<DeviceVoice[]> {
  if (!isDeviceSpeechSupported()) return Promise.resolve([]);
  const synth = window.speechSynthesis;

  const immediate = synth.getVoices();
  if (immediate.length > 0) return Promise.resolve(immediate.map(toDeviceVoice));

  return new Promise((resolve) => {
    let settled = false;
    const finish = () => {
      if (settled) return;
      settled = true;
      window.clearInterval(poll);
      window.clearTimeout(bail);
      synth.removeEventListener('voiceschanged', finish);
      resolve(synth.getVoices().map(toDeviceVoice));
    };
    synth.addEventListener('voiceschanged', finish);
    const poll = window.setInterval(() => {
      if (synth.getVoices().length > 0) finish();
    }, 200);
    const bail = window.setTimeout(finish, timeoutMs);
  });
}

export class DeviceSpeechEngine implements SpeechSink {
  private queue: string[] = [];
  private speaking = false;
  private primed = false;
  private watchdog: number | null = null;
  private voices: SpeechSynthesisVoice[] = [];
  private prefs: SpeechPrefs = { voiceURI: '', rate: 1, pitch: 1, volume: 1 };
  private onEnded: (() => void) | null;
  private onError: ((message: string) => void) | null;

  constructor(onEnded?: () => void, onError?: (message: string) => void) {
    this.onEnded = onEnded || null;
    this.onError = onError || null;
    if (!isDeviceSpeechSupported()) return;

    this.voices = window.speechSynthesis.getVoices();
    this.refreshVoices = this.refreshVoices.bind(this);
    this.handleVisibility = this.handleVisibility.bind(this);
    window.speechSynthesis.addEventListener('voiceschanged', this.refreshVoices);
    document.addEventListener('visibilitychange', this.handleVisibility);
  }

  private refreshVoices() {
    this.voices = window.speechSynthesis.getVoices();
  }

  private handleVisibility() {
    // iOS kills speech when the app is backgrounded; drop the queue so it cannot resume mid-sentence.
    if (document.visibilityState === 'hidden') this.stop();
  }

  public dispose() {
    if (!isDeviceSpeechSupported()) return;
    window.speechSynthesis.removeEventListener('voiceschanged', this.refreshVoices);
    document.removeEventListener('visibilitychange', this.handleVisibility);
    this.stop();
  }

  public setPrefs(prefs: Partial<SpeechPrefs>) {
    this.prefs = { ...this.prefs, ...prefs };
  }

  public get isPrimed() {
    return this.primed;
  }

  /** Must run inside a real user gesture. iOS silently drops speak() until this has happened. */
  public primeOnce(): void {
    if (this.primed || !isDeviceSpeechSupported()) return;
    try {
      const u = new SpeechSynthesisUtterance(' ');
      u.volume = 0;
      u.rate = 2;
      window.speechSynthesis.speak(u);
      this.primed = true;
    } catch {
      // left unprimed; the next gesture retries
    }
  }

  public speak(text: string): void {
    if (!isDeviceSpeechSupported()) {
      this.onError?.('This browser cannot speak text. Switch Settings → Speech → Engine to Server voice.');
      return;
    }
    if (!this.primed) {
      this.onError?.('Tap anywhere once to enable spoken replies.');
      return;
    }
    const chunks = chunkForSpeech(text);
    if (chunks.length === 0) return;
    this.queue.push(...chunks);
    if (!this.speaking) this.next();
  }

  public stop(): void {
    this.queue = [];
    this.clearWatchdog();
    if (isDeviceSpeechSupported()) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // nothing to cancel
      }
    }
    if (this.speaking) {
      this.speaking = false;
      this.onEnded?.();
    }
  }

  private next(): void {
    const text = this.queue.shift();
    if (text === undefined) {
      this.speaking = false;
      this.clearWatchdog();
      this.onEnded?.();
      return;
    }

    this.speaking = true;
    const u = new SpeechSynthesisUtterance(text);
    const voice = this.voices.find((v) => v.voiceURI === this.prefs.voiceURI);
    if (voice) {
      u.voice = voice;
      u.lang = voice.lang;
    }
    u.rate = this.prefs.rate;
    u.pitch = this.prefs.pitch;
    u.volume = this.prefs.volume;

    const advance = () => {
      this.clearWatchdog();
      this.next();
    };

    u.onend = advance;
    u.onerror = (event) => {
      const err = (event as SpeechSynthesisErrorEvent).error;
      if (err !== 'interrupted' && err !== 'canceled') {
        this.onError?.('The device voice failed. Check Settings → Speech.');
      }
      advance();
    };

    try {
      window.speechSynthesis.speak(u);
      // Safari can leave the queue paused after a cancel(); this is a no-op when it is not.
      window.speechSynthesis.resume();
    } catch {
      advance();
      return;
    }
    this.armWatchdog(text);
  }

  /** iOS occasionally never fires onend. Force the queue forward once the estimate has elapsed. */
  private armWatchdog(text: string): void {
    this.clearWatchdog();
    const wordsPerSecond = 2.7 * Math.max(this.prefs.rate, 0.5);
    const estimateMs = (text.split(' ').length / wordsPerSecond) * 1000 + WATCHDOG_PAD_MS;
    this.watchdog = window.setTimeout(() => {
      this.watchdog = null;
      if (window.speechSynthesis.speaking || window.speechSynthesis.pending) {
        this.watchdog = window.setTimeout(() => {
          this.watchdog = null;
          this.next();
        }, 5000);
        return;
      }
      this.next();
    }, estimateMs);
  }

  private clearWatchdog(): void {
    if (this.watchdog !== null) {
      window.clearTimeout(this.watchdog);
      this.watchdog = null;
    }
  }
}

/**
 * The natural voice that runs on the laptop (/api/audio/tts). Sentences are synthesised
 * one after another and played strictly in the order they were spoken.
 */
export class ServerSpeechEngine implements SpeechSink {
  private apiBase: string;
  private voice: string;
  private speed: number;
  private onEnded?: () => void;
  private onError?: (message: string) => void;
  private onStart?: () => void;
  private audio: HTMLAudioElement | null = null;
  private generation = 0;
  private pending = 0;
  private failed = false;
  private unlocked = false;
  private playing: Promise<void> = Promise.resolve();
  private release: (() => void) | null = null;

  constructor(
    apiBase: string,
    voice: string,
    onEnded?: () => void,
    onError?: (message: string) => void,
    options: { speed?: number; onStart?: () => void } = {},
  ) {
    this.apiBase = apiBase;
    this.voice = voice;
    this.onEnded = onEnded;
    this.onError = onError;
    this.speed = options.speed ?? 1;
    this.onStart = options.onStart;
  }

  public setVoice(voice: string) {
    this.voice = voice;
  }

  /** True while anything is queued, loading or playing. */
  public get isBusy() {
    return this.pending > 0;
  }

  private element(): HTMLAudioElement {
    if (!this.audio) this.audio = new Audio();
    return this.audio;
  }

  /** Call from a user gesture so phones allow later playback. */
  public primeOnce(): void {
    if (this.unlocked || this.pending > 0) return;
    const element = this.element();
    // A tiny silent WAV.
    element.src = 'data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQAAAAA=';
    Promise.resolve(element.play?.()).then(() => { this.unlocked = true; }).catch(() => { /* next gesture retries */ });
  }

  public stop(): void {
    const wasBusy = this.pending > 0;
    this.generation += 1;
    this.pending = 0;
    this.playing = Promise.resolve();
    if (wasBusy) this.audio?.pause();
    this.release?.();
    this.release = null;
    if (wasBusy) this.onEnded?.();
  }

  public speak(text: string): void {
    const generation = this.generation;
    this.pending += 1;
    // Fetch every sentence straight away (the cloud voice takes ~3 s each); playback below stays in order.
    const clip = generation === this.generation ? this.fetchClip(text) : Promise.resolve(null);
    this.playing = this.playing.then(async () => {
      const blob = await clip.catch(() => null);
      if (blob && generation === this.generation) await this.play(blob);
      if (generation !== this.generation) return;
      this.pending -= 1;
      if (this.pending === 0) this.onEnded?.();
    });
  }

  private async fetchClip(text: string): Promise<Blob | null> {
    try {
      const res = await privateFetch(`${this.apiBase}/api/audio/tts`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, voice: this.voice, speed: this.speed }),
      });
      if (res.status === 204) return null;
      if (!res.ok) {
        if (!this.failed) this.onError?.('The voice failed. You can switch voices in Settings → Speech.');
        this.failed = true;
        return null;
      }
      this.failed = false;
      return await res.blob();
    } catch {
      this.onError?.('Could not reach the voice service.');
      return null;
    }
  }

  private play(blob: Blob): Promise<void> {
    return new Promise((resolve) => {
      const element = this.element();
      const url = URL.createObjectURL(blob);
      const finish = () => {
        element.onended = null;
        element.onerror = null;
        URL.revokeObjectURL(url);
        this.release = null;
        resolve();
      };
      this.release = finish;
      element.onended = finish;
      element.onerror = finish;
      element.src = url;
      this.onStart?.();
      Promise.resolve(element.play()).catch((error) => {
        if (error?.name === 'NotAllowedError') this.onError?.('Tap anywhere to enable spoken replies.');
        finish();
      });
    });
  }
}
