/**
 * Raven sayfasında tarayıcı bildirimlerini açar.
 *
 * Tarayıcı izni yalnız kişi düğmeye basınca ister. İzin verilmişse tarayıcı her girişte
 * yeniden kaydolur. Böylece kayıt hep giriş yapmış kişiye ait olur.
 */
const surum = new URL(import.meta.url).search;
const UC = '/api/method/cronbi_chat.push.subscriptions.';
const SONRA = 'cronbi-bildirim-sonra';
const SONRA_MS = 14 * 24 * 60 * 60 * 1000;
const dil = window.frappe?.boot?.lang || document.documentElement.lang || navigator.language || 'tr';
const YAZI = dil.startsWith('en') ? {
  ad: 'Notifications',
  soru: 'Get a notification when a new message comes.',
  ac: 'Turn on', sonra: 'Not now',
  iphone: 'To get notifications, tap Share in Safari. If you do not see it, tap “…” first. Then tap “Add to Home Screen”. Open chat from there and sign in again.',
  tamam: 'OK',
  hata: 'Notifications could not be turned on. Try again later.',
  kapali: 'This browser blocks notifications. Allow them in the site settings of the browser.',
} : {
  ad: 'Bildirimler',
  soru: 'Yeni mesaj gelince bildirim alın.',
  ac: 'Bildirimleri aç', sonra: 'Şimdi değil',
  iphone: 'Bildirim almak için Safari’de “Paylaş” düğmesine basın. Düğmeyi görmüyorsanız önce “…” düğmesine basın. Sonra “Ana Ekrana Ekle” seçeneğine basın. Sohbeti oradan açın ve yeniden giriş yapın.',
  tamam: 'Tamam',
  hata: 'Bildirimler açılamadı. Daha sonra yeniden deneyin.',
  kapali: 'Bu tarayıcı bildirimleri engelliyor. Tarayıcının site ayarından izin verin.',
};

async function cagir(ad, govde) {
  const yanit = await fetch(UC + ad, {
    method: govde ? 'POST' : 'GET',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token || '' },
    body: govde && JSON.stringify(govde),
    signal: AbortSignal.timeout(12000),
  });
  if (!yanit.ok) throw new Error(`istek ${yanit.status}`);
  return (await yanit.json()).message;
}

const baytlar = (metin) => Uint8Array.from(atob(metin.replace(/-/g, '+').replace(/_/g, '/')), (h) => h.charCodeAt(0));
const metne = (tampon) => btoa(String.fromCharCode(...new Uint8Array(tampon))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

async function kaydol(anahtar) {
  await navigator.serviceWorker.register(new URL('./isci.js', import.meta.url).pathname);
  const kapsam = new URL('./', import.meta.url).pathname;
  const kayit = await navigator.serviceWorker.getRegistration(kapsam);
  // `ready` bu sayfanın kapsamına bakar. Bu işçinin kapsamı ayrıdır, bu yüzden işçi burada beklenir.
  const isci = kayit.installing || kayit.waiting;
  if (!kayit.active && isci) {
    await new Promise((tamam) => isci.addEventListener('statechange', () => isci.state === 'activated' && tamam()));
  }
  let abone = await kayit.pushManager.getSubscription();
  if (abone && metne(abone.options.applicationServerKey) !== anahtar) {
    await abone.unsubscribe();
    abone = null;
  }
  abone ||= await kayit.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: baytlar(anahtar) });
  const { endpoint, keys } = abone.toJSON();
  await cagir('subscribe', { endpoint, p256dh: keys.p256dh, auth: keys.auth });
}

function serit(metin, dugmeler) {
  const stil = document.createElement('link');
  stil.rel = 'stylesheet';
  stil.href = new URL(`./bildirim.css${surum}`, import.meta.url).href;
  document.head.append(stil);
  const kutu = document.createElement('section');
  kutu.className = 'cb-serit';
  kutu.setAttribute('aria-label', YAZI.ad);
  const yazi = document.createElement('p');
  yazi.className = 'cb-yazi';
  yazi.setAttribute('role', 'status');
  yazi.textContent = metin;
  const yer = document.createElement('div');
  yer.className = 'cb-dugmeler';
  const kapat = () => { kutu.remove(); stil.remove(); };
  for (const [ad, ana, is] of dugmeler) {
    const dugme = document.createElement('button');
    dugme.type = 'button';
    dugme.className = ana ? 'cb-dugme cb-ana' : 'cb-dugme';
    dugme.textContent = ad;
    dugme.addEventListener('click', () => is({ kapat, yazi, dugme, yer }));
    yer.append(dugme);
  }
  kutu.append(yazi, yer);
  stil.addEventListener('load', () => document.body.append(kutu), { once: true });
}

const ertele = ({ kapat }) => {
  try { localStorage.setItem(SONRA, String(Date.now())); } catch { /* Depo kapalıysa şerit yeniden görünür. */ }
  kapat();
};
const ertelendi = () => {
  try { return Date.now() - Number(localStorage.getItem(SONRA) || 0) < SONRA_MS; } catch { return false; }
};

async function basla() {
  const destek = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
  // iPhone ve iPad bildirimi yalnız ana ekrandan açılan sayfaya verir.
  if (!destek) {
    if (navigator.standalone === false && !ertelendi()) serit(YAZI.iphone, [[YAZI.tamam, true, ertele]]);
    return;
  }
  navigator.serviceWorker.addEventListener('message', ({ data }) => {
    if (data?.cronbiBildirim) location.assign(data.cronbiBildirim);
  });
  navigator.serviceWorker.startMessages();
  if (Notification.permission === 'denied') return;
  const { key } = await cagir('settings');
  if (!key) return;
  if (Notification.permission === 'granted') {
    await kaydol(key);
    return;
  }
  if (ertelendi()) return;
  serit(YAZI.soru, [
    [YAZI.ac, true, async ({ kapat, yazi, dugme }) => {
      dugme.disabled = true;
      try {
        const izin = await Notification.requestPermission();
        if (izin === 'granted') {
          await kaydol(key);
          kapat();
          return;
        }
        yazi.textContent = izin === 'denied' ? YAZI.kapali : YAZI.soru;
      } catch {
        yazi.textContent = YAZI.hata;
      }
      dugme.disabled = false;
    }],
    [YAZI.sonra, false, ertele],
  ]);
}

basla().catch(() => { /* Bildirim açılamazsa sohbet eskisi gibi çalışır. */ });
