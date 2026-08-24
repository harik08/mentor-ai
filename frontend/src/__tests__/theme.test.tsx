import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { ThemeProvider, useTheme } from '../context/ThemeContext';

describe('Phase F1 — Theme Token System & ThemeContext', () => {
  beforeEach(() => {
    localStorage.clear();
    delete document.documentElement.dataset.theme;
    delete document.documentElement.dataset.accent;
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  function ThemeConsumer() {
    const { theme, resolvedTheme, accent, setTheme, setAccent } = useTheme();
    return (
      <div>
        <span data-testid="theme-pref">{theme}</span>
        <span data-testid="theme-resolved">{resolvedTheme}</span>
        <span data-testid="accent-pref">{accent}</span>
        <button onClick={() => setTheme('light')}>Set Light</button>
        <button onClick={() => setTheme('dark')}>Set Dark</button>
        <button onClick={() => setTheme('system')}>Set System</button>
        <button onClick={() => setAccent('purple')}>Set Purple</button>
      </div>
    );
  }

  it('test_defaults_to_system: defaults preference to system and resolves to dark or light via matchMedia', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    expect(screen.getByTestId('theme-pref')).toHaveTextContent('system');
    // jsdom setup stubs matchMedia('(prefers-color-scheme: dark)') to true -> resolved 'dark'
    expect(screen.getByTestId('theme-resolved')).toHaveTextContent('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(document.documentElement.dataset.accent).toBe('green');
  });

  it('test_persists_choice_to_localstorage: setting theme writes preference to localStorage', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    const lightBtn = screen.getByText('Set Light');
    act(() => {
      lightBtn.click();
    });

    expect(screen.getByTestId('theme-pref')).toHaveTextContent('light');
    expect(screen.getByTestId('theme-resolved')).toHaveTextContent('light');
    expect(localStorage.getItem('mentor_theme')).toBe('light');
    expect(document.documentElement.dataset.theme).toBe('light');

    const darkBtn = screen.getByText('Set Dark');
    act(() => {
      darkBtn.click();
    });

    expect(screen.getByTestId('theme-pref')).toHaveTextContent('dark');
    expect(screen.getByTestId('theme-resolved')).toHaveTextContent('dark');
    expect(localStorage.getItem('mentor_theme')).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
  });

  it('test_sets_data_theme_attribute: toggling accent sets dataset.accent on html element', () => {
    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    const purpleBtn = screen.getByText('Set Purple');
    act(() => {
      purpleBtn.click();
    });

    expect(screen.getByTestId('accent-pref')).toHaveTextContent('purple');
    expect(localStorage.getItem('mentor_accent')).toBe('purple');
    expect(document.documentElement.dataset.accent).toBe('purple');
  });

  it('test_reacts_to_matchmedia_change: responds dynamically when system theme media query changes', () => {
    let matchMediaListener: ((e: MediaQueryListEvent) => void) | null = null;

    vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => ({
      matches: true,
      media: query,
      onchange: null,
      addListener: vi.fn(),
      removeListener: vi.fn(),
      addEventListener: vi.fn((event: string, listener: EventListenerOrEventListenerObject) => {
        if (event === 'change') {
          matchMediaListener = listener as (e: MediaQueryListEvent) => void;
        }
      }),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }));

    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>
    );

    expect(screen.getByTestId('theme-pref')).toHaveTextContent('system');
    expect(screen.getByTestId('theme-resolved')).toHaveTextContent('dark');

    // Simulate system switching to light mode
    act(() => {
      if (matchMediaListener) {
        matchMediaListener({ matches: false } as MediaQueryListEvent);
      }
    });

    expect(screen.getByTestId('theme-resolved')).toHaveTextContent('light');
    expect(document.documentElement.dataset.theme).toBe('light');
  });
});
