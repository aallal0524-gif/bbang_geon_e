/* 빵돌이 서비스 워커 — 기기 알림(Web Push) 수신과 알림 클릭 처리
 * 캐싱은 하지 않고, 푸시 알림만 담당한다.
 */
self.addEventListener('install', (event) => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('push', (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (e) {
    try { payload = { body: event.data ? event.data.text() : '' }; } catch (e2) { payload = {}; }
  }
  const title = payload.title || '📢 빵돌이 공지';
  const options = {
    body: payload.body || '',
    icon: './icon-192.png',
    badge: './icon-192.png',
    tag: payload.tag || 'bbang-notice',
    renotify: true,
    requireInteraction: false,
    data: { url: payload.url || './' }
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  const target = (event.notification.data && event.notification.data.url) || './';
  event.waitUntil((async () => {
    const scope = self.registration.scope;
    let list = [];
    try {
      list = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    } catch (e) {}
    for (const c of list) {
      if (c.url && c.url.indexOf(scope) === 0) {
        try {
          await c.focus();
          return;
        } catch (e) {}
      }
    }
    if (self.clients.openWindow) {
      try { await self.clients.openWindow(target); } catch (e) {}
    }
  })());
});
