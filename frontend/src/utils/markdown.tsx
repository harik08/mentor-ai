import React from 'react';
import { Markdown } from '../components/chat/Markdown';

/**
 * @deprecated Use `src/components/chat/Markdown.tsx` directly.
 * Kept as a backward-compatible wrapper.
 */
export function parseMarkdown(text: string): React.ReactNode {
  if (!text) return null;
  return <Markdown content={text} />;
}
