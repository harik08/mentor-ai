// Text helpers for read-aloud.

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
  // A sentence ends at punctuation followed by space, or at a line break. While text is
  // still streaming, punctuation at the very end may be incomplete ("3." of "3.5").
  const sentenceRegex = isDone ? /^[\s\S]*?(?:[.!?]+(?=\s|$)|\n)/ : /^[\s\S]*?(?:[.!?]+(?=\s)|\n)/;

  while (remaining) {
    const match = remaining.match(sentenceRegex);
    if (!match) break;
    if (match[0].trim()) sentences.push(match[0].trim());
    remaining = remaining.substring(match[0].length);
  }

  if (isDone && remaining.trim()) {
    sentences.push(remaining.trim());
    remaining = '';
  }

  return { sentences, remaining };
};
