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

export function ToastStack({ items, onDismiss }: ToastProps): JSX.Element {
    return (
        <div className="toast-stack" aria-live="polite" aria-atomic="false">
            {items.map((item) => (
                <div key={item.id} className={`toast-item toast-${item.kind}`} role="status">
                    <span>{item.text}</span>
                    <button
                        type="button"
                        className="toast-close-btn"
                        aria-label="Dismiss notification"
                        onClick={() => onDismiss(item.id)}
                    >
                        ×
                    </button>
                </div>
            ))}
        </div>
    );
}
