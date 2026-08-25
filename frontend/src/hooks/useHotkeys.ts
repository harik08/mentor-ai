import { useEffect, useRef } from 'react';

export interface HotkeyMap {
  [combo: string]: (e: KeyboardEvent) => void;
}

function isInputTarget(target: EventTarget | null): boolean {
  if (!target || !(target instanceof HTMLElement)) return false;
  const tagName = target.tagName.toLowerCase();
  return (
    tagName === 'input' ||
    tagName === 'textarea' ||
    tagName === 'select' ||
    target.isContentEditable ||
    target.getAttribute('role') === 'textbox'
  );
}

export function parseHotkeyCombo(e: KeyboardEvent): string {
  const parts: string[] = [];
  const isMod = e.metaKey || e.ctrlKey;
  if (isMod) parts.push('mod');
  if (e.shiftKey) parts.push('shift');
  if (e.altKey) parts.push('alt');

  let key = e.key.toLowerCase();
  if (key === 'escape') key = 'esc';
  if (key === 'control' || key === 'meta' || key === 'shift' || key === 'alt') {
    return '';
  }

  parts.push(key);
  return parts.join('+');
}

export function useHotkeys(keyMap: HotkeyMap, enabled: boolean = true) {
  const mapRef = useRef<HotkeyMap>(keyMap);

  useEffect(() => {
    mapRef.current = keyMap;
  }, [keyMap]);

  useEffect(() => {
    if (!enabled) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      const combo = parseHotkeyCombo(e);
      if (!combo) return;

      const handler = mapRef.current[combo];
      if (!handler) return;

      const inInput = isInputTarget(e.target);
      const isModifierCombo = e.metaKey || e.ctrlKey;
      const isEscape = combo === 'esc' || combo === 'escape' || combo === 'shift+esc' || combo === 'shift+escape';

      // Ignore plain keys in inputs/textareas unless combo uses mod key or is escape
      if (inInput && !isModifierCombo && !isEscape) {
        return;
      }

      e.preventDefault();
      handler(e);
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
    };
  }, [enabled]);
}
