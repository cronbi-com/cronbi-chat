// Tarayıcı bildirimlerinin denetimi. İzole tarayıcıda çalışır.
// Çalıştırma: node frontend/testler/bildirim-denetimi.mjs [gorunum|gercek] [chromium|webkit]
//
//   gorunum   şeridi altı genişlikte, klavyeyle ve iPhone durumunda dener. İnternet istemez.
//   gercek    Google Chrome ile gerçek bir bildirim alır. İnternet ve çalışan bir kuyruk işçisi ister.
//
// Ortam değişkenleri:
//   SOHBET_ADRESI                  sohbet sitesinin adresi
//   SOHBET_KISI, SOHBET_PAROLA     bildirimi alacak deneme kişisi
//   YAZAN_KISI, YAZAN_PAROLA       mesajı yazacak deneme kişisi. Yalnız “gercek” için gerekir.
//   KANAL                          ikisinin de üyesi olduğu kanalın kimliği
//   RESIM_KLASORU                  yazılırsa ekran görüntüleri buraya kaydedilir
import { mkdtemp, rm } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const is = process.argv[2] || 'gorunum';
const motor = process.argv[3] === 'webkit' ? webkit : chromium;
const { SOHBET_ADRESI: SOHBET = 'http://chat.localhost:8520', KANAL, RESIM_KLASORU: RESIM } = process.env;
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not ? ' | ' + not : ''}`); };

async function gir(istek, kisi, parola) {
  const yanit = await istek.post(`${SOHBET}/api/method/login`, { form: { usr: kisi, pwd: parola } });
  if (!yanit.ok()) throw new Error(`giriş ${yanit.status()}`);
}

async function gorunum() {
  const tarayici = await motor.launch();
  const kok = await tarayici.newContext();
  await gir(kok.request, process.env.SOHBET_KISI, process.env.SOHBET_PAROLA);
  const oturum = await kok.storageState();
  const ekranlar = [[320, 640], [360, 740], [375, 812], [390, 844], [844, 390], [768, 1024], [1280, 800]];
  await Promise.all(ekranlar.map(async ([width, height], sira) => {
    const tema = sira % 2 ? 'dark' : 'light';
    const context = await tarayici.newContext({ storageState: oturum, viewport: { width, height }, colorScheme: tema });
    // Başsız tarayıcı izni baştan kapalı sayar. Kişinin tarayıcısında soru daha sorulmamıştır.
    await context.addInitScript(() => {
      window.PushManager ||= class {};
      window.Notification ||= class {};
      Object.defineProperty(Notification, 'permission', { get: () => 'default' });
      Notification.requestPermission = async () => 'denied';
    });
    const page = await context.newPage();
    await page.goto(`${SOHBET}/raven`, { waitUntil: 'domcontentloaded' });
    const serit = page.locator('.cb-serit');
    await serit.waitFor({ timeout: 40000 });
    await page.waitForTimeout(400);
    const olcu = await serit.evaluate((kutu) => {
      const k = kutu.getBoundingClientRect();
      return {
        sigar: k.left >= 0 && k.right <= innerWidth && k.top >= 0 && k.bottom <= innerHeight,
        tasma: document.documentElement.scrollWidth > innerWidth,
        yazi: Math.min(...[...kutu.querySelectorAll('p,button')].map((o) => parseFloat(getComputedStyle(o).fontSize))),
        hedef: Math.min(...[...kutu.querySelectorAll('button')].map((o) => Math.min(o.offsetHeight, o.offsetWidth))),
      };
    });
    adim(`${width}: şerit sığar, yazı ve düğme yeterince büyük`, olcu.sigar && !olcu.tasma && olcu.yazi >= 14 && olcu.hedef >= 44, JSON.stringify(olcu));
    if (RESIM) await page.screenshot({ path: join(RESIM, `bildirim-${motor.name()}-${width}.png`) });
    if (width === 320) {
      await page.getByRole('button', { name: 'Bildirimleri aç' }).click();
      adim('320: izin verilmezse şerit nedeni yazar', await serit.getByText('Tarayıcının site ayarından').waitFor({ timeout: 5000 }).then(() => true, () => false));
    }
    if (width === 1280) {
      const sonra = page.getByRole('button', { name: 'Şimdi değil' });
      await page.getByRole('button', { name: 'Bildirimleri aç' }).focus();
      await page.keyboard.press(motor === webkit ? 'Alt+Tab' : 'Tab');
      const bicim = await sonra.evaluate((o) => ({ odak: document.activeElement === o, cizgi: getComputedStyle(o).textDecorationLine, halka: getComputedStyle(o).outlineStyle }));
      adim('1280: klavye odağı alt çizgiyle görünür, halka yok', bicim.odak && bicim.cizgi === 'underline' && bicim.halka === 'none', JSON.stringify(bicim));
      await page.keyboard.press('Enter');
      await serit.waitFor({ state: 'detached' });
      await page.reload({ waitUntil: 'domcontentloaded' });
      await page.waitForTimeout(3000);
      adim('1280: “Şimdi değil” sonrası şerit yeniden çıkmaz', (await serit.count()) === 0);
    }
    await context.close();
  }));

  const iphone = await tarayici.newContext({ storageState: oturum, viewport: { width: 390, height: 844 } });
  await iphone.addInitScript(() => {
    delete window.PushManager;
    Object.defineProperty(navigator, 'standalone', { get: () => false });
  });
  const page = await iphone.newPage();
  await page.goto(`${SOHBET}/raven`, { waitUntil: 'domcontentloaded' });
  adim('iPhone durumu: şerit ana ekrana eklemeyi anlatır', await page.getByText('Ana Ekrana Ekle').waitFor({ timeout: 40000 }).then(() => true, () => false));
  if (RESIM) await page.screenshot({ path: join(RESIM, `bildirim-${motor.name()}-iphone.png`) });
  await tarayici.close();
}

async function gercek() {
  const profil = await mkdtemp(join(tmpdir(), 'cronbi-bildirim-'));
  const context = await chromium.launchPersistentContext(profil, {
    channel: 'chrome', headless: true, locale: 'tr-TR', permissions: ['notifications'], viewport: { width: 1280, height: 800 },
    args: [`--unsafely-treat-insecure-origin-as-secure=${SOHBET}`],
  });
  try {
    await gir(context.request, process.env.SOHBET_KISI, process.env.SOHBET_PAROLA);
    const page = context.pages()[0];
    const kayit = page.waitForResponse((y) => y.url().includes('subscriptions.subscribe'), { timeout: 45000 });
    await page.goto(`${SOHBET}/raven`, { waitUntil: 'domcontentloaded' });
    adim('izin verilmiş Chrome kendiliğinden kaydolur', (await kayit).ok(), String((await kayit).status()));

    const yazan = await chromium.launch();
    const oteki = await yazan.newContext();
    await gir(oteki.request, process.env.YAZAN_KISI, process.env.YAZAN_PAROLA);
    const sayfa = await oteki.newPage();
    await sayfa.goto(`${SOHBET}/raven`, { waitUntil: 'domcontentloaded' });
    const metin = `Bildirim denemesi ${Date.now()}`;
    const durum = await sayfa.evaluate(async ([kanal, yazi]) => (await fetch('/api/method/raven.api.raven_message.send_message', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token },
      body: JSON.stringify({ channel_id: kanal, text: `<p>${yazi}</p>` }),
    })).status, [KANAL, metin]);
    await yazan.close();
    adim('öteki kişi mesaj yazar', durum === 200, String(durum));

    const gelen = await page.evaluate(async (aranan) => {
      const isci = await navigator.serviceWorker.getRegistration('/assets/cronbi_chat/bildirim/');
      for (let i = 0; i < 60; i++) {
        const bulunan = (await isci.getNotifications()).find((b) => b.body === aranan);
        if (bulunan) return { baslik: bulunan.title, adres: bulunan.data.url };
        await new Promise((t) => setTimeout(t, 500));
      }
      return null;
    }, metin);
    adim('bildirim Google üzerinden gelir ve çözülür', Boolean(gelen), JSON.stringify(gelen));
    adim('bildirim o kanalı açar', Boolean(gelen?.adres.endsWith(`/${KANAL}`)));

    const cikis = await page.evaluate(async () => (await fetch('/api/method/logout', { method: 'POST', headers: { 'X-Frappe-CSRF-Token': window.csrf_token } })).status);
    adim('kişi çıkış yapar', cikis === 200, String(cikis));
  } finally {
    await context.close();
    await rm(profil, { recursive: true, force: true });
  }
}

await (is === 'gercek' ? gercek() : gorunum());
console.log(`${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
