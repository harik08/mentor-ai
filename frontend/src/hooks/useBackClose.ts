import { useEffect, useRef } from 'react';

/**
 * Makes the phone's back gesture (and the browser's Back button) close the open
 * screen instead of leaving the app. Screens stack: Back closes the newest first.
 */
interface Entry { close: () => void; alive: boolean }

const stack: Entry[] = [];
let ignoredPops = 0;
let closedByApp = 0;
let flushScheduled = false;

if (typeof window !== 'undefined') {
  window.addEventListener('popstate', () => {
    if (ignoredPops > 0) { ignoredPops -= 1; return; }
    stack.pop()?.close();
  });
}

/** Screens closed with their own buttons leave history entries behind; remove them together. */
function flushHistory() {
  flushScheduled = false;
  if (!closedByApp) return;
  const count = closedByApp;
  closedByApp = 0;
  ignoredPops += 1;
  window.history.go(-count);
}

export function useBackClose(open: boolean, onClose: () => void) {
  const close = useRef(onClose);
  useEffect(() => { close.current = onClose; });
  const current = useRef<Entry | null>(null);

  useEffect(() => {
    if (!open) return;
    let entry = current.current;
    if (entry && stack.includes(entry)) {
      entry.alive = true; // the effect re-ran while the screen stayed open
    } else {
      entry = { close: () => close.current(), alive: true };
      current.current = entry;
      stack.push(entry);
      window.history.pushState({ mentorScreen: stack.length }, '');
    }
    const mine = entry;
    return () => {
      mine.alive = false;
      setTimeout(() => {
        const index = stack.indexOf(mine);
        if (mine.alive || index < 0) return;
        stack.splice(index, 1);
        closedByApp += 1;
        if (!flushScheduled) {
          flushScheduled = true;
          setTimeout(flushHistory, 0);
        }
      }, 0);
    };
  }, [open]);
}
