import { useSyncExternalStore } from 'react';

/**
 * Reactive media query hook using useSyncExternalStore.
 * SSR-safe, no effect-setState cascading renders.
 */
export function useMediaQuery(query: string): boolean {
  const subscribe = (onStoreChange: () => void) => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
      return () => {};
    }

    const mql = window.matchMedia(query);
    if (mql.addEventListener) {
      mql.addEventListener('change', onStoreChange);
      return () => mql.removeEventListener('change', onStoreChange);
    } else {
      mql.addListener(onStoreChange);
      return () => mql.removeListener(onStoreChange);
    }
  };

  const getSnapshot = () => {
    if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
      return window.matchMedia(query).matches;
    }
    return false;
  };

  const getServerSnapshot = () => false;

  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}
