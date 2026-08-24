import { useEffect } from 'react';

/**
 * Autosizes a textarea DOM node based on scrollHeight, clamped to maxHeight.
 * Resets cleanly to auto before measurement to ensure height shrinks when text is deleted.
 */
export function useAutosizeTextarea(
  textareaRef: React.RefObject<HTMLTextAreaElement | null>,
  value: string,
  maxHeight = 200,
  minHeight = 24
) {
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;

    el.style.height = 'auto';

    if (!value) {
      el.style.height = `${minHeight}px`;
      return;
    }

    const nextHeight = Math.min(el.scrollHeight, maxHeight);
    el.style.height = `${nextHeight}px`;
  }, [textareaRef, value, maxHeight, minHeight]);
}
