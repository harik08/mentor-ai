import React, { useState, useEffect, useCallback } from 'react';
import {
  SettingsContext,
  type ThemeMode,
  type AccentColor,
  type DensityMode,
} from './settingsContextValue';

export {
  type ThemeMode,
  type AccentColor,
  type DensityMode,
  type SettingsState,
} from './settingsContextValue';

export const SettingsProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<ThemeMode>(() => {
    return (localStorage.getItem('mentor_theme') as ThemeMode) || 'dark';
  });

  const [accent, setAccentState] = useState<AccentColor>(() => {
    return (localStorage.getItem('mentor_accent') as AccentColor) || 'purple';
  });

  const [density, setDensityState] = useState<DensityMode>(() => {
    return (localStorage.getItem('mentor_density') as DensityMode) || 'comfortable';
  });

  const [sendOnEnter, setSendOnEnterState] = useState<boolean>(() => {
    return localStorage.getItem('mentor_send_on_enter') !== 'false';
  });

  const [showThoughtsByDefault, setShowThoughtsByDefaultState] = useState<boolean>(() => {
    return localStorage.getItem('mentor_show_thoughts') === 'true';
  });

  const [autoSpeak, setAutoSpeakState] = useState<boolean>(() => {
    return localStorage.getItem('mentor_auto_speak') === 'true';
  });

  const [selectedVoice, setSelectedVoiceState] = useState<string>(() => {
    return localStorage.getItem('mentor_selected_voice') || 'en-US-AvaMultilingualNeural';
  });

  const [autoSpeakProactiveOnly, setAutoSpeakProactiveOnlyState] = useState<boolean>(() => {
    return localStorage.getItem('mentor_auto_speak_proactive') === 'true';
  });

  const [speechEngine, setSpeechEngineState] = useState<'device' | 'server'>(() => {
    const stored = localStorage.getItem('mentor_speech_engine');
    return stored === 'server' ? 'server' : 'device';
  });

  const [deviceVoiceURI, setDeviceVoiceURIState] = useState<string>(() => {
    return localStorage.getItem('mentor_device_voice') || '';
  });

  const [speechRate, setSpeechRateState] = useState<number>(() => {
    const stored = Number(localStorage.getItem('mentor_speech_rate'));
    return Number.isFinite(stored) && stored >= 0.5 && stored <= 2 ? stored : 1;
  });

  const [speechPitch, setSpeechPitchState] = useState<number>(() => {
    const stored = Number(localStorage.getItem('mentor_speech_pitch'));
    return Number.isFinite(stored) && stored >= 0.5 && stored <= 1.5 ? stored : 1;
  });

  const [sidebarCollapsed, setSidebarCollapsedState] = useState<boolean>(() => {
    return localStorage.getItem('mentor_sidebar_collapsed') === 'true';
  });

  const [passcodeEnabled, setPasscodeEnabledState] = useState<boolean>(() => {
    return localStorage.getItem('mentor_passcode_enabled') === 'true';
  });

  const [passcode, setPasscodeState] = useState<string>(() => {
    return localStorage.getItem('mentor_passcode') || '';
  });

  const setTheme = useCallback((val: ThemeMode) => {
    setThemeState(val);
    localStorage.setItem('mentor_theme', val);
    if (val === 'system') {
      const isDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
      document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    } else {
      document.documentElement.setAttribute('data-theme', val);
    }
  }, []);

  const setAccent = useCallback((val: AccentColor) => {
    setAccentState(val);
    localStorage.setItem('mentor_accent', val);
    document.documentElement.setAttribute('data-accent', val);
  }, []);

  const setDensity = useCallback((val: DensityMode) => {
    setDensityState(val);
    localStorage.setItem('mentor_density', val);
    document.documentElement.setAttribute('data-density', val);
  }, []);

  const setSendOnEnter = useCallback((val: boolean) => {
    setSendOnEnterState(val);
    localStorage.setItem('mentor_send_on_enter', String(val));
  }, []);

  const setShowThoughtsByDefault = useCallback((val: boolean) => {
    setShowThoughtsByDefaultState(val);
    localStorage.setItem('mentor_show_thoughts', String(val));
  }, []);

  const setAutoSpeak = useCallback((val: boolean) => {
    setAutoSpeakState(val);
    localStorage.setItem('mentor_auto_speak', String(val));
  }, []);

  const setSelectedVoice = useCallback((val: string) => {
    setSelectedVoiceState(val);
    localStorage.setItem('mentor_selected_voice', val);
  }, []);

  const setAutoSpeakProactiveOnly = useCallback((val: boolean) => {
    setAutoSpeakProactiveOnlyState(val);
    localStorage.setItem('mentor_auto_speak_proactive', String(val));
  }, []);

  const setSpeechEngine = useCallback((val: 'device' | 'server') => {
    setSpeechEngineState(val);
    localStorage.setItem('mentor_speech_engine', val);
  }, []);

  const setDeviceVoiceURI = useCallback((val: string) => {
    setDeviceVoiceURIState(val);
    localStorage.setItem('mentor_device_voice', val);
  }, []);

  const setSpeechRate = useCallback((val: number) => {
    setSpeechRateState(val);
    localStorage.setItem('mentor_speech_rate', String(val));
  }, []);

  const setSpeechPitch = useCallback((val: number) => {
    setSpeechPitchState(val);
    localStorage.setItem('mentor_speech_pitch', String(val));
  }, []);

  const setSidebarCollapsed = useCallback((val: boolean) => {
    setSidebarCollapsedState(val);
    localStorage.setItem('mentor_sidebar_collapsed', String(val));
  }, []);

  const setPasscodeEnabled = useCallback((val: boolean) => {
    setPasscodeEnabledState(val);
    localStorage.setItem('mentor_passcode_enabled', String(val));
  }, []);

  const setPasscode = useCallback((val: string) => {
    setPasscodeState(val);
    localStorage.setItem('mentor_passcode', val);
  }, []);

  useEffect(() => {
    const legacy = localStorage.getItem('mentor_selected_voice');
    if (legacy && legacy.includes('-Standard-')) {
      localStorage.setItem('mentor_selected_voice', 'en-US-AvaMultilingualNeural');
      setSelectedVoiceState('en-US-AvaMultilingualNeural');
    }
  }, []);

  useEffect(() => {
    if (theme === 'system') {
      const isDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
      document.documentElement.setAttribute('data-theme', isDark ? 'dark' : 'light');
    } else {
      document.documentElement.setAttribute('data-theme', theme);
    }
    document.documentElement.setAttribute('data-accent', accent);
    document.documentElement.setAttribute('data-density', density);
  }, [theme, accent, density]);

  return (
    <SettingsContext.Provider
      value={{
        theme,
        accent,
        density,
        sendOnEnter,
        showThoughtsByDefault,
        autoSpeak,
        selectedVoice,
        autoSpeakProactiveOnly,
        speechEngine,
        deviceVoiceURI,
        speechRate,
        speechPitch,
        sidebarCollapsed,
        passcodeEnabled,
        passcode,
        setTheme,
        setAccent,
        setDensity,
        setSendOnEnter,
        setShowThoughtsByDefault,
        setAutoSpeak,
        setSelectedVoice,
        setAutoSpeakProactiveOnly,
        setSpeechEngine,
        setDeviceVoiceURI,
        setSpeechRate,
        setSpeechPitch,
        setSidebarCollapsed,
        setPasscodeEnabled,
        setPasscode,
      }}
    >
      {children}
    </SettingsContext.Provider>
  );
};
