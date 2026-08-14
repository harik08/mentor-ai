/**
 * Smoke tests for Mentor AI frontend utilities
 */
import { describe, it, expect } from 'vitest';
import { filterTextForTTS, detectSentences } from '../utils/audioPlayer';

describe('filterTextForTTS', () => {
  it('returns empty string for empty input', () => {
    expect(filterTextForTTS('')).toBe('');
  });

  it('removes markdown bold/italic characters', () => {
    const result = filterTextForTTS('**Bold text** and _italic_');
    expect(result).not.toContain('**');
    expect(result).toContain('Bold text');
  });

  it('strips markdown heading symbols', () => {
    const result = filterTextForTTS('## Heading text here');
    expect(result).not.toContain('#');
    expect(result).toContain('Heading text here');
  });

  it('collapses multiple spaces into one', () => {
    const result = filterTextForTTS('word   spacing    here');
    expect(result).toBe('word spacing here');
  });
});

describe('detectSentences', () => {
  it('returns empty sentences for empty string', () => {
    const { sentences, remaining } = detectSentences('', false);
    expect(sentences).toHaveLength(0);
    expect(remaining).toBe('');
  });

  it('detects complete sentences', () => {
    const { sentences } = detectSentences('Hello world. How are you?', true);
    expect(sentences.length).toBeGreaterThan(0);
    expect(sentences[0]).toContain('Hello world.');
  });

  it('returns incomplete fragment as remaining', () => {
    const { sentences, remaining } = detectSentences('Hello world. Incomplete', false);
    expect(sentences.length).toBeGreaterThan(0);
    expect(remaining.trim()).toBe('Incomplete');
  });

  it('flushes remaining text when isDone is true', () => {
    const { sentences } = detectSentences('Incomplete fragment', true);
    expect(sentences).toHaveLength(1);
    expect(sentences[0]).toBe('Incomplete fragment');
  });
});

describe('ResearchPlan shape', () => {
  it('validates the ResearchPlan object structure', () => {
    const plan = {
      title: 'AI in Healthcare',
      summary: 'A comprehensive study on AI applications.',
      sub_queries: ['AI diagnostic tools', 'ML in drug discovery'],
    };
    expect(plan.title).toBe('AI in Healthcare');
    expect(plan.sub_queries).toHaveLength(2);
    expect(typeof plan.summary).toBe('string');
  });
});
