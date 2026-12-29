// Bağlantı önizlemesinin Raven sayfasında çıkmadığını denetler. İzole tarayıcıda çalışır.
// Çalıştırma: node scripts/onizleme-denetimi.mjs [chromium|webkit]
//
// Önce `scripts/onizleme_ornekleri.py` uydurma mesajları yazar. Sonra şu komut eski mesajları düzeltir:
//   bench --site chat.localhost execute cronbi_chat.link_previews.hide_old_ones
// Bu komuttan önce denetim düşmelidir. Kart o zaman eski mesajlarda görünür.
//
// Ortam değişkenleri:
//   ORNEK            örnek betiğinin son satırındaki JSON
//   SOHBET_ADRESI    deneme sitesi
//   DOSYA_KOKU       yazılırsa betikler sunucudan değil bu klasörden gelir (cronbi_chat/public)
//   RESIM_KLASORU    yazılırsa ekran görüntüleri buraya kaydedilir
import { createRequire } from 'node:module';
import { join } from 'node:path';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motorAdi = process.argv[2] === 'webkit' ? 'webkit' : 'chromium';
const { SOHBET_ADRESI: SOHBET = 'http://chat.localhost:8520', RESIM_KLASORU: RESIM, DOSYA_KOKU } = process.env;
const ornek = JSON.parse(process.env.ORNEK);
// Raven'in çizdiği bütün önizlemeler: kart, video kutusu ve başka sitenin çerçevesi.
const KART = 'a[data-media-root], [data-media-root] iframe, iframe, img[src*="ytimg"]';
const SATIR = /^(Önizlemeyi göster|Show preview)$/;
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${!ok && not ? ' | ' + not : ''}`); };
const gorunur = (yer, timeout = 8000) => yer.waitFor({ timeout }).then(() => true, () => false);

const tarayici = await (motorAdi === 'webkit' ? webkit : chromium).launch();
console.log('tarayici', motorAdi, tarayici.version());

async function ekran(en, boy) {
  const dar = en < 768;
  const context = await tarayici.newContext({ viewport: { width: en, height: boy }, locale: 'tr-TR', colorScheme: 'light', hasTouch: dar });
  await context.addInitScript(() => localStorage.setItem('cronbi-bildirim-sonra', String(Date.now())));
  if (DOSYA_KOKU) {
    await context.route('**/assets/cronbi_chat/**', (yol) => yol.fulfill({ path: join(DOSYA_KOKU, new URL(yol.request().url()).pathname.split('/cronbi_chat/')[1]) }));
  }
  const giris = await context.request.post(`${SOHBET}/api/method/login`, { form: { usr: ornek.kisi, pwd: ornek.parola } });
  if (!giris.ok()) throw new Error(`giriş ${giris.status()}`);
  const page = await context.newPage();
  const istenen = [], hatalar = [];
  page.on('request', (r) => { if (/preview_links|ytimg|youtube/.test(r.url())) istenen.push(r.url()); });
  // WebKit, sayfadan çıkarken yarım kalan bu Raven isteğini hata sayar. Önizlemeyle ilgisi yoktur.
  page.on('pageerror', (e) => { if (!/refresh_user_active_state/.test(String(e))) hatalar.push(String(e).slice(0, 200)); });
  const mesaj = (kimlik) => page.locator(`[data-message-id="${kimlik}"]`).first();
  const bagli = (yer, adres = ornek.adres) => gorunur(yer.locator(`a[href="${adres}"]:not([data-media-root])`).first());
  const resimCek = async (konu) => { if (RESIM) await page.screenshot({ path: join(RESIM, `${konu}-${motorAdi}-${en}.png`) }); };

  await page.goto(`${SOHBET}/raven/${encodeURIComponent(ornek.alan)}/${ornek.kanal}`, { waitUntil: 'domcontentloaded' });
  await page.locator('[data-raven-editor] .ProseMirror').first().waitFor({ state: 'attached', timeout: 45000 });
  const kurulum = page.locator('#setup-title');
  if (await gorunur(kurulum, 1500)) {
    await page.locator('form button[type="submit"]').click();
    await kurulum.waitFor({ state: 'detached', timeout: 20000 });
  }
  await gorunur(mesaj(ornek.bot));
  await page.waitForTimeout(1200); // kart geç gelirse burada görünür

  for (const [ad, kimlik, adres] of [['eski mesaj', ornek.eski], ['eski video bağlantısı', ornek.video, 'https://www.youtube.com/watch?v=abcdefghijk'], ['bot mesajı', ornek.bot], ['resimli mesaj', ornek.resim]]) {
    const yer = mesaj(kimlik);
    await yer.scrollIntoViewIfNeeded().catch(() => {});
    adim(`${en}: ${ad}: bağlantı duruyor`, await bagli(yer, adres));
    adim(`${en}: ${ad}: kart yok`, (await yer.locator(KART).count()) === 0);
  }
  const boylar = await mesaj(ornek.eski).evaluate((m) => {
    const yazi = m.querySelector('p').getBoundingClientRect();
    return Math.round(m.getBoundingClientRect().bottom - yazi.bottom);
  });
  adim(`${en}: kartın yerinde boşluk yok`, boylar <= 24, `${boylar} piksel`);
  const resim = mesaj(ornek.resim).locator('img[src*="ornek-resim"]').first();
  await resim.scrollIntoViewIfNeeded().catch(() => {});
  adim(`${en}: yüklenen resim görünüyor`, (await gorunur(resim)) && await resim.evaluate(async (r) => { await r.decode().catch(() => {}); return r.naturalWidth > 0; }));
  adim(`${en}: alıntılı yanıtta alıntı duruyor`, /ORNEK-1/.test(await mesaj(ornek.yanit).innerText()));
  adim(`${en}: belge kartı duruyor`, await gorunur(mesaj(ornek.belge).getByText(/onizleme@ornek\.test|Ada Örnek/).first()));
  await mesaj(ornek.eski).scrollIntoViewIfNeeded().catch(() => {});
  await page.waitForTimeout(300);
  await resimCek('kanal');

  // --- Yeni mesaj, sayfa açıkken
  const kutu = page.locator('[data-raven-editor] .ProseMirror').first();
  const damga = `yeni-${motorAdi}-${en}-${String(Date.now()).slice(-6)}`;
  await kutu.click();
  await kutu.pressSequentially(`${damga} ${ornek.adres} `);
  const yanit = page.waitForResponse((y) => /send_message/.test(y.url()), { timeout: 10000 });
  if (dar) await page.locator('[data-raven-editor]').first().locator('xpath=../..').locator('button[data-variant="solid"]').last().click();
  else await kutu.press('Enter');
  adim(`${en}: yeni mesaj gitti`, (await yanit).ok());
  const yeni = page.locator('[data-message-id]').filter({ hasText: damga }).last();
  await page.waitForTimeout(1500);
  adim(`${en}: yeni mesaj: bağlantı duruyor`, await bagli(yeni));
  adim(`${en}: yeni mesaj: kart yok`, (await yeni.locator(KART).count()) === 0);

  // --- Mesaj menüsü
  let menu;
  if (dar) {
    // Uzun basış. Playwright'ın faresi dokunma sayılmaz, bu yüzden olayı kendimiz yollarız.
    const yazi = yeni.locator('p').first();
    const yer = await yazi.boundingBox();
    const parmak = { pointerType: 'touch', pointerId: 7, isPrimary: true, bubbles: true, clientX: yer.x + 5, clientY: yer.y + 5 };
    await yazi.dispatchEvent('pointerdown', parmak);
    await page.waitForTimeout(700);
    await yazi.dispatchEvent('pointerup', parmak);
    menu = page.getByRole('dialog');
  } else {
    await yeni.locator('p').first().click({ button: 'right', position: { x: 5, y: 5 } });
    menu = page.getByRole('menu');
  }
  adim(`${en}: menü açıldı`, await gorunur(menu.getByText(/^(Düzenle|Edit)$/).first()));
  await page.waitForTimeout(300);
  adim(`${en}: menüde “Önizlemeyi göster” yok`, (await menu.locator('button:visible, [role=menuitem]:visible').filter({ hasText: SATIR }).count()) === 0);
  await resimCek('menu');
  if (!dar) {
    await page.keyboard.press('ArrowDown');
    const gezilen = [];
    for (let i = 0; i < 25; i++) { gezilen.push(await page.evaluate(() => document.activeElement?.textContent.trim())); await page.keyboard.press('ArrowDown'); }
    adim(`${en}: klavye menüde ilerliyor ve gizli satıra uğramıyor`, new Set(gezilen).size > 4 && !gezilen.some((g) => SATIR.test(g)), [...new Set(gezilen)].join(', '));
  }
  await page.keyboard.press('Escape');

  // --- Konu dizisi
  await page.goto(`${SOHBET}/raven/${encodeURIComponent(ornek.alan)}/${ornek.kanal}/thread/${ornek.konu}`, { waitUntil: 'domcontentloaded' });
  adim(`${en}: konu dizisi: bağlantı duruyor`, await bagli(mesaj(ornek.dizide)));
  await page.waitForTimeout(1200);
  adim(`${en}: konu dizisi: kart yok`, (await mesaj(ornek.dizide).locator(KART).count()) === 0);
  await resimCek('konu');

  adim(`${en}: tarayıcı önizleme istemedi`, istenen.length === 0, istenen.slice(0, 3).join(' '));
  adim(`${en}: sayfa yana taşmıyor`, await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth));
  adim(`${en}: sayfa hatası yok`, hatalar.length === 0, hatalar.join(' / '));
  await context.close();
}

try { await Promise.all([ekran(320, 640), ekran(1280, 800)]); } catch (hata) { adim('denetim tamamlandı', false, String(hata).slice(0, 400)); }
await tarayici.close();
console.log(`toplam ${gecen + kalan}, geçen ${gecen}, kalan ${kalan}`);
process.exit(kalan ? 1 : 0);
