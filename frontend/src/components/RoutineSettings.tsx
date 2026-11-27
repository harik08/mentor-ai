import { privateFetch } from '../utils/apiClient';
import React, { useEffect, useState, useCallback } from 'react';
import { API_BASE } from '../config';
import { Sparkles } from './AreaIcons';
import type { ChatSession } from '../types';
import { formatClock12 } from '../utils/istDate';

interface Routine {
  id: number;
  name: string;
  description: string;
  system_instruction: string;
  trigger_type: string;
  schedule_time: string | null;
  session_behavior: string;
  is_enabled: number;
}

interface RoutineSettingsProps {
  userId: number;
  onTriggerRoutine: (sessionHash: string, session: ChatSession) => void;
  onClose: () => void;
}

export const RoutineSettings: React.FC<RoutineSettingsProps> = ({ userId, onTriggerRoutine, onClose }) => {
  const [routines, setRoutines] = useState<Routine[]>([]);
  const [loading, setLoading] = useState(true);
  
  // Form State
  const [isEditing, setIsEditing] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [instruction, setInstruction] = useState('');
  const [triggerType, setTriggerType] = useState('manual');
  const [scheduleTime, setScheduleTime] = useState('08:00');
  const [sessionBehavior, setSessionBehavior] = useState('new_session');

  const fetchRoutines = useCallback(async () => {
    try {
      setLoading(true);
      const res = await privateFetch(`${API_BASE}/api/routines/?user_id=${userId}`);
      if (res.ok) {
        const data = await res.json();
        setRoutines(data.routines || []);
      }
    } catch (err) {
      console.error("Error fetching routines:", err);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    fetchRoutines();
  }, [fetchRoutines]);

  const handleEdit = (routine: Routine) => {
    setEditingId(routine.id);
    setName(routine.name);
    setDescription(routine.description || '');
    setInstruction(routine.system_instruction);
    setTriggerType(routine.trigger_type);
    setScheduleTime(routine.schedule_time || '08:00');
    setSessionBehavior(routine.session_behavior);
    setIsEditing(true);
  };

  const handleCreateNew = () => {
    setEditingId(null);
    setName('');
    setDescription('');
    setInstruction('');
    setTriggerType('manual');
    setScheduleTime('08:00');
    setSessionBehavior('new_session');
    setIsEditing(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !instruction.trim()) {
      alert("Name and AI Instructions are required.");
      return;
    }

    const payload = {
      user_id: userId,
      name,
      description,
      system_instruction: instruction,
      trigger_type: triggerType,
      schedule_time: triggerType === 'schedule' ? scheduleTime : null,
      session_behavior: sessionBehavior
    };

    try {
      let res;
      if (editingId) {
        res = await privateFetch(`${API_BASE}/api/routines/${editingId}`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
      } else {
        res = await privateFetch(`${API_BASE}/api/routines/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload)
        });
      }

      if (res.ok) {
        setIsEditing(false);
        fetchRoutines();
      } else {
        console.error("Error saving routine");
      }
    } catch (err) {
      console.error("Error saving routine:", err);
    }
  };

  const handleDelete = async (id: number) => {
    if (!confirm("Are you sure you want to delete this routine?")) return;
    try {
      const res = await privateFetch(`${API_BASE}/api/routines/${id}`, {
        method: 'DELETE'
      });
      if (res.ok) {
        fetchRoutines();
      }
    } catch (err) {
      console.error("Error deleting routine:", err);
    }
  };

  const handleToggle = async (routine: Routine) => {
    const nextVal = routine.is_enabled === 1 ? 0 : 1;
    try {
      const res = await privateFetch(`${API_BASE}/api/routines/${routine.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ is_enabled: nextVal })
      });
      if (res.ok) {
        setRoutines(prev => prev.map(r => r.id === routine.id ? { ...r, is_enabled: nextVal } : r));
      }
    } catch (err) {
      console.error("Error toggling routine:", err);
    }
  };

  const handleRun = async (id: number) => {
    try {
      const res = await privateFetch(`${API_BASE}/api/routines/${id}/trigger?user_id=${userId}`, {
        method: 'POST'
      });
      if (res.ok) {
        const data = await res.json();
        if (data.session_hash) {
          onTriggerRoutine(data.session_hash, data.session);
          onClose(); // Close the settings modal
        }
      }
    } catch (err) {
      console.error("Error running routine:", err);
    }
  };

  if (loading) return <div className="routine-loading" role="status" aria-label="Loading custom features"><span /><span /></div>;

  return (
    <div className="routines-settings-wrapper">
      {!isEditing ? (
        <div className="routines-list-container">
          <div className="routines-header">
            <h3>Manage Custom Features & Routines</h3>
            <button className="btn-add-routine" onClick={handleCreateNew}>
              + Add Custom Feature
            </button>
          </div>
          
          <p className="routines-intro-text">
            Build your own journal modules, reflection sessions or workout prompts. 
            The system prompt adapts automatically whenever these routines are running.
          </p>

          <div className="routines-grid">
            {routines.length === 0 ? (
              <div className="no-routines">
                <Sparkles size={22} aria-hidden="true" />
                <p>No custom features created yet. Add one to customize your mentor's routines!</p>
              </div>
            ) : (
              routines.map(routine => (
                <div key={routine.id} className={`routine-config-card ${routine.is_enabled === 0 ? 'disabled' : ''}`}>
                  <div className="routine-card-meta">
                    <div className="routine-card-title-row">
                      <h4>{routine.name}</h4>
                      <span className={`trigger-badge ${routine.trigger_type}`}>
                        {routine.trigger_type === 'schedule' ? `Daily at ${formatClock12(routine.schedule_time)}` : 'Manual'}
                      </span>
                    </div>
                    {routine.description && <p className="routine-card-desc">{routine.description}</p>}
                    <div className="routine-card-prompt-preview">
                      <strong>AI System Instructions:</strong>
                      <p>{routine.system_instruction.substring(0, 110)}{routine.system_instruction.length > 110 ? '...' : ''}</p>
                    </div>
                  </div>
                  
                  <div className="routine-card-actions">
                    <div className="toggle-wrapper">
                      <label className="switch">
                        <input
                          type="checkbox"
                          aria-label={`${routine.name} enabled`}
                          checked={routine.is_enabled === 1} 
                          onChange={() => handleToggle(routine)}
                        />
                        <span className="slider round"></span>
                      </label>
                      <span className="toggle-label">{routine.is_enabled === 1 ? 'Enabled' : 'Disabled'}</span>
                    </div>
                    
                    <div className="buttons-wrapper">
                      <button className="btn-action run" onClick={() => handleRun(routine.id)} title="Start/Resume routine chat">
                        Launch
                      </button>
                      <button className="btn-action edit" onClick={() => handleEdit(routine)} title="Edit routine instructions">
                        Edit
                      </button>
                      <button className="btn-action delete" onClick={() => handleDelete(routine.id)} title="Delete routine">
                        Delete
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      ) : (
        <form onSubmit={handleSave} className="routine-form">
          <div className="routines-header">
            <h3>{editingId ? "Edit Custom Feature" : "Create Custom Feature"}</h3>
            <button type="button" className="btn-back" onClick={() => setIsEditing(false)}>
              Back to List
            </button>
          </div>

          <div className="form-group">
            <label>Feature Name</label>
            <input 
              type="text" 
              value={name} 
              onChange={(e) => setName(e.target.value)} 
              placeholder="e.g. Morning Focus Check-in, Personal Journaling" 
              required
            />
          </div>

          <div className="form-group">
            <label>Short Description</label>
            <input 
              type="text" 
              value={description} 
              onChange={(e) => setDescription(e.target.value)} 
              placeholder="What does this feature help you do?"
            />
          </div>

          <div className="form-group">
            <label>AI Prompt Instructions (Extremely Important)</label>
            <span className="field-hint">Tell the mentor AI how to act, what questions to ask, and how to guide you when this routine starts.</span>
            <textarea 
              value={instruction} 
              onChange={(e) => setInstruction(e.target.value)} 
              placeholder="e.g. Speak like a soft, reflective Socratic journal guide. Ask me: 'How was your energy today?' and 'What wins can we celebrate?' Review my goals and suggest carries or adjustments for tomorrow."
              rows={6}
              required
            />
          </div>

          <div className="form-row">
            <div className="form-group">
              <label>Trigger Behavior</label>
              <select value={triggerType} onChange={(e) => setTriggerType(e.target.value)}>
                <option value="manual">Manual Trigger Only (Launch from Sidebar)</option>
                <option value="schedule">Scheduled Proactive Ping (Alert me at time)</option>
              </select>
            </div>

            {triggerType === 'schedule' && (
              <div className="form-group">
                <label>Daily Trigger Time</label>
                <input 
                  type="time" 
                  value={scheduleTime} 
                  onChange={(e) => setScheduleTime(e.target.value)} 
                />
              </div>
            )}
          </div>

          <div className="form-actions">
            <button type="submit" className="btn-save-routine">
              {editingId ? "Update Feature" : "Save and Create"}
            </button>
            <button type="button" className="btn-cancel-routine" onClick={() => setIsEditing(false)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
};
