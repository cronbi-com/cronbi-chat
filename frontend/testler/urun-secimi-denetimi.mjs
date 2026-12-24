// “/” ile ürün seçiminin tarayıcı denetimi. İzole tarayıcıda çalışır.
// Çalıştırma: node frontend/testler/urun-secimi-denetimi.mjs [chromium|webkit]
// Önce ürün sitesi, sohbet sitesi ve frontend/deneme/panel_vekili.py çalışıyor olmalı.
// Bir kişi dakikada en çok 90 arama yapar. Denetimi arka arkaya çalıştırırken bir dakika bekleyin.
//
// Ortam değişkenleri:
//   PANEL_ADRESI, SOHBET_ADRESI    modülün ve sohbet sitesinin tarayıcıdaki adresi
//   SOHBET_KISI, SOHBET_PAROLA     Raven sayfasına girecek deneme kişisi
//   KANAL                          ürünü olan kanalın adresi. Örnek: Helpdesk/helpdesk-a-kanali
//   YALNIZ                         yazılırsa tek ekran denenir. Örnek: raven-320
//   RESIM_KLASORU                  yazılırsa ekran görüntüleri buraya kaydedilir
import { createRequire } from 'node:module';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motorAdi = process.argv[2] === 'webkit' ? 'webkit' : 'chromium';
const PANEL = process.env.PANEL_ADRESI || 'http://panel.localhost:8530';
const SOHBET = process.env.SOHBET_ADRESI || 'http://chat.localhost:8520';
const KANAL = process.env.KANAL || 'Helpdesk/helpdesk-thoptan-istoc-crm';
const RESIM = process.env.RESIM_KLASORU;
const UC = '**/api/method/cronbi_chat.products.search.search';
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not ? ' | ' + not : ''}`); };
const bekle = (is) => is.then(() => true, () => false);

const browser = await (motorAdi === 'webkit' ? webkit : chromium).launch();
console.log('tarayici', motorAdi, browser.version());

/** Sohbet modülünü deneme panelinde açar. */
async function modulAc(context) {
  const page = await context.newPage();
  await page.goto(`${PANEL}/deneme/index.html?sohbet=${encodeURIComponent(SOHBET)}`, { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: new RegExp(KANAL.split('/')[1].replace(/^helpdesk-/, '')) }).click({ timeout: 20000 });
  const kutu = page.locator('.cs-kutu');
  return {
    page, kutu,
    metin: () => kutu.inputValue(),
    gonder: () => page.getByRole('button', { name: 'Gönder' }).click(),
    mesajlar: page.locator('.cs-mesaj'),
  };
}

/** Raven'in kendi sayfasını açar. */
async function ravenAc(context) {
  const giris = await context.request.post(`${SOHBET}/api/method/login`, { form: { usr: process.env.SOHBET_KISI, pwd: process.env.SOHBET_PAROLA } });
  if (!giris.ok()) throw new Error(`Raven girişi ${giris.status()}`);
  const page = await context.newPage();
  await page.goto(`${SOHBET}/raven/${KANAL}`, { waitUntil: 'domcontentloaded' });
  const kutu = page.locator('[data-raven-editor] .ProseMirror').first();
  await kutu.waitFor({ timeout: 30000 });
  // Raven dar ekranda Enter ile alt satıra geçer. Mesajı kutunun son düğmesi gönderir.
  const dar = page.viewportSize().width < 768;
  const gonder = () => (dar ? page.locator('[data-raven-editor]').first().locator('xpath=../..').locator('button[data-variant="solid"]').last().click() : page.keyboard.press('Enter'));
  return { page, kutu, metin: () => kutu.innerText(), gonder, mesajlar: page.locator('body') };
}

async function dene(yer, ac, genislik, yukseklik, { tema = 'light', dokunma = false } = {}) {
  const ad = `${yer} ${genislik}${tema === 'dark' ? ' koyu' : ''}`;
  const context = await browser.newContext({
    viewport: { width: genislik, height: yukseklik }, locale: 'tr-TR', colorScheme: tema, hasTouch: dokunma, reducedMotion: 'no-preference',
  });
  const hatalar = [];
  const { page, kutu, metin, gonder, mesajlar } = await ac(context);
  page.on('pageerror', (e) => hatalar.push(String(e).slice(0, 160)));
  const kok = page.locator('.urun-secimi[data-acik="evet"]');
  const satirlar = kok.locator('.us-satir');
  const aramaBitti = () => bekle(kok.locator('.us-liste[aria-busy="false"] .us-satir').first().waitFor({ timeout: 8000 }));
  const acikMi = () => bekle(kok.waitFor({ timeout: 8000 }));
  const temizle = async () => { await kutu.press('ControlOrMeta+a'); await kutu.press('Backspace'); };
  const resim = async (konu) => { if (RESIM) await page.screenshot({ path: `${RESIM}/${yer}-${konu}-${motorAdi}-${genislik}${tema === 'dark' ? '-koyu' : ''}.png` }); };

  await kutu.click();
  await kutu.pressSequentially('/');
  adim(`${ad}: “/” komut satırını açtı`, (await acikMi()) && (await bekle(satirlar.first().waitFor())) && (await satirlar.count()) === 1 && (await satirlar.first().textContent()).includes('/ürün'));
  await resim('komut');
  await kutu.press('Enter');
  adim(`${ad}: komut seçilince “/ürün ” yazıldı ve mesaj gitmedi`, /^\/ürün\s$/.test((await metin()).replace(/\n$/, '')), JSON.stringify(await metin()));
  adim(`${ad}: arama metni boşken son ürünler geldi`, await bekle(satirlar.nth(1).waitFor({ timeout: 8000 })));

  await kutu.pressSequentially('kalem');
  await page.waitForTimeout(100);
  await aramaBitti();
  adim(`${ad}: vitrin ilanı bulundu`, await bekle(kok.getByRole('option', { name: /Tükenmez Kalem.*Vitrin ürünü/s }).waitFor({ timeout: 8000 })));
  adim(`${ad}: stok ürünü bulundu`, await bekle(kok.getByRole('option', { name: /Kurşun Kalem HB.*Stok ürünü/s }).waitFor({ timeout: 8000 })));
  await page.waitForTimeout(250);
  await resim('liste');

  const olcu = await kok.evaluate((k) => {
    const yuzey = k.querySelector('.us-yuzey').getBoundingClientRect();
    const yazilar = [...k.querySelectorAll('.us-ad, .us-bilgiler, .us-durum')];
    return {
      yazi: Math.min(...yazilar.map((e) => parseFloat(getComputedStyle(e).fontSize))),
      hedef: Math.min(...[...k.querySelectorAll('.us-satir')].map((e) => e.getBoundingClientRect().height)),
      icinde: yuzey.top >= 0 && yuzey.left >= 0 && yuzey.right <= innerWidth && yuzey.bottom <= innerHeight,
      tasma: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      egri: getComputedStyle(k.querySelector('.us-yuzey')).transitionTimingFunction,
    };
  });
  adim(`${ad}: yazı en az 14, hedef en az 44 piksel`, olcu.yazi >= 14 && olcu.hedef >= 44, `${olcu.yazi}px, ${olcu.hedef}px`);
  adim(`${ad}: liste ekranın içinde ve sayfa taşmıyor`, olcu.icinde && olcu.tasma <= 1, JSON.stringify(olcu));
  adim(`${ad}: hareket ortak eğriyi kullanıyor`, olcu.egri.split(/,\s*(?=cubic)/).every((e) => e === 'cubic-bezier(0.65, 0, 0.35, 1)'), olcu.egri);

  const aria = () => kutu.evaluate((e) => ({ rol: e.getAttribute('role'), acik: e.getAttribute('aria-expanded'), etkin: e.getAttribute('aria-activedescendant'), secili: document.querySelector('.us-satir[aria-selected="true"]')?.id }));
  const ilk = await aria();
  await kutu.press('ArrowDown');
  const sonra = await aria();
  adim(`${ad}: ekran okuyucu etkin satırı izliyor`, ilk.rol === 'combobox' && ilk.acik === 'true' && ilk.etkin === ilk.secili && sonra.etkin === sonra.secili && sonra.etkin !== ilk.etkin);
  await kutu.press('ArrowUp');
  await kutu.press('ArrowUp');
  adim(`${ad}: yukarı ok listenin sonuna geçti`, (await aria()).etkin === (await satirlar.last().getAttribute('id')));

  await kutu.press('Escape');
  adim(`${ad}: Escape listeyi kapattı, yazı kaldı`, (await kok.count()) === 0 && (await metin()).includes('/ürün kalem') && (await kutu.getAttribute('aria-expanded')) === null);
  adim(`${ad}: kapanan liste görünmez oldu`, await bekle(page.locator('.us-yuzey').first().waitFor({ state: 'hidden', timeout: 2000 })));
  await temizle();

  // Düz yazı listeyi açmaz.
  await kutu.pressSequentially('a/b https://ornek.test/kalem 5 / 3');
  await page.waitForTimeout(500);
  adim(`${ad}: adres ve “a/b” listeyi açmadı`, (await kok.count()) === 0);
  await temizle();

  // Ürün 1: klavyeyle seçim. Ürün 2: fareyle ya da dokunarak seçim.
  const damga = String(Date.now()).slice(-7);
  await kutu.pressSequentially(`Deneme ${damga} /LST-`);
  await kok.getByRole('option', { name: /Tükenmez/ }).waitFor({ timeout: 8000 }).catch(() => {});
  await kutu.press('ArrowDown');
  while (!(await page.locator('.us-satir[aria-selected="true"]').innerText()).includes('Tükenmez')) await kutu.press('ArrowDown');
  await kutu.press(genislik === 375 ? 'Tab' : 'Enter');
  const birinci = await metin();
  adim(`${ad}: klavyeyle seçilen ürün adı ve koduyla yazıldı`, /Tükenmez Kalem.*\(LST-[0-9A-F]+\)/s.test(birinci) && !birinci.includes('/LST-'), birinci.slice(0, 60));
  await kutu.pressSequentially('ve /urun kursun');
  const kursun = kok.getByRole('option', { name: /Kurşun Kalem HB/ });
  await kursun.waitFor({ timeout: 8000 }).catch(() => {});
  if (dokunma) await kursun.tap(); else await kursun.click();
  adim(`${ad}: ${dokunma ? 'dokununca' : 'tıklayınca'} ürün yazıldı ve odak kutuda kaldı`, (await metin()).includes('Kurşun Kalem HB (KLM-001)') && (await kutu.evaluate((e) => e === document.activeElement || e.contains(document.activeElement))));
  await gonder();
  const giden = mesajlar.locator('a', { hasText: 'Kurşun Kalem HB (KLM-001)' });
  await bekle(page.getByText(`Deneme ${damga}`).first().waitFor({ timeout: 10000 }));
  adim(`${ad}: mesaj gitti ve kutu boşaldı`, await bekle(page.waitForFunction((e) => !(e.value ?? e.innerText).trim(), await kutu.elementHandle(), { timeout: 8000 })));
  const baglantilar = await page.evaluate((d) => {
    const govde = [...document.querySelectorAll('.cs-mesaj-govde, p, .ProseMirror, div')].filter((e) => e.textContent.includes(`Deneme ${d}`)).pop();
    return [...(govde?.closest('.cs-mesaj-govde, .ProseMirror, .tiptap') || govde || document).querySelectorAll('a')].map((a) => a.href);
  }, damga);
  adim(`${ad}: gönderilen mesajda iki ürün bağlantısı var`, (await giden.count()) > 0 && baglantilar.some((h) => h.includes('/urun/kirmizi-tukenmez')) && baglantilar.some((h) => h.endsWith('/item/KLM-001')), baglantilar.map((h) => h.slice(-40)).join(' '));
  await resim('gonderildi');

  // Arama çalışmazsa kişi kısa bir cümle görür.
  await page.route(UC, async (yol) => {
    const { text } = JSON.parse(yol.request().postData() || '{}');
    if (text === undefined) return yol.continue();
    if (text === 'yavas') await new Promise((r) => setTimeout(r, 1200));
    const urun = { kind: 'item', code: '', title: `Sonuç ${text}`, price: '', stock: '', image: '', link: 'https://ornek.test/x', site: 'thoptan.com' };
    const message = text === 'hata' ? { available: true, products: [], error: 'unavailable' } : { available: true, products: text === 'yok' ? [] : [urun] };
    return yol.fulfill({ json: { message }, headers: { 'Access-Control-Allow-Origin': PANEL } });
  });
  await kutu.click();
  await kutu.pressSequentially('/ürün hata');
  adim(`${ad}: arama çalışmazsa cümle göründü`, await bekle(kok.getByText('Ürünler şu anda aranamıyor.').first().waitFor({ timeout: 8000 })));
  await temizle();
  await kutu.pressSequentially('/ürün yok');
  adim(`${ad}: ürün yoksa cümle göründü`, await bekle(kok.getByText('Ürün bulunamadı.').first().waitFor({ timeout: 8000 })));
  await kutu.press('Enter');
  adim(`${ad}: liste açıkken Enter mesajı göndermedi`, (await metin()).includes('/ürün yok') && (await kok.count()) === 0);
  await temizle();
  await kutu.pressSequentially('/ürün yavas');
  await page.waitForTimeout(500);
  await kutu.press('Enter');
  adim(`${ad}: arama sürerken Enter mesajı göndermedi`, (await metin()).includes('/ürün yavas'));
  await temizle();
  await kutu.pressSequentially('/ürün yeni');
  await kok.getByRole('option', { name: /Sonuç yeni/ }).waitFor({ timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(1200);
  adim(`${ad}: ürünün sitesi satırda yazıyor`, (await satirlar.allInnerTexts()).join().includes('thoptan.com'));
  adim(`${ad}: geciken eski yanıt listeye yazılmadı`, (await satirlar.allInnerTexts()).join().includes('Sonuç yeni') && !(await satirlar.allInnerTexts()).join().includes('yavas'));
  await temizle();
  adim(`${ad}: “/” silinince liste kapandı`, (await kok.count()) === 0);
  adim(`${ad}: sayfada hata yok`, hatalar.length === 0, hatalar.join(' ; '));
  await context.close();
}

/** İmleç oynayınca ve liste kapanınca kişinin yazısı korunur. */
async function imlecDene(yer, ac) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'tr-TR' });
  const giden = [];
  await context.route(UC, async (yol) => {
    const { text } = JSON.parse(yol.request().postData() || '{}');
    if (text === 'yavas') await new Promise((r) => setTimeout(r, 1200));
    const ayri = ['ilk', 'son'].includes(text);
    const urun = { kind: 'item', code: 'Kalem', title: 'Kalem', price: ayri ? text : '', stock: '', image: '', link: `https://ornek.test/kalem${ayri ? `-${text}` : ''}` };
    const sonuc = text === 'hata' ? { products: [], error: 'unavailable' } : { products: text === 'adet' ? [urun, { ...urun, price: '2 ₺' }] : [urun] };
    return yol.fulfill({ json: { message: { available: true, ...(text === undefined ? {} : sonuc) } }, headers: { 'Access-Control-Allow-Origin': PANEL } });
  });
  const { page, kutu, metin, gonder } = await ac(context);
  page.on('request', (r) => { if (r.method() === 'POST' && /Kalem|ürün|TL \/|yavas/.test(r.postData() || '') && !r.url().includes('products.search')) giden.push(r.postData()); });
  const kok = page.locator('.urun-secimi[data-acik="evet"]');
  const satir = kok.locator('.us-liste[aria-busy="false"] .us-satir');
  const acildi = () => bekle(satir.first().waitFor({ timeout: 8000 }));
  const kapali = async () => { await page.waitForTimeout(300); return (await kok.count()) === 0; };
  const temizle = async () => { await kutu.press('ControlOrMeta+a'); await kutu.press('Backspace'); };
  const git = async (n) => { for (let i = 0; i < n; i += 1) await kutu.press('ArrowLeft'); };

  await kutu.click();
  await kutu.pressSequentially('uzun bir mesaj');
  await git(14);
  await kutu.pressSequentially('/kalem ');
  await kutu.press('ArrowLeft');
  adim(`${yer}: imleç “/kalem” sonuna dönünce liste açıldı`, await acildi());
  await git(3);
  await page.waitForTimeout(500);
  await kutu.evaluate((e) => { if ('value' in e) e.setSelectionRange(e.value.length, e.value.length); else getSelection().selectAllChildren(e), getSelection().collapseToEnd(); });
  adim(`${yer}: imleç başka yere gidince liste kapandı ve yazı kaldı`, (await kapali()) && (await metin()).includes('/kalem uzun bir mesaj'), await metin());
  await temizle();

  const kaldiMi = async () => giden.length === 0 && /^Kalem\s$/.test((await metin()).replace(/\n$/, ''));
  for (const tuslar of ['ControlOrMeta+Shift+Enter', 'ControlOrMeta+Enter']) {
    await temizle();
    await kutu.pressSequentially('/ürün kalem');
    await acildi();
    await kutu.press(tuslar);
    adim(`${yer}: ${tuslar} listeden seçti, mesaj gitmedi`, await kaldiMi(), await metin());
  }
  await kutu.pressSequentially('ve Kalemlik');
  await gonder();
  await bekle(page.waitForFunction((e) => !(e.value ?? e.innerText).trim(), await kutu.elementHandle(), { timeout: 8000 }));
  adim(`${yer}: bağlantı yalnız eklenen ada kondu`, giden.length === 1 && (giden[0].match(/ornek\.test\/kalem/g) || []).length === 1, String(giden[0]).slice(0, 200));

  await kutu.pressSequentially('/ürün kalem');
  await acildi();
  await kutu.press('Escape');
  await gonder();
  await bekle(page.waitForFunction((e) => !(e.value ?? e.innerText).trim(), await kutu.elementHandle(), { timeout: 8000 }));
  await kutu.pressSequentially('/ürün defter');
  adim(`${yer}: Escape ve gönderimden sonra liste yeniden açıldı`, await acildi());
  await temizle();

  // Kişi “/ürün” yazmadıysa yazısı düz metin olabilir. Liste görünür ama tuşlar kişinindir.
  const secili = () => page.locator('.us-satir[aria-selected="true"]').count();
  const bosaldi = async () => bekle(page.waitForFunction((e) => !(e.value ?? e.innerText).trim(), await kutu.elementHandle(), { timeout: 8000 }));
  for (const yazi of ['100 TL /adet', '5 TL /kg']) {
    giden.length = 0;
    await kutu.pressSequentially(yazi);
    const gorundu = await acildi();
    const isaretsiz = (await secili()) === 0 && (await kutu.getAttribute('aria-activedescendant')) === null;
    await satir.first().hover();
    const fareyleDe = (await secili()) === 0;
    await kutu.press('Enter');
    adim(`${yer}: “${yazi}” Enter ile düz yazı olarak gitti`, gorundu && isaretsiz && fareyleDe && (await bosaldi()) && giden.length === 1 && giden[0].includes(yazi) && !giden[0].includes('ornek.test'), JSON.stringify({ gorundu, isaretsiz, fareyleDe, giden }));
    adim(`${yer}: gönderimden sonra liste kapandı`, await kapali());
  }
  await kutu.pressSequentially('2 /adet');
  await acildi();
  await kutu.press('ArrowUp');
  adim(`${yer}: yukarı ok ilk basışta son satıra geçti`, (await satir.last().getAttribute('aria-selected')) === 'true');
  await kutu.press('Enter');
  adim(`${yer}: okla seçilen satır Enter ile yazıldı`, /^2 Kalem\s$/.test((await metin()).replace(/\n$/, '')), await metin());
  await temizle();
  await kutu.pressSequentially('2 /adet');
  await acildi();
  await kutu.press('Tab');
  adim(`${yer}: Tab ürünü seçmedi ve odağı taşıdı`, (await kapali()) && (await metin()).includes('2 /adet'));
  await kutu.click();
  await temizle();

  // Arama sürerken ya da çalışmazken kısa yol hiçbir kutu göstermez.
  await kutu.pressSequentially('5 /hata');
  await page.waitForTimeout(700);
  adim(`${yer}: kısa yolda arama hatası kutu açmadı`, (await kok.count()) === 0);
  await temizle();
  await kutu.pressSequentially('5 /yavas');
  await page.waitForTimeout(500);
  adim(`${yer}: kısa yolda “Aranıyor” kutusu açılmadı`, (await kok.count()) === 0);
  giden.length = 0;
  await kutu.press('Enter');
  adim(`${yer}: kısa yolda arama sürerken mesaj gitti`, (await bosaldi()) && giden.length === 1);
  await page.waitForTimeout(1200);
  adim(`${yer}: gönderimden sonra gelen yanıt liste açmadı`, (await kok.count()) === 0);

  if (yer === 'modul') {
    // Safari, Japonca ve Çince girişi bitiren Enter tuşunu 229 koduyla bildirir.
    giden.length = 0;
    await kutu.pressSequentially('yazı');
    await kutu.evaluate((e) => {
      const olay = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true });
      Object.defineProperty(olay, 'keyCode', { value: 229 });
      e.dispatchEvent(olay);
    });
    await page.waitForTimeout(300);
    adim(`${yer}: harf seçimini bitiren Enter mesajı göndermedi`, (await metin()) === 'yazı');
    await temizle();
    // Aynı adlı iki ürün kendi bağlantısıyla gider.
    for (const sira of ['ilk', 'son']) {
      await kutu.pressSequentially(`/ürün ${sira}`);
      await bekle(kok.getByRole('option', { name: new RegExp(`Kalem.*${sira}`, 's') }).waitFor({ timeout: 8000 }));
      await kutu.press('Enter');
    }
    adim(`${yer}: aynı ad iki kez yazıldı`, (await metin()) === 'Kalem Kalem ', await metin());
    const [istek] = await Promise.all([page.waitForRequest('**/raven.api.raven_message.send_message', { timeout: 8000 }), gonder()]);
    adim(`${yer}: aynı adlı iki ürün kendi bağlantısıyla gitti`, /kalem-ilk.*kalem-son/s.test(istek.postData()), istek.postData());
  }
  await context.close();
}

/** Ürünü olmayan kanalda ve tanınmayan sayfada “/” düz yazıdır. */
async function bagsizDene(yer, ac) {
  for (const durum of yer === 'raven' ? ['kaynak yok', 'düzenleyici tanınmıyor'] : ['kaynak yok']) {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: 'reduce' });
    if (durum === 'kaynak yok') {
      await context.route(UC, (yol) => yol.fulfill({ json: { message: { available: false } }, headers: { 'Access-Control-Allow-Origin': PANEL } }));
    } else {
      // Raven'in yeni bir sürümü düzenleyiciyi başka yerde tutabilir.
      await context.addInitScript(() => Object.defineProperty(HTMLElement.prototype, 'editor', { get: () => undefined, set() {}, configurable: true }));
    }
    const { page, kutu, metin, gonder } = await ac(context);
    const hatalar = [];
    page.on('pageerror', (e) => hatalar.push(String(e)));
    await kutu.click();
    await kutu.pressSequentially('/ürün kalem');
    await page.waitForTimeout(600);
    adim(`${yer}, ${durum}: liste açılmadı`, (await page.locator('.urun-secimi[data-acik="evet"]').count()) === 0 && (await metin()).includes('/ürün kalem'));
    await gonder();
    adim(`${yer}, ${durum}: mesaj düz yazı olarak gitti`, await bekle(page.waitForFunction((e) => !(e.value ?? e.innerText).trim(), await kutu.elementHandle(), { timeout: 8000 })));
    adim(`${yer}, ${durum}: sayfada hata yok`, hatalar.length === 0, hatalar.join(' ; '));
    if (durum === 'kaynak yok') {
      adim(`${yer}: azaltılmış harekette geçiş yok`, (await page.locator('.us-yuzey').first().evaluate((e) => getComputedStyle(e).transitionProperty)) === 'none');
    }
    await context.close();
  }
}

const isler = [
  ['modul', modulAc, 320, 640, { dokunma: true }],
  ['modul', modulAc, 375, 760, { tema: 'dark', dokunma: true }],
  ['modul', modulAc, 1280, 800],
  ['modul', modulAc, 360, 740, { dokunma: true }],
  ['modul', modulAc, 390, 844, { dokunma: true }],
  ['modul', modulAc, 740, 360, { dokunma: true }], // yatay telefon
  ['modul', modulAc, 768, 1024, { dokunma: true }], // tablet
  ['raven', ravenAc, 320, 640, { dokunma: true }],
  ['raven', ravenAc, 375, 760, { tema: 'dark', dokunma: true }],
  ['raven', ravenAc, 1280, 800],
  ['raven', ravenAc, 360, 740, { dokunma: true }],
  ['raven', ravenAc, 390, 844, { dokunma: true }],
  ['raven', ravenAc, 740, 360, { dokunma: true }],
  ['raven', ravenAc, 768, 1024, { dokunma: true }],
].filter(([yer, , en]) => !process.env.YALNIZ || process.env.YALNIZ === `${yer}-${en}`);
const bagsizlar = [['modul', modulAc], ['raven', ravenAc]].filter(() => !process.env.YALNIZ || process.env.YALNIZ === 'bagsiz');
await Promise.all([
  ...isler.map(([yer, ac, ...ayar]) => dene(yer, ac, ...ayar).catch((e) => adim(`${yer} ${ayar[0]}: denetim bitti`, false, String(e).slice(0, 300)))),
  ...bagsizlar.map(([yer, ac]) => imlecDene(yer, ac).catch((e) => adim(`${yer}, imleç: denetim bitti`, false, String(e).slice(0, 300)))),
  ...bagsizlar.map(([yer, ac]) => bagsizDene(yer, ac).catch((e) => adim(`${yer}, bağsız: denetim bitti`, false, String(e).slice(0, 300)))),
]);
await browser.close();
console.log(`SONUC ${motorAdi}: ${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
