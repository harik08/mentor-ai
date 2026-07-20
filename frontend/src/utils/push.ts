import { API_BASE } from '../config';

function urlB64ToUint8Array(base64String: string) {
    const padding = '='.repeat((4 - base64String.length % 4) % 4);
    const base64 = (base64String + padding)
        .replace(/\-/g, '+')
        .replace(/_/g, '/');

    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);

    for (let i = 0; i < rawData.length; ++i) {
        outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
}

export async function subscribeUserToPush() {
    try {
        if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
            console.warn('Push messaging is not supported');
            return;
        }

        const registration = await navigator.serviceWorker.ready;

        // Get VAPID public key from backend
        const response = await fetch(`${API_BASE}/api/tasks/vapid-public-key`);
        if (!response.ok) {
            throw new Error('Failed to fetch VAPID public key');
        }
        
        const data = await response.json();
        const applicationServerKey = urlB64ToUint8Array(data.public_key);

        const subscription = await registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: applicationServerKey
        });

        // Send subscription to backend
        await fetch(`${API_BASE}/api/tasks/push-subscription`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                user_id: 12345, // default user
                subscription: subscription.toJSON()
            })
        });

        console.log('Push notification subscription successful');
    } catch (err) {
        console.error('Failed to subscribe the user: ', err);
    }
}
