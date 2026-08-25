import { useState, useRef, useCallback, useEffect, useLayoutEffect } from 'react';

export function useAutoScroll(
  containerRef: React.RefObject<HTMLElement | null>,
  dependencies: unknown[] = [],
  threshold: number = 64
) {
  const [isPinned, setIsPinned] = useState(true);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const isPinnedRef = useRef(true);

  const checkIsPinned = useCallback(() => {
    const el = containerRef.current;
    if (!el) return true;
    const distanceToBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    return distanceToBottom <= threshold;
  }, [containerRef, threshold]);

  const handleScroll = useCallback(() => {
    const pinned = checkIsPinned();
    isPinnedRef.current = pinned;
    setIsPinned(pinned);
    setShowScrollButton(!pinned);
  }, [checkIsPinned]);

  const scrollToBottom = useCallback(
    (smooth: boolean = true) => {
      const el = containerRef.current;
      if (!el) return;
      isPinnedRef.current = true;
      setIsPinned(true);
      setShowScrollButton(false);
      el.scrollTo({
        top: el.scrollHeight,
        behavior: smooth ? 'smooth' : 'auto',
      });
    },
    [containerRef]
  );

  // Auto-scroll to bottom on dependencies change if pinned
  useLayoutEffect(() => {
    if (isPinnedRef.current && containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencies);

  // Listen to scroll events on container
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    el.addEventListener('scroll', handleScroll, { passive: true });
    return () => {
      el.removeEventListener('scroll', handleScroll);
    };
  }, [containerRef, handleScroll]);

  return {
    isPinned,
    showScrollButton,
    scrollToBottom,
  };
}
