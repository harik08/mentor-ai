import { privateFetch } from '../../../utils/apiClient';
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE } from '../../../config';
import { useSettings } from '../../../hooks/useSettings';
import { Field } from '../../ui/Field';
import { Switch } from '../../ui/Switch';
import {
  DeviceSpeechEngine,
  getDeviceVoices,
  isDeviceSpeechSupported,
  pickDefaultVoice,
  type DeviceVoice,
} from '../../../utils/speech';
import type { VoiceInfo } from '../../../types';

const PREVIEW_TEXT = 'Hello. I am your mentor. Let us get today closed out properly.';

export interface SpeechSectionProps {
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const SpeechSection: React.FC<SpeechSectionProps> = ({ onNotify }) => {
  const {
    autoSpeak,
    autoSpeakProactiveOnly,
    selectedVoice,
    speechEngine,
    deviceVoiceURI,
    speechRate,
    speechPitch,
    setAutoSpeak,
    setAutoSpeakProactiveOnly,
    setSelectedVoice,
    setSpeechEngine,
    setDeviceVoiceURI,
    setSpeechRate,
    setSpeechPitch,
  } = useSettings();

  const [deviceVoices, setDeviceVoices] = useState<DeviceVoice[]>([]);
  const [serverVoices, setServerVoices] = useState<VoiceInfo[]>([]);
  const [loadingVoices, setLoadingVoices] = useState(false);
  const previewRef = useRef<DeviceSpeechEngine | null>(null);

  const deviceSupported = useMemo(() => isDeviceSpeechSupported(), []);
  // Mirrors App.tsx: a 'device' preference falls back to the server engine where speechSynthesis is missing.
  const activeEngine = speechEngine === 'device' && deviceSupported ? 'device' : 'server';

  // Read through a ref so loadDeviceVoices keeps a stable identity and the effect below runs once.
  const deviceVoiceURIRef = useRef(deviceVoiceURI);
  useEffect(() => { deviceVoiceURIRef.current = deviceVoiceURI; }, [deviceVoiceURI]);

  const loadDeviceVoices = useCallback(async () => {
    setLoadingVoices(true);
    const voices = await getDeviceVoices();
    setDeviceVoices(voices);
    setLoadingVoices(false);
    if (!deviceVoiceURIRef.current && voices.length > 0) {
      setDeviceVoiceURI(pickDefaultVoice(voices));
    }
  }, [setDeviceVoiceURI]);

  useEffect(() => {
    if (activeEngine === 'device') {
      void loadDeviceVoices();
      return;
    }
    let cancelled = false;
    setLoadingVoices(true);
    privateFetch(`${API_BASE}/api/audio/voices`)
      .then((res) => (res.ok ? res.json() : { voices: [] }))
      .then((data) => { if (!cancelled) setServerVoices(Array.isArray(data) ? data : data.voices || []); })
      .catch(() => { /* keeps the current selection visible */ })
      .finally(() => { if (!cancelled) setLoadingVoices(false); });
    return () => { cancelled = true; };
  }, [activeEngine, loadDeviceVoices]);

  useEffect(() => () => { previewRef.current?.dispose(); }, []);

  const handlePreview = () => {
    if (activeEngine === 'device') {
      previewRef.current?.dispose();
      const engine = new DeviceSpeechEngine(undefined, (message) =>
        onNotify?.({ title: 'Voice preview', desc: message, type: 'error' }),
      );
      engine.setPrefs({ voiceURI: deviceVoiceURI, rate: speechRate, pitch: speechPitch, volume: 1 });
      engine.primeOnce();
      engine.speak(PREVIEW_TEXT);
      previewRef.current = engine;
      return;
    }
    const url = `${API_BASE}/api/audio/tts?text=${encodeURIComponent(PREVIEW_TEXT)}&voice=${encodeURIComponent(selectedVoice)}`;
    privateFetch(url)
      .then(async (res) => {
        if (!res.ok) throw new Error(String(res.status));
        const audio = new Audio(URL.createObjectURL(await res.blob()));
        await audio.play();
      })
      .catch(() => onNotify?.({ title: 'Voice preview', desc: 'Could not play the server voice.', type: 'error' }));
  };

  const qualityLabel = (v: DeviceVoice) =>
    v.quality === 'standard' ? '' : ` — ${v.quality === 'premium' ? 'Premium' : 'Enhanced'}`;

  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Speech &amp; Voice</h3>
      <p className="settings-section-subtitle">Voice engine, persona, and automatic read-aloud.</p>

      <Field
        label="Speech engine"
        description="Device voice uses your phone's own neural voices — instant, offline, and the best quality available. Server voice is a fallback that streams audio from the backend."
      >
        <select
          className="settings-select"
          value={speechEngine}
          onChange={(e) => setSpeechEngine(e.target.value as 'device' | 'server')}
        >
          <option value="device" disabled={!deviceSupported}>
            Device voice{deviceSupported ? ' (recommended)' : ' (not supported here)'}
          </option>
          <option value="server">Server voice (fallback)</option>
        </select>
      </Field>

      {activeEngine === 'device' ? (
        <Field
          label="Voice"
          description="On iPhone, download a better voice once: Settings → Accessibility → Spoken Content → Voices → English → pick a Premium or Enhanced voice, then tap Refresh below."
        >
          <div className="voice-select-row">
            <select
              className="settings-select"
              value={deviceVoiceURI}
              onChange={(e) => setDeviceVoiceURI(e.target.value)}
              disabled={loadingVoices || deviceVoices.length === 0}
            >
              {deviceVoices.length === 0 ? (
                <option value="">{loadingVoices ? 'Loading voices…' : 'No device voices found'}</option>
              ) : (
                deviceVoices.map((v) => (
                  <option key={v.voiceURI} value={v.voiceURI}>
                    {v.name} ({v.lang}){qualityLabel(v)}
                  </option>
                ))
              )}
            </select>
            <button type="button" className="btn-secondary btn--sm" onClick={() => void loadDeviceVoices()}>
              Refresh
            </button>
            <button type="button" className="btn-secondary btn--sm" onClick={handlePreview}>
              Preview
            </button>
          </div>
        </Field>
      ) : (
        <Field label="Voice" description="Neural voice used by the backend synthesiser.">
          <div className="voice-select-row">
            <select
              className="settings-select"
              value={selectedVoice}
              onChange={(e) => setSelectedVoice(e.target.value)}
              disabled={loadingVoices}
            >
              {serverVoices.length === 0 ? (
                <option value={selectedVoice}>{selectedVoice}</option>
              ) : (
                serverVoices.map((v) => (
                  <option key={v.ShortName} value={v.ShortName}>
                    {v.FriendlyName} ({v.Locale})
                  </option>
                ))
              )}
            </select>
            <button type="button" className="btn-secondary btn--sm" onClick={handlePreview}>
              Preview
            </button>
          </div>
        </Field>
      )}

      {activeEngine === 'device' && (
        <>
          <Field label="Speaking rate" description="1.0 is normal. Most people prefer 1.05–1.15 for a mentor.">
            <div className="settings-range-row">
              <input
                className="settings-range"
                type="range"
                min="0.7"
                max="1.6"
                step="0.05"
                value={speechRate}
                onChange={(e) => setSpeechRate(Number(e.target.value))}
                aria-label="Speaking rate"
              />
              <span className="settings-range-value">{speechRate.toFixed(2)}x</span>
            </div>
          </Field>

          <Field label="Pitch" description="Leave at 1.0 unless the voice sounds off.">
            <div className="settings-range-row">
              <input
                className="settings-range"
                type="range"
                min="0.8"
                max="1.2"
                step="0.05"
                value={speechPitch}
                onChange={(e) => setSpeechPitch(Number(e.target.value))}
                aria-label="Voice pitch"
              />
              <span className="settings-range-value">{speechPitch.toFixed(2)}</span>
            </div>
          </Field>
        </>
      )}

      <Field
        label="Auto-speak responses"
        description="Reads replies aloud as they stream in. Speech only plays while the app is open — reminders that arrive when it is closed come through as notifications."
      >
        <Switch checked={autoSpeak} onChange={setAutoSpeak} aria-label="Auto-speak responses toggle" />
      </Field>

      <Field
        label="Proactive messages only"
        description="Limit automatic speech to briefings and check-in intercepts, not your normal replies."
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
