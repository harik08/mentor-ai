// Audio queue player and TTS utilities extracted from App.tsx

export class AudioQueuePlayer {
  private queue: string[] = [];
  private activeAudio: HTMLAudioElement | null = null;
  private isPlaying = false;
  private onEndedCallback: (() => void) | null = null;
  private unlocked = false;
  private onErrorCallback: ((message: string) => void) | null = null;

  constructor(onEnded?: () => void, onError?: (message: string) => void) {
    this.onEndedCallback = onEnded || null;
    this.onErrorCallback = onError || null;
  }

  /** Call from any real user gesture to satisfy the autoplay policy. */
  public unlock() {
    if (this.unlocked) return;
    const silent = new Audio(
      'data:audio/mp3;base64,//uQxAAAAAAAAAAAAAAAAAAAAAAAWGluZwAAAA8AAAACAAACcQCA'
    );
    silent.volume = 0;
    silent.play().then(() => { this.unlocked = true; }).catch(() => { /* next gesture retries */ });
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
      if (err && err.name === 'NotAllowedError') {
        this.onErrorCallback?.('Tap anywhere to enable spoken responses.');
      }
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

export const filterTextForTTS = (text: string): string => {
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

export const detectSentences = (text: string, isDone: boolean) => {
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
