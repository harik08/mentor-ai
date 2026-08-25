import { describe, it, expect, vi } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useAutoScroll } from '../hooks/useAutoScroll';

describe('Phase F10 — Scroll Anchoring & Auto-Scroll (useAutoScroll)', () => {
  it('test_stays_pinned_when_at_bottom: remains pinned when distance to bottom is within threshold', () => {
    const container = document.createElement('div');
    Object.defineProperty(container, 'scrollHeight', { value: 1000, configurable: true });
    Object.defineProperty(container, 'clientHeight', { value: 500, configurable: true });
    Object.defineProperty(container, 'scrollTop', { value: 480, configurable: true, writable: true }); // distance = 40 <= 64

    const containerRef = { current: container };
    const { result } = renderHook(() => useAutoScroll(containerRef, []));

    expect(result.current.isPinned).toBe(true);
    expect(result.current.showScrollButton).toBe(false);
  });

  it('test_unpins_on_user_scroll_up: unpins and shows jump button when user scrolls up', () => {
    const container = document.createElement('div');
    Object.defineProperty(container, 'scrollHeight', { value: 1000, configurable: true });
    Object.defineProperty(container, 'clientHeight', { value: 500, configurable: true });
    Object.defineProperty(container, 'scrollTop', { value: 480, configurable: true, writable: true });

    const containerRef = { current: container };
    const { result } = renderHook(() => useAutoScroll(containerRef, []));

    // Simulate user scrolling up (scrollTop = 100, distance = 400 > 64)
    act(() => {
      Object.defineProperty(container, 'scrollTop', { value: 100, configurable: true, writable: true });
      container.dispatchEvent(new Event('scroll'));
    });

    expect(result.current.isPinned).toBe(false);
    expect(result.current.showScrollButton).toBe(true);
  });

  it('test_jump_button_visibility: scrollToBottom resets pinned state to true', () => {
    const container = document.createElement('div');
    Object.defineProperty(container, 'scrollHeight', { value: 1000, configurable: true });
    Object.defineProperty(container, 'clientHeight', { value: 500, configurable: true });
    Object.defineProperty(container, 'scrollTop', { value: 480, configurable: true, writable: true });
    container.scrollTo = vi.fn();

    const containerRef = { current: container };
    const { result } = renderHook(() => useAutoScroll(containerRef, []));

    // Scroll up
    act(() => {
      Object.defineProperty(container, 'scrollTop', { value: 100, configurable: true, writable: true });
      container.dispatchEvent(new Event('scroll'));
    });

    expect(result.current.showScrollButton).toBe(true);

    // Call scrollToBottom
    act(() => {
      result.current.scrollToBottom(false);
    });

    expect(result.current.isPinned).toBe(true);
    expect(result.current.showScrollButton).toBe(false);
  });
});
