self.addEventListener('push', function (event) {
    if (!event.data) return;

    let data;
    try {
        data = event.data.json();
    } catch (e) {
        data = { title: 'Mentor AI', body: event.data.text() };
    }

    const title = data.title || 'Mentor Check-in';
    const tag = data.tag || 'mentor-generic';

    const options = {
        body: data.body,
        icon: '/favicon.svg',
        badge: '/favicon.svg',
        tag: tag,              // collapses duplicates with the same tag
        renotify: false,       // silent replace instead of a second alert
        data: { url: data.url || '/' }
    };

    event.waitUntil(
        self.registration.getNotifications({ tag: tag }).then(function (existing) {
            existing.forEach(function (n) { n.close(); });
            return self.registration.showNotification(title, options);
        })
    );
});

self.addEventListener('notificationclick', function (event) {
    event.notification.close();
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (clientList) {
            if (clientList.length > 0) {
                let client = clientList[0];
                for (let i = 0; i < clientList.length; i++) {
                    if (clientList[i].focused) {
                        client = clientList[i];
                    }
                }
                return client.focus();
            }
            return clients.openWindow(event.notification.data && event.notification.data.url || '/');
        })
    );
});
