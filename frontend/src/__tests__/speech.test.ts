import { describe, it, expect } from 'vitest';
import { chunkForSpeech, pickDefaultVoice, type DeviceVoice } from '../utils/speech';

const voice = (over: Partial<DeviceVoice>): DeviceVoice => ({
  voiceURI: 'uri', name: 'Voice', lang: 'en-US', localService: true, quality: 'standard', ...over,
});

describe('chunkForSpeech', () => {
  it('returns nothing for empty input', () => {
    expect(chunkForSpeech('')).toEqual([]);
  });

  it('keeps short text in one utterance', () => {
    expect(chunkForSpeech('Close out your day.')).toEqual(['Close out your day.']);
  });

  it('never exceeds the chunk ceiling', () => {
    const long = 'This is a sentence about system design. '.repeat(20);
    for (const chunk of chunkForSpeech(long, 200)) {
      expect(chunk.length).toBeLessThanOrEqual(200);
    }
  });

  it('splits a single over-long sentence with no punctuation', () => {
    const chunks = chunkForSpeech('word '.repeat(200), 100);
    expect(chunks.length).toBeGreaterThan(1);
  });
});

describe('pickDefaultVoice', () => {
  it('prefers premium over standard', () => {
    const chosen = pickDefaultVoice([
      voice({ voiceURI: 'std', quality: 'standard' }),
      voice({ voiceURI: 'prem', name: 'Ava (Premium)', quality: 'premium' }),
    ]);
    expect(chosen).toBe('prem');
  });

  it('prefers en-US over en-AU at equal quality', () => {
    const chosen = pickDefaultVoice([
      voice({ voiceURI: 'au', lang: 'en-AU' }),
      voice({ voiceURI: 'us', lang: 'en-US' }),
    ]);
    expect(chosen).toBe('us');
  });

  it('falls back to the first voice when none are English', () => {
    expect(pickDefaultVoice([voice({ voiceURI: 'hi', lang: 'hi-IN' })])).toBe('hi');
  });
});
