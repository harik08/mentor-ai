/** Short, quiet sounds so you know what the mentor is doing without looking. */
export type Cue = 'listening' | 'sent' | 'speaking';

const NOTES: Record<Cue, number[]> = {
  listening: [523, 784], // rising: your turn
  sent: [660, 440], // falling: got it
  speaking: [392], // one soft note: mentor's turn
};

let context: AudioContext | null = null;

/** Call from a tap so phones allow sound later. */
export function unlockCues(): void {
  const Audio = typeof window === 'undefined' ? undefined : window.AudioContext;
  if (!Audio) return;
  context ??= new Audio();
  void context.resume?.();
}

export function playCue(cue: Cue): void {
  if (!context) return;
  const start = context.currentTime;
  NOTES[cue].forEach((frequency, index) => {
    const at = start + index * 0.09;
    const oscillator = context!.createOscillator();
    const gain = context!.createGain();
    oscillator.type = 'sine';
    oscillator.frequency.value = frequency;
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(0.08, at + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.11);
    oscillator.connect(gain).connect(context!.destination);
    oscillator.start(at);
    oscillator.stop(at + 0.12);
  });
}
