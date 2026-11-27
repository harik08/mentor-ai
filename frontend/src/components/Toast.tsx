import { useEffect, useRef, useState } from 'react';
import type { JSX } from 'react';

export type ToastKind = 'error' | 'success' | 'info';

export interface ToastMessage {
    id: number;
    text: string;
    kind: ToastKind;
}

interface ToastProps {
    items: ToastMessage[];
    onDismiss: (id: number) => void;
}

/** How long a removed toast stays mounted so its exit animation can play. */
const EXIT_MS = 180;

function ToastIcon({ kind }: { kind: ToastKind }): JSX.Element {
    const common = {
        width: 18,
        height: 18,
        viewBox: '0 0 24 24',
        fill: 'none',
        stroke: 'currentColor',
        strokeWidth: 2,
        strokeLinecap: 'round' as const,
        strokeLinejoin: 'round' as const,
        'aria-hidden': true,
        className: 'toast-icon',
    };
    if (kind === 'success') {
        return (
            <svg {...common}>
                <circle cx="12" cy="12" r="10" />
                <path d="m8.5 12.5 2.5 2.5 4.5-5" />
            </svg>
        );
    }
    if (kind === 'error') {
        return (
            <svg {...common}>
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12.5" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
        );
    }
    return (
        <svg {...common}>
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="11" x2="12" y2="16" />
            <line x1="12" y1="8" x2="12.01" y2="8" />
        </svg>
    );
}

export function ToastStack({ items, onDismiss }: ToastProps): JSX.Element {
    // Toasts that were just removed by the parent, kept briefly to animate out.
    const [leaving, setLeaving] = useState<ToastMessage[]>([]);
    const previous = useRef<ToastMessage[]>(items);
    const timers = useRef<number[]>([]);

    useEffect(() => {
        const liveIds = new Set(items.map((item) => item.id));
        const gone = previous.current.filter((item) => !liveIds.has(item.id));
        previous.current = items;
        if (gone.length === 0) return;
        const goneIds = new Set(gone.map((item) => item.id));
        // Keep removed toasts mounted briefly so their exit animation can play.
        setLeaving((current) => [...current, ...gone.filter((g) => !current.some((c) => c.id === g.id))]);
        const timer = window.setTimeout(() => {
            setLeaving((current) => current.filter((item) => !goneIds.has(item.id)));
        }, EXIT_MS);
        timers.current.push(timer);
    }, [items]);

    useEffect(() => {
        const pending = timers.current;
        return () => {
            pending.forEach((id) => window.clearTimeout(id));
        };
    }, []);

    const liveIds = new Set(items.map((item) => item.id));
    const rendered = [...items, ...leaving.filter((item) => !liveIds.has(item.id))].sort((a, b) => a.id - b.id);

    return (
        <div className="toast-stack" aria-live="polite" aria-atomic="false">
            {rendered.map((item) => {
                const isLeaving = !liveIds.has(item.id);
                return (
                    <div
                        key={item.id}
                        className={`toast-item toast-${item.kind}${isLeaving ? ' is-leaving' : ''}`}
                        role="status"
                    >
                        <ToastIcon kind={item.kind} />
                        <span className="toast-text">{item.text}</span>
                        <button
                            type="button"
                            className="toast-close-btn"
                            aria-label="Dismiss notification"
                            onClick={() => onDismiss(item.id)}
                            disabled={isLeaving}
                        >
                            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" aria-hidden="true">
                                <line x1="18" y1="6" x2="6" y2="18" />
                                <line x1="6" y1="6" x2="18" y2="18" />
                            </svg>
                        </button>
                    </div>
                );
            })}
        </div>
    );
}
