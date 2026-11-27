import { privateFetch } from '../utils/apiClient';
import React, { useEffect, useState } from 'react';
import { API_BASE } from '../config';
import type { ChatSession } from '../types';
import { formatClock12 } from '../utils/istDate';

interface Routine {
  id: number;
  name: string;
  description: string;
  trigger_type: string;
  schedule_time: string | null;
  is_enabled: number;
}

interface RoutineLauncherProps {
  userId: number;
  onTriggerRoutine: (sessionHash: string, session: ChatSession) => void;
  // Trigger update tick to refresh list when routines are modified
  updateTick?: number;
}

export const RoutineLauncher: React.FC<RoutineLauncherProps> = ({ userId, onTriggerRoutine, updateTick = 0 }) => {
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let isMounted = true;
    const fetchRoutines = async () => {
      try {
        const res = await privateFetch(`${API_BASE}/api/routines/?user_id=${userId}`);
        if (res.ok && isMounted) {
          const data = await res.json();
          const enabled = (data.routines || []).filter((r: Routine) => r.is_enabled === 1);
          setRoutines(enabled);
        }
      } catch (err) {
        if (isMounted) {
          console.error("Error fetching launcher routines:", err);
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    void fetchRoutines();
    return () => {
      isMounted = false;
    };
  }, [userId, updateTick]);

  const handleLaunch = async (id: number) => {
    try {
      const res = await privateFetch(`${API_BASE}/api/routines/${id}/trigger?user_id=${userId}`, {
        method: 'POST'
      });
      if (res.ok) {
        const data = await res.json();
        if (data.session_hash) {
          onTriggerRoutine(data.session_hash, data.session);
        }
      }
    } catch (err) {
      console.error("Error launching routine:", err);
    }
  };

  if (loading && routines.length === 0) return <div className="routines-launcher-loading" role="status" aria-label="Loading routines">…</div>;
  if (routines.length === 0) return null;

  return (
    <div className="sidebar-routines-section">
      <div className="sidebar-section-header">
        <span>Routines & Features</span>
      </div>
      <div className="routines-launcher-list">
        {routines.map(routine => (
          <button 
            key={routine.id} 
            className="routine-launcher-item" 
            onClick={() => handleLaunch(routine.id)}
            title={routine.description || `Launch ${routine.name}`}
          >
            <div className="routine-launcher-icon" aria-hidden="true">
              {routine.name.toLowerCase().includes('morning') ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>
                  <circle cx="12" cy="12" r="4"/>
                </svg>
              ) : routine.name.toLowerCase().includes('night') || routine.name.toLowerCase().includes('sleep') ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>
                </svg>
              ) : routine.name.toLowerCase().includes('journal') ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1-2.5-2.5Z"/>
                  <path d="M6 6h10M6 10h10"/>
                </svg>
              ) : (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
                  <path d="M12 2L2 7l10 5 10-5-10-5Z"/>
                  <path d="M2 17l10 5 10-5M2 12l10 5 10-5"/>
                </svg>
              )}
            </div>
            <div className="routine-launcher-name">
              <span>{routine.name}</span>
              {routine.trigger_type === 'schedule' && (
                <span className="routine-launcher-time">{formatClock12(routine.schedule_time)}</span>
              )}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
};
