/* eslint-disable react-refresh/only-export-components */
import React, { createContext, useContext, useEffect, useState, useMemo, useCallback } from 'react';

export type ThemePreference = 'system' | 'light' | 'dark';
export type ResolvedTheme = 'light' | 'dark';
export type AccentColor = 'green' | 'blue' | 'purple' | 'amber' | 'rose' | 'slate';

export interface ThemeContextValue {
  theme: ThemePreference;
  resolvedTheme: ResolvedTheme;
  accent: AccentColor;
  setTheme: (theme: ThemePreference) => void;
  setAccent: (accent: AccentColor) => void;
}

const THEME_STORAGE_KEY = 'mentor_theme';
const ACCENT_STORAGE_KEY = 'mentor_accent';

export const ThemeContext = createContext<ThemeContextValue | null>(null);

function getSystemTheme(): ResolvedTheme {
  if (typeof window === 'undefined' || !window.matchMedia) {
    return 'dark';
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function getStoredThemePreference(): ThemePreference {
  if (typeof window === 'undefined') return 'system';
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    if (stored === 'light' || stored === 'dark' || stored === 'system') {
      return stored;
    }
  } catch {
    // localStorage might be unavailable or restricted
  }
  return 'system';
}

function getStoredAccentPreference(): AccentColor {
  if (typeof window === 'undefined') return 'green';
  try {
    const stored = localStorage.getItem(ACCENT_STORAGE_KEY);
    if (stored && ['green', 'blue', 'purple', 'amber', 'rose', 'slate'].includes(stored)) {
      return stored as AccentColor;
    }
  } catch {
    // fallback to green
  }
  return 'green';
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [theme, setThemeState] = useState<ThemePreference>(getStoredThemePreference);
  const [systemTheme, setSystemTheme] = useState<ResolvedTheme>(getSystemTheme);
  const [accent, setAccentState] = useState<AccentColor>(getStoredAccentPreference);

  const resolvedTheme: ResolvedTheme = theme === 'system' ? systemTheme : theme;

  // Sync resolved theme with DOM
  useEffect(() => {
    document.documentElement.dataset.theme = resolvedTheme;
  }, [resolvedTheme]);

  // Sync accent with DOM
  useEffect(() => {
    document.documentElement.dataset.accent = accent;
  }, [accent]);

  // System color scheme change listener
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return;
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');

    const handler = (e: MediaQueryListEvent) => {
      setSystemTheme(e.matches ? 'dark' : 'light');
    };

    if (mediaQuery.addEventListener) {
      mediaQuery.addEventListener('change', handler);
      return () => mediaQuery.removeEventListener('change', handler);
    } else if (mediaQuery.addListener) {
      // Fallback for older browsers
      mediaQuery.addListener(handler);
      return () => mediaQuery.removeListener(handler);
    }
  }, []);

  const setTheme = useCallback((nextTheme: ThemePreference) => {
    setThemeState(nextTheme);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, nextTheme);
    } catch (err) {
      console.error('Failed to save theme preference:', err);
    }
  }, []);

  const setAccent = useCallback((nextAccent: AccentColor) => {
    setAccentState(nextAccent);
    try {
      localStorage.setItem(ACCENT_STORAGE_KEY, nextAccent);
    } catch (err) {
      console.error('Failed to save accent preference:', err);
    }
  }, []);

  const value = useMemo<ThemeContextValue>(() => ({
    theme,
    resolvedTheme,
    accent,
    setTheme,
    setAccent,
  }), [theme, resolvedTheme, accent, setTheme, setAccent]);

  return (
    <ThemeContext.Provider value={value}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = (): ThemeContextValue => {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
};
