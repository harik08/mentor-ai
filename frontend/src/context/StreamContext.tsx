/* eslint-disable react-refresh/only-export-components */
import React, { createContext, useContext, useRef, useMemo } from 'react';
import type { StreamState } from '../types';

export type StreamListener = (state: StreamState | undefined) => void;

export interface StreamApi {
  get(hash: string): StreamState | undefined;
  set(hash: string, next: StreamState): void;
  clear(hash: string): void;
  subscribe(hash: string, fn: StreamListener): () => void;
  isStreaming(hash: string): boolean;
}

export const StreamContext = createContext<StreamApi | null>(null);

export const StreamProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const mapRef = useRef<Map<string, StreamState>>(new Map());
  const listenersRef = useRef<Map<string, Set<StreamListener>>>(new Map());

  const api = useMemo<StreamApi>(() => ({
    get(hash: string) {
      return mapRef.current.get(hash);
    },
    set(hash: string, next: StreamState) {
      mapRef.current.set(hash, next);
      const listeners = listenersRef.current.get(hash);
      if (listeners) {
        listeners.forEach((fn) => fn(next));
      }
    },
    clear(hash: string) {
      mapRef.current.delete(hash);
      const listeners = listenersRef.current.get(hash);
      if (listeners) {
        listeners.forEach((fn) => fn(undefined));
      }
    },
    subscribe(hash: string, fn: StreamListener) {
      if (!listenersRef.current.has(hash)) {
        listenersRef.current.set(hash, new Set());
      }
      listenersRef.current.get(hash)!.add(fn);
      fn(mapRef.current.get(hash));
      return () => {
        const set = listenersRef.current.get(hash);
        if (set) {
          set.delete(fn);
          if (set.size === 0) {
            listenersRef.current.delete(hash);
          }
        }
      };
    },
    isStreaming(hash: string) {
      return mapRef.current.has(hash);
    }
  }), []);

  return (
    <StreamContext.Provider value={api}>
      {children}
    </StreamContext.Provider>
  );
};

export const useStream = (): StreamApi => {
  const context = useContext(StreamContext);
  if (!context) {
    throw new Error('useStream must be used within a StreamProvider');
  }
  return context;
};
