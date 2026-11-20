import { privateFetch } from '../utils/apiClient';
import { useState, useEffect, useCallback } from 'react';
import { API_BASE } from '../config';

export interface LifeTickerData {
  current_time: string;
  current_date: string;
  waketime: string;
  bedtime: string;
  phase: string;
  phase_label: string;
  progress_pct: number;
  seconds_remaining: number;
  time_left_label: string;
  total_waking_hours: number;
}

export function useTicker(userId: string | number) {
  const [tickerData, setTickerData] = useState<LifeTickerData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchTicker = useCallback(async () => {
    try {
      const res = await privateFetch(`${API_BASE}/api/checkin/ticker?user_id=${userId}`);
      if (res.ok) {
        const data: LifeTickerData = await res.json();
        setTickerData(data);
        setError(null);
      }
    } catch {
      setError('Could not connect to ticker');
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await privateFetch(`${API_BASE}/api/checkin/ticker?user_id=${userId}`);
        if (res.ok) {
          const data: LifeTickerData = await res.json();
          if (!ignore) {
            setTickerData(data);
            setError(null);
          }
        }
      } catch {
        if (!ignore) {
          setError('Could not connect to ticker');
        }
      } finally {
        if (!ignore) {
          setLoading(false);
        }
      }
    }

    load();
    const interval = setInterval(load, 60000);
    return () => {
      ignore = true;
      clearInterval(interval);
    };
  }, [userId]);

  // Local second-by-second countdown tick
  const hasTicker = tickerData !== null;
  useEffect(() => {
    if (!hasTicker) return;

    const tickTimer = setInterval(() => {
      setTickerData((prev) => {
        if (!prev || prev.seconds_remaining <= 0) return prev;
        const newSeconds = Math.max(0, prev.seconds_remaining - 1);
        const hours = Math.floor(newSeconds / 3600);
        const mins = Math.floor((newSeconds % 3600) / 60);
        return {
          ...prev,
          seconds_remaining: newSeconds,
          time_left_label: `${hours}h ${mins}m remaining today`,
        };
      });
    }, 1000);

    return () => clearInterval(tickTimer);
  }, [hasTicker]);

  return {
    tickerData,
    loading,
    error,
    refreshTicker: fetchTicker,
  };
}
