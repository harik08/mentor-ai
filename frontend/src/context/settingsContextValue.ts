import { createContext } from 'react';

export type ThemeMode = 'dark' | 'light' | 'system';
export type AccentColor = 'purple' | 'blue' | 'emerald' | 'amber' | 'rose';
export type DensityMode = 'comfortable' | 'compact';

export interface SettingsState {
  theme: ThemeMode;
  accent: AccentColor;
  density: DensityMode;
  sendOnEnter: boolean;
  showThoughtsByDefault: boolean;
  autoSpeak: boolean;
  selectedVoice: string;
  autoSpeakProactiveOnly: boolean;
  speechEngine: 'device' | 'server';
  deviceVoiceURI: string;
  speechRate: number;
  speechPitch: number;
  sidebarCollapsed: boolean;
  passcodeEnabled: boolean;
  passcode: string;
  setTheme: (theme: ThemeMode) => void;
  setAccent: (accent: AccentColor) => void;
  setDensity: (density: DensityMode) => void;
  setSendOnEnter: (val: boolean) => void;
  setShowThoughtsByDefault: (val: boolean) => void;
  setAutoSpeak: (val: boolean) => void;
  setSelectedVoice: (voice: string) => void;
  setAutoSpeakProactiveOnly: (val: boolean) => void;
  setSpeechEngine: (val: 'device' | 'server') => void;
  setDeviceVoiceURI: (val: string) => void;
  setSpeechRate: (val: number) => void;
  setSpeechPitch: (val: number) => void;
  setSidebarCollapsed: (val: boolean) => void;
  setPasscodeEnabled: (val: boolean) => void;
  setPasscode: (passcode: string) => void;
}

export const SettingsContext = createContext<SettingsState | null>(null);
