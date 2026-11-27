import { useEffect, useRef, useState } from 'react';

/** A backlog this large (a pasted block, a returning tab) is shown at once. */
const MAX_BACKLOG = 400;

const prefersInstant = () => typeof window === 'undefined' || !window.requestAnimationFrame
  || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/** Reveals streamed text at a steady pace instead of in network-sized bursts. */
export function useSmoothText(text: string, finished: boolean): string {
  const [shown, setShown] = useState(0);
  const target = useRef(text);
  useEffect(() => { target.current = text; }, [text]);
  const instant = finished || prefersInstant() || text.length - shown > MAX_BACKLOG;
  const behind = shown < text.length;

  useEffect(() => {
    if (!behind) return;
    const frame = requestAnimationFrame(() => {
      setShown((current) => {
        const backlog = target.current.length - current;
        // Speed grows with the backlog, so the reveal never falls far behind.
        return instant || backlog <= 0 ? target.current.length : current + Math.max(1, Math.ceil(backlog / 12));
      });
    });
    return () => cancelAnimationFrame(frame);
  }, [shown, behind, instant]);

  return instant ? text : text.slice(0, shown);
}
