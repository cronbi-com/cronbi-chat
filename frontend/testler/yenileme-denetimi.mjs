// Aşağı çekince yenilemenin denetimi. İzole tarayıcıda çalışır.
// Çalıştırma: node frontend/testler/yenileme-denetimi.mjs [chromium|webkit]
//
// Chromium gerçek dokunma olayı gönderir. WebKit'te dokunma olayı sayfanın içinde üretilir.
// Ana ekran durumu iki tarayıcıda da taklittir. Gerçek ana ekran denemesi telefonda yapılır.
//
// Ortam değişkenleri:
//   SOHBET_ADRESI                  sohbet sitesinin adresi
//   SOHBET_KISI, SOHBET_PAROLA     yenileyen deneme kişisi
//   YAZAN_KISI, YAZAN_PAROLA       mesajı yazan deneme kişisi
//   KANAL                          ikisinin de üyesi olduğu kanalın kimliği
//   RESIM_KLASORU                  yazılırsa ekran görüntüleri buraya kaydedilir
import { createRequire } from 'node:module';
import { join } from 'node:path';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motor = process.argv[2] === 'webkit' ? webkit : chromium;
const { SOHBET_ADRESI: SOHBET = 'http://chat.localhost:8520', KANAL, RESIM_KLASORU: RESIM } = process.env;
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not ? ' | ' + not : ''}`); };
const bekle = (ms) => new Promise((t) => setTimeout(t, ms));

const tarayici = await motor.launch();

async function oturumAc(kisi, parola) {
  const context = await tarayici.newContext();
  const yanit = await context.request.post(`${SOHBET}/api/method/login`, { form: { usr: kisi, pwd: parola } });
  if (!yanit.ok()) throw new Error(`giriş ${yanit.status()}`);
  // Oturumun ilk sayfası güvenlik anahtarını üretir. Sayfalar birlikte açılınca anahtar tek kalsın.
  await context.request.get(`${SOHBET}/raven`);
  const durum = await context.storageState();
  await context.close();
  return durum;
}

const [oturum, yazanOturum] = await Promise.all([
  oturumAc(process.env.SOHBET_KISI, process.env.SOHBET_PAROLA),
  oturumAc(process.env.YAZAN_KISI, process.env.YAZAN_PAROLA),
]);
const yazan = await (await tarayici.newContext({ storageState: yazanOturum })).newPage();
await yazan.goto(`${SOHBET}/raven`, { waitUntil: 'domcontentloaded' });
const yaz = (metin) => yazan.evaluate(async ([kanal, yazi]) => {
  const yanit = await fetch('/api/method/raven.api.raven_message.send_message', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token },
    body: JSON.stringify({ channel_id: kanal, text: `<p>${yazi}</p>` }),
  });
  if (!yanit.ok) throw new Error(`mesaj ${yanit.status}`);
}, [KANAL, metin]);
for (let i = 0; i < 25; i++) await yaz(`Dolgu mesajı ${i + 1}`);

/** Sayfayı ana ekrandan açılmış gibi hazırlar. */
async function ac({ width = 390, height = 844, anaEkran = true, hareketsiz = false, yol = '', tema = 'light' } = {}) {
  const context = await tarayici.newContext({
    storageState: oturum, viewport: { width, height }, hasTouch: true, colorScheme: tema,
    reducedMotion: hareketsiz ? 'reduce' : 'no-preference', ...(motor === chromium && { isMobile: true }),
  });
  await context.addInitScript((acik) => {
    localStorage.setItem('cronbi-bildirim-sonra', String(Date.now()));
    const asil = window.matchMedia.bind(window);
    window.matchMedia = (soru) => /display-mode:\s*standalone/.test(soru)
      ? Object.assign(new EventTarget(), { matches: acik, media: soru, addListener() {}, removeListener() {} })
      : asil(soru);
  }, anaEkran);
  const page = await context.newPage();
  page.yenilenen = [];
  page.on('request', (i) => { if (/get_newer_messages|get_all_channels/.test(i.url())) page.yenilenen.push(i.url()); });
  await page.goto(`${SOHBET}/raven${yol}`, { waitUntil: 'domcontentloaded' });
  if (motor === chromium) page.cdp = await context.newCDPSession(page);
  return page;
}

/** Parmağı bir noktadan ötekine sürer. `birak: false` ise parmak ekranda kalır. */
async function sur(page, [x, y], [dx, dy], { birak = true, bekleme = 0, adet = 12, yarida } = {}) {
  const gonder = page.cdp
    ? (type, px, py) => page.cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x: px, y: py }] })
    : (type, px, py) => page.evaluate(([tur, cx, cy]) => {
      if (tur === 'touchStart') window.dokunulan = document.elementFromPoint(cx, cy);
      const olay = new Event(tur.toLowerCase(), { bubbles: true, cancelable: true });
      const nokta = { identifier: 1, target: window.dokunulan, clientX: cx, clientY: cy };
      Object.assign(olay, { touches: tur === 'touchEnd' ? [] : [nokta], changedTouches: [nokta] });
      window.dokunulan.dispatchEvent(olay);
    }, [type, px, py]);
  await gonder('touchStart', x, y);
  if (bekleme) await bekle(bekleme);
  for (let i = 1; i <= adet; i++) {
    if (yarida && i === adet / 2) await yarida();
    await gonder('touchMove', x + (dx * i) / adet, y + (dy * i) / adet);
    await bekle(16);
  }
  if (birak) await gonder('touchEnd', x + dx, y + dy);
  return () => gonder('touchEnd', x + dx, y + dy);
}

const gosterge = (page) => page.locator('.cy-gosterge');
const gorunur = (page) => gosterge(page).evaluateAll(([o]) => Boolean(o) && Number(getComputedStyle(o).opacity) > 0.05);
const mesajlar = (page) => page.locator('[data-message-id]');
const kanalAc = async (secenek) => {
  const page = await ac({ ...secenek, yol: `/Helpdesk/${KANAL}` });
  await mesajlar(page).first().waitFor({ timeout: 40000 });
  await bekle(1200);
  page.yenilenen.length = 0;
  return page;
};
const BASLIK = [200, 22];
const CEKIS = [0, 200];

async function calisir(ad, is) {
  try { await is(); } catch (hata) { adim(ad, false, String(hata).split('\n')[0]); }
}

await Promise.all([
  calisir('başlıktan çekme', async () => {
    const page = await kanalAc();
    const kutu = page.locator('[contenteditable="true"]').first();
    await kutu.click();
    await page.keyboard.type('Yarım kalan mesaj');
    await page.locator('input[type=file]').first().setInputFiles({ name: 'taslak.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n%%EOF') });
    await page.getByText('taslak.pdf').first().waitFor({ timeout: 10000 });
    const metin = `Yeni mesaj ${Date.now()}`;
    await yaz(metin);
    const isaret = await page.evaluate(() => (window.ayniSayfa = Math.random()));
    page.yenilenen.length = 0;
    const birak = await sur(page, BASLIK, CEKIS, { birak: false });
    const olcu = await gosterge(page).evaluate((o) => {
      const k = o.getBoundingClientRect(), b = getComputedStyle(o);
      return { yazi: o.innerText.trim(), punto: parseFloat(b.fontSize), sigar: k.left >= 0 && k.right <= innerWidth && k.top >= 0, opaklik: Number(b.opacity), sira: Number(b.zIndex) };
    });
    adim('başlık: çekerken gösterge görünür ve ne yapılacağını yazar', olcu.sigar && olcu.opaklik > 0.9 && olcu.punto >= 14 && olcu.yazi === 'Bırakın, yenilensin' && olcu.sira > 999999999, JSON.stringify(olcu));
    if (RESIM) await page.screenshot({ path: join(RESIM, `yenileme-${motor.name()}-cek.png`) });
    await birak();
    adim('başlık: gösterge “Yenileniyor” yazar', await page.getByText('Yenileniyor').waitFor({ timeout: 3000 }).then(() => true, () => false));
    adim('başlık: yeni mesaj gelir', await page.getByText(metin).first().waitFor({ timeout: 10000 }).then(() => true, () => false), `${page.yenilenen.length} istek`);
    adim('başlık: gösterge işi bitince kaybolur', await page.waitForFunction(() => Number(getComputedStyle(document.querySelector('.cy-gosterge')).opacity) < 0.05, null, { timeout: 12000 }).then(() => true, () => false));
    adim('başlık: yarım mesaj ve eklenen dosya durur', (await kutu.innerText()).includes('Yarım kalan mesaj') && await page.getByText('taslak.pdf').first().isVisible());
    adim('başlık: açık kanal ve sayfa değişmez', page.url().endsWith(`/${KANAL}`) && (await page.evaluate(() => window.ayniSayfa)) === isaret, page.url());
    await page.context().close();
  }),

  calisir('mesaj listesi', async () => {
    const page = await kanalAc({ width: 320, height: 640 });
    const liste = await mesajlar(page).first().evaluateHandle((o) => { while (o && !/auto|scroll/.test(getComputedStyle(o).overflowY)) o = o.parentElement; return o; });
    const ust = () => liste.evaluate((o) => o.scrollTop);
    adim('liste: liste kaydırılmış durumda', (await ust()) > 100, String(await ust()));
    await sur(page, [160, 300], CEKIS);
    await bekle(300);
    adim('liste: ortadayken çekmek yenilemez', !(await gorunur(page)) && page.yenilenen.length === 0);
    // Her çıkışta eski mesajlar yüklenir. Kanalın ilk mesajına gelince liste en başta kalır.
    for (let i = 0, durdu = 0; i < 60 && durdu < 3; i++) {
      durdu = (await liste.evaluate((o) => { const y = o.scrollTop; o.scrollTop = 0; return y; })) === 0 ? durdu + 1 : 0;
      await bekle(500);
    }
    page.yenilenen.length = 0;
    await sur(page, [160, 200], CEKIS);
    adim('liste: en baştayken çekmek yeniler', await page.getByText('Yenileniyor').waitFor({ timeout: 3000 }).then(() => true, () => false));
    await page.context().close();
  }),

  calisir('başlatmayan hareketler', async () => {
    const page = await kanalAc();
    const dene = async (ad, bas, yol, secenek) => {
      const birak = await sur(page, bas, yol, { ...secenek, birak: false });
      const cikti = await gorunur(page);
      await birak();
      await bekle(250);
      adim(`${ad} yenilemez`, !cikti && !(await gorunur(page)));
    };
    await dene('yatay kaydırma', [60, 22], [250, 60]);
    await dene('yukarı itme', [200, 300], [0, -200]);
    await dene('basılı tutup sürükleme', BASLIK, CEKIS, { bekleme: 650 });
    const yazi = await page.locator('[contenteditable="true"]').first().boundingBox();
    await dene('yazı alanından çekme', [yazi.x + 40, yazi.y + yazi.height / 2], [0, 60 + 100]);
    await page.evaluate(() => getSelection().selectAllChildren(document.querySelector('[data-message-id]')));
    await dene('metin seçiliyken çekme', BASLIK, CEKIS);
    await page.evaluate(() => getSelection().removeAllRanges());
    await dene('kısa çekiş', BASLIK, [0, 8]);
    await page.evaluate(() => { const d = document.createElement('div'); d.id = 'pencere'; d.setAttribute('role', 'dialog'); d.style.cssText = 'position:fixed;inset:300px 0 0;background:#fff'; d.append(document.createElement('p')); document.body.append(d); });
    await dene('açık pencere varken çekme', BASLIK, CEKIS);
    await page.evaluate(() => document.getElementById('pencere').remove());
    page.yenilenen.length = 0;
    await sur(page, BASLIK, [0, 70]);
    await bekle(500);
    adim('yarım çekiş vazgeçme sayılır', !(await gorunur(page)) && page.yenilenen.length === 0);
    await page.context().close();
  }),

  calisir('silinen öğe', async () => {
    const page = await kanalAc();
    const koy = () => page.evaluate(() => { const d = document.createElement('div'); d.id = 'gecici'; d.style.cssText = 'position:fixed;inset:0 0 auto;height:44px;z-index:70'; document.body.append(d); });
    const sil = () => page.evaluate(() => document.getElementById('gecici').remove());
    await koy();
    await sur(page, BASLIK, CEKIS, { yarida: sil });
    adim('parmağın altındaki öğe silinse de çekiş sürer', await page.getByText('Yenileniyor').waitFor({ timeout: 3000 }).then(() => true, () => false));
    await bekle(3000);
    await koy();
    await sur(page, BASLIK, [0, 70], { yarida: sil });
    await bekle(500);
    adim('öğe silinip çekiş yarım kalırsa gösterge ekranda kalmaz', !(await gorunur(page)));
    await page.context().close();
  }),

  calisir('sekme', async () => {
    const page = await kanalAc({ anaEkran: false });
    await sur(page, BASLIK, CEKIS);
    await bekle(300);
    adim('tarayıcı sekmesinde hiçbir şey eklenmez', (await gosterge(page).count()) === 0 && page.yenilenen.length === 0);
    await page.context().close();
  }),

  calisir('kanal listesi', async () => {
    const page = await ac({ width: 360, height: 740, yol: '/Helpdesk', tema: 'dark' });
    await page.getByText('segika', { exact: false }).first().waitFor({ timeout: 40000 });
    // Raven aynı isteği iki saniye içinde yinelemez.
    await bekle(3000);
    page.yenilenen.length = 0;
    await sur(page, [180, 260], CEKIS);
    const yeniler = await page.getByText('Yenileniyor').waitFor({ timeout: 3000 }).then(() => true, () => false);
    if (RESIM) await page.screenshot({ path: join(RESIM, `yenileme-${motor.name()}-liste.png`) });
    for (let i = 0; i < 24 && !page.yenilenen.length; i++) await bekle(250);
    adim('kanal listesi: çekince liste yeniden istenir', yeniler && page.yenilenen.length > 0 && page.url().endsWith('/Helpdesk'), `${page.yenilenen.length} istek`);
    await page.context().close();
  }),

  calisir('Raven kendi yenilemesi', async () => {
    const page = await ac({ yol: '/threads' });
    await page.locator('.lucide-loader-circle').first().waitFor({ state: 'attached', timeout: 40000 });
    await bekle(1000);
    const birak = await sur(page, [200, 400], CEKIS, { birak: false });
    adim('konular listesi: yalnız Raven’in göstergesi çıkar', !(await gorunur(page)));
    await birak();
    await page.context().close();
  }),

  calisir('bağlantı yok', async () => {
    const page = await kanalAc({ width: 844, height: 390 });
    await page.context().setOffline(true);
    await sur(page, BASLIK, CEKIS);
    adim('bağlantı yoksa gösterge bunu yazar', await page.getByText('Bağlantı yok').waitFor({ timeout: 9000 }).then(() => true, () => false));
    adim('bağlantı yoksa mesajlar ekranda kalır', (await mesajlar(page).count()) > 0);
    await page.context().close();
  }),

  calisir('biten oturum', async () => {
    const page = await kanalAc();
    const kutu = page.locator('[contenteditable="true"]').last();
    await kutu.click();
    await page.keyboard.type('Oturum bitse de kalan yazı');
    await bekle(900);
    await page.context().clearCookies();
    await sur(page, BASLIK, CEKIS);
    adim('oturum bitince giriş ekranı gelir', await page.waitForURL('**/login**', { timeout: 15000 }).then(() => true, () => false), page.url());
    await page.context().addCookies(oturum.cookies);
    await page.goto(`${SOHBET}/raven/Helpdesk/${KANAL}`, { waitUntil: 'domcontentloaded' });
    adim('yeniden girince yarım mesaj yerindedir', await page.getByText('Oturum bitse de kalan yazı').waitFor({ timeout: 25000 }).then(() => true, () => false));
    await page.context().close();
  }),

  calisir('art arda çekme', async () => {
    const page = await kanalAc();
    let sorulan = 0;
    await page.route('**/frappe.auth.get_logged_user', async (yol) => { sorulan++; await bekle(2500); await yol.continue(); });
    await sur(page, BASLIK, CEKIS);
    await sur(page, BASLIK, CEKIS);
    adim('yenileme sürerken ikinci çekiş yeni istek açmaz', sorulan === 1, String(sorulan));
    adim('tarayıcının kendi yenilemesi kapalıdır', (await page.evaluate(() => getComputedStyle(document.documentElement).overscrollBehaviorY)) === 'contain');
    await page.waitForFunction(() => !document.querySelector('.cy-gosterge').dataset.durum, null, { timeout: 9000 });
    adim('iş bitince ekran okuyucuya eski yazı kalmaz', await page.waitForFunction(() => getComputedStyle(document.querySelector('.cy-gosterge')).visibility === 'hidden', null, { timeout: 3000 }).then(() => true, () => false));
    await page.context().close();
  }),

  calisir('kaymış sayfa', async () => {
    const page = await kanalAc();
    await page.evaluate(() => { document.body.style.cssText = 'height:3000px;overflow:visible'; document.documentElement.style.overflow = 'visible'; document.documentElement.style.height = 'auto'; scrollTo(0, 400); });
    const kaydi = await page.evaluate(() => document.scrollingElement.scrollTop);
    await sur(page, [200, 100], CEKIS);
    adim('sayfanın kendisi kaymışsa çekmek yenilemez', kaydi > 0 && page.yenilenen.length === 0, String(kaydi));
    await page.context().close();
  }),

  calisir('takılmış sayfa', async () => {
    const page = await kanalAc();
    await page.evaluate(() => { document.getElementById('root').style.display = 'none'; document.getElementById('root').replaceChildren(); });
    await sur(page, [200, 200], CEKIS);
    adim('boş kalmış sayfa baştan yüklenir', await mesajlar(page).first().waitFor({ timeout: 25000 }).then(() => true, () => false));
    await page.context().close();
  }),

  calisir('hareket', async () => {
    const page = await kanalAc({ hareketsiz: true });
    const birak = await sur(page, BASLIK, CEKIS, { birak: false });
    const b = await gosterge(page).evaluate((o) => ({ gecis: getComputedStyle(o).transitionProperty, sure: getComputedStyle(o).transitionDuration, donus: getComputedStyle(o.querySelector('svg')).animationName, opaklik: Number(getComputedStyle(o).opacity) }));
    adim('hareket azaltılınca gösterge kaymaz ve dönmez, yine görünür', b.donus === 'none' && b.opaklik > 0.9 && !/transform/.test(b.gecis), JSON.stringify(b));
    await birak();
    const donus = await gosterge(page).evaluate((o) => getComputedStyle(o.querySelector('svg')).animationName);
    adim('hareket azaltılınca “Yenileniyor” yazısı yeter', donus === 'none' && await page.getByText('Yenileniyor').isVisible());
    await page.context().close();
  }),
]);

await tarayici.close();
console.log(`${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
