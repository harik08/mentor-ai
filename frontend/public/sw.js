self.addEventListener('push', function(event) {
    if (event.data) {
        let data = event.data.json();
        let title = data.title || "Mentor Check-in";
        let options = {
            body: data.body,
            icon: '/favicon.svg',
            badge: '/favicon.svg',
            data: {
                url: '/' // When clicked, open the root path
            }
        };

        event.waitUntil(self.registration.showNotification(title, options));
    }
});

self.addEventListener('notificationclick', function(event) {
    event.notification.close();
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function(clientList) {
            if (clientList.length > 0) {
                let client = clientList[0];
                for (let i = 0; i < clientList.length; i++) {
                    if (clientList[i].focused) {
                        client = clientList[i];
                    }
                }
                return client.focus();
            }
            return clients.openWindow('/');
        })
    );
});
