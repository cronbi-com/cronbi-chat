// Bildirimi gösteren küçük işçi. Sayfa kapalıyken de çalışır. Hiçbir isteğe karışmaz.
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (olay) => olay.waitUntil(self.clients.claim()));

const pencereler = () => self.clients.matchAll({ type: 'window', includeUncontrolled: true });
const adres = (yol) => {
  const url = new URL(yol || '/raven', self.location.origin);
  // Bildirim yalnız sohbeti açar.
  return url.origin === self.location.origin && /^\/raven(\/|$)/.test(url.pathname) ? url.href : `${self.location.origin}/raven`;
};

// Tarayıcı adresteki @ işaretini bazen %40 diye yazar.
const yolu = (url) => { const yol = new URL(url).pathname; try { return decodeURIComponent(yol); } catch { return yol; } };

self.addEventListener('push', (olay) => {
  let veri = {};
  try { veri = olay.data.json(); } catch { /* Boş gelen bildirim genel yazıyla görünür. */ }
  const { title = 'Cronbi', body = '', tag, url } = veri;
  olay.waitUntil((async () => {
    // Kişi o sohbete bakıyorsa Chrome bildirimi atlamaya izin verir. Safari izin vermez, orada hep görünür.
    const hedef = adres(url);
    const bakiyor = (await pencereler()).some((p) => p.focused && yolu(p.url) === yolu(hedef));
    if (bakiyor && /Chrome\//.test(self.navigator.userAgent)) return;
    await self.registration.showNotification(title, {
      body, tag, renotify: Boolean(tag), data: { url: hedef },
      icon: '/assets/raven/icons/icon-192x192.png', badge: '/assets/raven/icons/icon-96x96.png',
    });
  })());
});

self.addEventListener('notificationclick', (olay) => {
  olay.notification.close();
  const hedef = adres(olay.notification.data?.url);
  olay.waitUntil((async () => {
    const acik = (await pencereler()).find((p) => new URL(p.url).pathname.startsWith('/raven'));
    if (!acik) return self.clients.openWindow(hedef);
    acik.postMessage({ cronbiBildirim: hedef });
    return acik.focus();
  })());
});
