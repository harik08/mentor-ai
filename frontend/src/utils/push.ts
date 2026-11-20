import { privateFetch } from './apiClient';
import { API_BASE } from '../config';

function urlB64ToUint8Array(base64String: string) {
    const padding = '='.repeat((4 - base64String.length % 4) % 4);
    const base64 = (base64String + padding)
        .replace(/-/g, '+')
        .replace(/_/g, '/');

    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);

    for (let i = 0; i < rawData.length; ++i) {
        outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
}

export type PushStatusResult = {
    success: boolean;
    permission: NotificationPermission | 'unsupported';
    message: string;
};

export function getNotificationPermissionStatus(): NotificationPermission | 'unsupported' {
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
        return 'unsupported';
    }
    return Notification.permission;
}

export async function subscribeUserToPush(userId: number | string = 12345): Promise<PushStatusResult> {
    try {
        if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
            return {
                success: false,
                permission: 'unsupported',
                message: 'Push notifications are not supported by this browser.'
            };
        }

        let permission = Notification.permission;
        if (permission === 'default') {
            permission = await Notification.requestPermission();
        }

        if (permission !== 'granted') {
            return {
                success: false,
                permission,
                message: permission === 'denied'
                    ? 'Notifications are blocked in your browser settings. Please allow notifications for this site.'
                    : 'Notification permission was not granted.'
            };
        }

        const registration = await navigator.serviceWorker.ready;

        // Fetch VAPID public key from backend
        const response = await privateFetch(`${API_BASE}/api/tasks/vapid-public-key`);
        if (!response.ok) {
            throw new Error('Failed to fetch VAPID public key from server');
        }

        const data = await response.json();
        if (!data.public_key) {
            throw new Error('VAPID public key missing from server response');
        }

        const applicationServerKey = urlB64ToUint8Array(data.public_key);

        let subscription = await registration.pushManager.getSubscription();
        if (!subscription) {
            subscription = await registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: applicationServerKey
            });
        }

        // Send subscription to backend with actual userId
        const subResponse = await privateFetch(`${API_BASE}/api/tasks/push-subscription`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                user_id: userId,
                subscription: subscription.toJSON()
            })
        });

        if (!subResponse.ok) {
            throw new Error('Failed to save push subscription on server');
        }

        return {
            success: true,
            permission: 'granted',
            message: 'Push notifications successfully enabled!'
        };
    } catch (err) {
        console.error('Failed to subscribe user to push notifications:', err);
        return {
            success: false,
            permission: Notification.permission || 'unsupported',
            message: err instanceof Error ? err.message : 'An error occurred while enabling notifications.'
        };
    }
}
