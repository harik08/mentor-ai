import { useSyncExternalStore, useCallback } from 'react';
import { useStream } from '../context/StreamContext';
import type { StreamState } from '../types';

export function useStreamSubscription(hash: string | undefined): StreamState | undefined {
  const streamApi = useStream();

  const subscribe = useCallback(
    (onStoreChange: () => void) => {
      if (!hash) return () => {};
      return streamApi.subscribe(hash, () => {
        onStoreChange();
      });
    },
    [streamApi, hash]
  );

  const getSnapshot = useCallback(() => {
    if (!hash) return undefined;
    return streamApi.get(hash);
  }, [streamApi, hash]);

  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}
