import React, { useState, useEffect } from 'react';
import { API_BASE } from '../../../config';
import { useSettings } from '../../../hooks/useSettings';
import { Field } from '../../ui/Field';
import { Switch } from '../../ui/Switch';
import type { VoiceInfo } from '../../../types';

export interface SpeechSectionProps {
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const SpeechSection: React.FC<SpeechSectionProps> = ({ onNotify }) => {
  const {
    autoSpeak,
    selectedVoice,
    autoSpeakProactiveOnly,
    setAutoSpeak,
    setSelectedVoice,
    setAutoSpeakProactiveOnly,
  } = useSettings();

  const [voices, setVoices] = useState<VoiceInfo[]>([]);
  const [loadingVoices, setLoadingVoices] = useState(false);
  const [previewing, setPreviewing] = useState(false);

  useEffect(() => {
    const fetchVoices = async () => {
      setLoadingVoices(true);
      try {
        const res = await fetch(`${API_BASE}/api/audio/voices`);
        if (res.ok) {
          const data = await res.json();
          setVoices(Array.isArray(data) ? data : data.voices || []);
        }
      } catch {
        // fallback
      } finally {
        setLoadingVoices(false);
      }
    };
    fetchVoices();
  }, []);

  const handlePreviewVoice = async () => {
    setPreviewing(true);
    try {
      const text = encodeURIComponent('Hello! I am your AI Mentor, ready to guide your day.');
      const voice = encodeURIComponent(selectedVoice);
      const res = await fetch(`${API_BASE}/api/audio/tts?text=${text}&voice=${voice}`);
      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audio.play();
      } else {
        onNotify?.({ title: 'Voice Preview', desc: 'Could not stream preview audio.', type: 'error' });
      }
    } catch {
      onNotify?.({ title: 'Voice Preview', desc: 'Could not stream preview audio.', type: 'error' });
    } finally {
      setPreviewing(false);
    }
  };

  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Speech & Voice</h3>

      {/* Voice Selection */}
      <Field
        label="Voice Persona"
        description="Choose the neural voice model used when reading responses and briefings aloud."
      >
        <div className="voice-select-row">
          <select
            className="settings-select"
            value={selectedVoice}
            onChange={(e) => setSelectedVoice(e.target.value)}
            disabled={loadingVoices}
          >
            {voices.length === 0 ? (
              <option value={selectedVoice}>{selectedVoice}</option>
            ) : (
              voices.map((v) => (
                <option key={v.ShortName} value={v.ShortName}>
                  {v.FriendlyName} ({v.Locale})
                </option>
              ))
            )}
          </select>
          <button
            className="btn-secondary btn--sm"
            onClick={handlePreviewVoice}
            disabled={previewing}
          >
            {previewing ? 'Playing...' : 'Preview'}
          </button>
        </div>
      </Field>

      {/* Auto Speak */}
      <Field
        label="Auto-speak Responses"
        description="Automatically read all incoming assistant messages aloud upon arrival."
      >
        <Switch
          checked={autoSpeak}
          onChange={setAutoSpeak}
          aria-label="Auto-speak responses toggle"
        />
      </Field>

      {/* Proactive Briefings Only */}
      <Field
        label="Proactive Briefings Only"
        description="Limit automatic speech to morning daily briefings and proactive check-in intercepts."
      >
        <Switch
          checked={autoSpeakProactiveOnly}
          onChange={setAutoSpeakProactiveOnly}
          aria-label="Proactive briefings only toggle"
        />
      </Field>
    </div>
  );
};
