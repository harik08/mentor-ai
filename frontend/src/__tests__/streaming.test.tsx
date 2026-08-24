import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import { StreamProvider, useStream, type StreamApi } from '../context/StreamContext';
import { useStreamSubscription } from '../hooks/useStreamSubscription';
import StreamingMessage from '../components/chat/StreamingMessage';
import type { Message } from '../types';

describe('Phase F4 — Streaming Performance & Typewriter', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('test_only_streaming_node_rerenders: non-subscribing tree does not re-render on stream updates', () => {
    let parentRenderCount = 0;
    let subscriberRenderCount = 0;

    function NonSubscribingParent() {
      parentRenderCount++;
      const streamApi = useStream();

      return (
        <div>
          <button
            onClick={() => {
              for (let i = 0; i < 50; i++) {
                streamApi.set('test-session', {
                  phase: 'streaming',
                  thought: '',
                  rawContent: `Chunk ${i}`,
                  displayedContent: '',
                  charIndex: 0,
                });
              }
            }}
          >
            Stream Updates
          </button>
          <SubscribingChild hash="test-session" />
        </div>
      );
    }

    function SubscribingChild({ hash }: { hash: string }) {
      const stream = useStreamSubscription(hash);
      subscriberRenderCount++;
      return <div data-testid="stream-child">{stream?.rawContent || 'empty'}</div>;
    }

    render(
      <StreamProvider>
        <NonSubscribingParent />
      </StreamProvider>
    );

    expect(parentRenderCount).toBe(1);
    expect(subscriberRenderCount).toBe(1);

    const btn = screen.getByText('Stream Updates');
    act(() => {
      btn.click();
    });

    // Parent must NOT re-render (stays 1)
    expect(parentRenderCount).toBe(1);
    // Subscribing child DOES receive updates
    expect(subscriberRenderCount).toBeGreaterThan(1);
    expect(screen.getByTestId('stream-child')).toHaveTextContent('Chunk 49');
  });

  it('test_typewriter_reveals_all_text: typewriter animates and completes with full content', async () => {
    const resultBox: { current: Message | null } = { current: null };
    const apiBox: { current: StreamApi | null } = { current: null };

    function TestHost() {
      const streamApi = useStream();
      apiBox.current = streamApi;
      return (
        <StreamingMessage
          sessionHash="session-123"
          onStreamComplete={(msg) => {
            resultBox.current = msg;
          }}
        />
      );
    }

    render(
      <StreamProvider>
        <TestHost />
      </StreamProvider>
    );

    act(() => {
      apiBox.current?.set('session-123', {
        phase: 'streaming',
        thought: '',
        rawContent: 'Hello world from streaming mentor AI!',
        displayedContent: '',
        charIndex: 0,
        isNetworkDone: true,
      });
    });

    // Advance time for rAF loops
    await act(async () => {
      vi.advanceTimersByTime(1000);
    });

    expect(resultBox.current).not.toBeNull();
    expect(resultBox.current?.content).toBe('Hello world from streaming mentor AI!');
  });

  it('test_raf_cancelled_on_unmount: cancelAnimationFrame is called on component unmount', () => {
    const cancelSpy = vi.spyOn(window, 'cancelAnimationFrame');
    const apiBox: { current: StreamApi | null } = { current: null };

    function TestHost() {
      const streamApi = useStream();
      apiBox.current = streamApi;
      return (
        <StreamingMessage
          sessionHash="session-456"
          onStreamComplete={() => {}}
        />
      );
    }

    const { unmount } = render(
      <StreamProvider>
        <TestHost />
      </StreamProvider>
    );

    act(() => {
      apiBox.current?.set('session-456', {
        phase: 'streaming',
        thought: '',
        rawContent: 'Unmounting mid-stream test',
        displayedContent: '',
        charIndex: 0,
        isNetworkDone: false,
      });
    });

    unmount();

    expect(cancelSpy).toHaveBeenCalled();
  });

  it('test_background_session_stream_survives_switch: background stream state is preserved and retrievable', () => {
    const apiBox: { current: StreamApi | null } = { current: null };

    function TestManager() {
      const streamApi = useStream();
      apiBox.current = streamApi;
      return null;
    }

    render(
      <StreamProvider>
        <TestManager />
      </StreamProvider>
    );

    act(() => {
      apiBox.current?.set('session-a', {
        phase: 'streaming',
        thought: 'Thought for session A',
        rawContent: 'Message for session A',
        displayedContent: '',
        charIndex: 5,
        isNetworkDone: false,
      });
      apiBox.current?.set('session-b', {
        phase: 'streaming',
        thought: 'Thought for session B',
        rawContent: 'Message for session B',
        displayedContent: '',
        charIndex: 10,
        isNetworkDone: true,
      });
    });

    expect(apiBox.current?.isStreaming('session-a')).toBe(true);
    expect(apiBox.current?.isStreaming('session-b')).toBe(true);
    expect(apiBox.current?.get('session-a')?.rawContent).toBe('Message for session A');
    expect(apiBox.current?.get('session-b')?.rawContent).toBe('Message for session B');
  });

  it('test_subscribe_only_notifies_matching_hash: listeners for session A are not triggered by session B', () => {
    let aNotifiedCount = 0;
    let bNotifiedCount = 0;
    const apiBox: { current: StreamApi | null } = { current: null };

    function SubscriberComponent() {
      const streamApi = useStream();
      apiBox.current = streamApi;

      useStreamSubscription('session-A');
      aNotifiedCount++;

      return null;
    }

    function AnotherSubscriberComponent() {
      useStreamSubscription('session-B');
      bNotifiedCount++;

      return null;
    }

    render(
      <StreamProvider>
        <SubscriberComponent />
        <AnotherSubscriberComponent />
      </StreamProvider>
    );

    const initialA = aNotifiedCount;
    const initialB = bNotifiedCount;

    act(() => {
      apiBox.current?.set('session-A', {
        phase: 'streaming',
        thought: '',
        rawContent: 'Update for A',
        displayedContent: '',
        charIndex: 0,
      });
    });

    expect(aNotifiedCount).toBeGreaterThan(initialA);
    expect(bNotifiedCount).toBe(initialB); // B was NOT notified
  });
});
