// Takım adlarının (“@devs”) Raven sayfasındaki denetimi. İzole tarayıcıda çalışır.
// Çalıştırma: node scripts/takim-denetimi.mjs [chromium|webkit]
//
// Raven yükselince beklenen parçalar kaybolabilir. O zaman “takım Raven'in listesinde çıktı” adımı kalır.
//
// Ortam değişkenleri:
//   SOHBET_ADRESI, SOHBET_PAROLA   deneme sitesi ve deneme kişilerinin parolası
//   GONDEREN, UYE                  kanaldaki iki kişi. Yalnız UYE takımdadır.
//   KANAL, TAKIM, TAKMA_AD         örnek: Departmanlar/departmanlar-dev, devs, dev
//   YALNIZ                         yazılırsa tek bölüm denenir. Örnek: 320, düzenleme, bağsız
//   DOSYA_KOKU                     yazılırsa betikler sunucudan değil bu klasörden gelir (cronbi_chat/public)
//   RESIM_KLASORU                  yazılırsa ekran görüntüleri buraya kaydedilir
import { createRequire } from 'node:module';
import { join } from 'node:path';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motorAdi = process.argv[2] === 'webkit' ? 'webkit' : 'chromium';
const {
  SOHBET_ADRESI: SOHBET = 'http://chat.localhost:8520', KANAL = 'Departmanlar/departmanlar-dev', TAKIM = 'devs', TAKMA_AD = 'dev',
  SOHBET_PAROLA, GONDEREN, UYE, YALNIZ, DOSYA_KOKU, RESIM_KLASORU: RESIM,
} = process.env;
const AD = 'span[data-type="teamMention"]';
const EGRI = 'cubic-bezier(0.65, 0, 0.35, 1)';
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${!ok && not ? ' | ' + not : ''}`); };
const bekle = (is) => is.then(() => true, () => false);
const gorunur = (yer, timeout = 8000) => bekle(yer.waitFor({ timeout }));

const tarayici = await (motorAdi === 'webkit' ? webkit : chromium).launch();
console.log('tarayici', motorAdi, tarayici.version());

async function oturum(kisi) {
  const context = await tarayici.newContext();
  const giris = await context.request.post(`${SOHBET}/api/method/login`, { form: { usr: kisi, pwd: SOHBET_PAROLA } });
  if (!giris.ok()) throw new Error(`giriş ${giris.status()}`);
  // İlk kez giren kişiye Raven profil adımını gösterir. Adım mesaj kutusunun üstünü örter.
  const page = await context.newPage();
  await page.goto(`${SOHBET}/raven/${KANAL}`, { waitUntil: 'domcontentloaded' });
  await page.locator('[data-raven-editor] .ProseMirror').first().waitFor({ state: 'attached', timeout: 60000 });
  const kurulum = page.locator('#setup-title');
  if (await gorunur(kurulum, 3000)) {
    await page.locator('form button[type="submit"]').click();
    await kurulum.waitFor({ state: 'detached', timeout: 20000 });
  }
  const durum = await context.storageState();
  await context.close();
  return durum;
}
const oturumlar = { gonderen: await oturum(GONDEREN), uye: await oturum(UYE) };

async function ac(kim, { en = 1280, boy = 800, tema = 'light', dokunma = false, once, ...ayar } = {}) {
  const context = await tarayici.newContext({
    storageState: oturumlar[kim], viewport: { width: en, height: boy }, locale: 'tr-TR', colorScheme: tema, hasTouch: dokunma, ...ayar,
  });
  await context.addInitScript(() => localStorage.setItem('cronbi-bildirim-sonra', String(Date.now())));
  if (once) await context.addInitScript(once);
  if (DOSYA_KOKU) {
    await context.route('**/assets/cronbi_chat/**', (yol) => yol.fulfill({ path: join(DOSYA_KOKU, new URL(yol.request().url()).pathname.split('/cronbi_chat/')[1]) }));
  }
  const page = await context.newPage();
  const hatalar = [], gidenler = [];
  page.on('pageerror', (e) => hatalar.push(String(e).slice(0, 200)));
  page.on('console', (m) => { if (m.type() === 'error' && /takim|teams\.of_channel/.test(m.text() + m.location().url)) hatalar.push(m.text().slice(0, 200)); });
  page.on('request', (r) => { if (/send_message/.test(r.url())) gidenler.push(r.postData()); });
  const bilgi = page.waitForResponse((y) => y.url().includes('teams.of_channel') && y.request().postData().includes(KANAL.split('/')[1]), { timeout: 30000 }).catch(() => null);
  await page.goto(`${SOHBET}/raven/${KANAL}`, { waitUntil: 'domcontentloaded' });
  const kutu = page.locator('[data-raven-editor] .ProseMirror').first();
  await kutu.waitFor({ timeout: 45000 });
  const dugme = page.locator('[data-raven-editor]').first().locator('xpath=../..').locator('button[data-variant="solid"]').last();
  return {
    context, page, kutu, hatalar, gidenler, bilgi,
    metin: async () => (await kutu.innerText()).replace(/\n$/, ''),
    // Raven dar ekranda Enter ile alt satıra geçer. Orada mesajı düğme gönderir.
    gonder: () => (en < 768 ? dugme.click() : kutu.press('Enter')),
    temizle: async () => { await kutu.press('ControlOrMeta+a'); await kutu.press('Backspace'); },
    resim: async (konu) => { if (RESIM) await page.screenshot({ path: join(RESIM, `${konu}-${motorAdi}-${en}${tema === 'dark' ? '-koyu' : ''}.png`) }); },
  };
}

/** Yazının zeminle karşıtlığı. En az 4,5 olmalı. */
const karsitlik = (yer) => yer.evaluate((e) => {
  const tuval = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const isik = (renk) => {
    tuval.clearRect(0, 0, 1, 1); tuval.fillStyle = renk; tuval.fillRect(0, 0, 1, 1);
    const [r, g, b] = [...tuval.getImageData(0, 0, 1, 1).data].map((n) => { const x = n / 255; return x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const stil = getComputedStyle(e);
  const [a, b] = [isik(stil.color), isik(stil.backgroundColor)].sort((x, y) => y - x);
  return (a + 0.05) / (b + 0.05);
});
const tasma = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const icinde = (yer) => yer.evaluate((e) => { const k = e.getBoundingClientRect(); return k.width > 0 && k.top >= 0 && k.left >= 0 && k.right <= innerWidth && k.bottom <= innerHeight; });

async function ekran(en, boy, ayar = {}) {
  const ad = `${en}${ayar.tema === 'dark' ? ' koyu' : ''}`;
  const damga = `Deneme ${motorAdi}${en}-${String(Date.now()).slice(-6)}`;
  const g = await ac('gonderen', { en, boy, ...ayar });
  const { page, kutu, metin } = g;
  const liste = page.getByRole('listbox', { name: 'Kişiler ve takımlar' });
  const takim = liste.getByRole('option', { name: new RegExp(`^${TAKIM}, takım, \\d+ kişi$`) });

  // --- Öneri listesi
  await kutu.click();
  await g.bilgi;
  await page.waitForTimeout(200);
  await kutu.pressSequentially('@');
  adim(`${ad}: takım Raven'in listesinde çıktı`, await gorunur(takim));
  adim(`${ad}: kişiler de listede ve ikinci liste yok`, (await liste.getByRole('option').count()) > 3 && (await page.locator('[data-raven-editor] > .absolute.bottom-full').count()) === 1);
  const kisi = (await liste.getByRole('option').last().locator('> :last-child').innerText()).trim();
  await g.resim('liste');
  const olcu = await liste.evaluate((l) => ({
    hedef: Math.min(...[...l.children].map((e) => e.getBoundingClientRect().height)),
    yazi: Math.min(...[...l.querySelectorAll('[role=option] > :last-child')].map((e) => parseFloat(getComputedStyle(e).fontSize)), parseFloat(getComputedStyle(l.children[0], '::after').fontSize)),
  }));
  adim(`${ad}: satır en az 44, yazı en az 14 piksel`, olcu.hedef >= 44 && olcu.yazi >= 14, JSON.stringify(olcu));
  adim(`${ad}: liste ekranın içinde, sayfa taşmıyor`, (await icinde(liste)) && (await tasma(page)) <= 0);
  const aria = () => kutu.evaluate((e) => [e.getAttribute('role'), e.getAttribute('aria-expanded'), e.getAttribute('aria-activedescendant') === document.querySelector('[role=option][aria-selected=true]')?.id]);
  const ilk = await aria();
  await kutu.press('ArrowDown');
  await page.waitForTimeout(80);
  adim(`${ad}: ekran okuyucu işaretli satırı izliyor`, [ilk, await aria()].every((a) => a.join() === 'combobox,true,true') && (await takim.getAttribute('aria-selected')) === 'false', `${ilk} / ${await aria()}`);
  await kutu.press('Escape');
  adim(`${ad}: Escape listeyi kapattı, nitelikler geri geldi`, (await bekle(liste.waitFor({ state: 'detached', timeout: 3000 }))) && (await kutu.getAttribute('aria-expanded')) === null && (await kutu.getAttribute('role')) !== 'combobox');
  await g.temizle();

  // --- Seçme: takma ad, Enter, Tab, tıklama ya da dokunma
  for (const yol of ['Enter', 'Tab', ayar.dokunma ? 'dokunma' : 'tıklama']) {
    await kutu.pressSequentially(`@${TAKMA_AD.toUpperCase()}`);
    await gorunur(takim);
    if (yol === 'dokunma') await takim.tap(); else if (yol === 'tıklama') await takim.click(); else await kutu.press(yol);
    await page.waitForTimeout(80);
    adim(`${ad}: takma adla bulunan takım ${yol} ile yazıldı, mesaj gitmedi`, (await metin()).replace(/\s/g, ' ') === `@${TAKIM} ` && g.gidenler.length === 0 && (await kutu.locator('[data-type]').count()) === 0, JSON.stringify(await metin()));
    await g.temizle();
  }
  await kutu.pressSequentially(`@${kisi.split(' ')[0]}`);
  await gorunur(liste.getByRole('option', { name: new RegExp(kisi) }));
  await kutu.press('Enter');
  adim(`${ad}: kişi eskisi gibi eklendi`, await gorunur(kutu.locator('span[data-type="userMention"]')));
  await g.temizle();
  await kutu.pressSequentially(`a@${TAKMA_AD}`);
  await page.waitForTimeout(300);
  adim(`${ad}: e-posta listeyi açmadı`, (await liste.count()) === 0);
  await g.temizle();

  // --- Elle yazılan ad gönderince vurgulanır
  await kutu.pressSequentially(`${damga} @${TAKMA_AD} bakar mısınız`);
  await g.gonder();
  const satir = (p) => p.locator('[data-message-row]', { hasText: damga }).last();
  const adi = satir(page).locator(AD);
  await gorunur(satir(page).locator(`${AD}[aria-label]`));
  adim(`${ad}: gönderen vurguyu yenilemeden gördü`, (await gorunur(adi)) && (await adi.evaluate((e) => getComputedStyle(e).fontWeight)) === '600');
  adim(`${ad}: takımda olmayana “sizi kapsıyor” denmedi`, (await adi.getAttribute('data-takim-benim')) === null && !(await adi.getAttribute('aria-label')).includes('siz'));
  adim(`${ad}: konsolda ve sayfada hata yok`, g.hatalar.length === 0, g.hatalar.join(' ; '));
  await g.context.close();

  // --- Üyenin ekranı
  const u = await ac('uye', { en, boy, ...ayar });
  const benim = satir(u.page).locator(AD);
  const kapsar = await bekle(u.page.waitForFunction(([s, d]) => [...document.querySelectorAll(`[data-message-row] ${s}[data-takim-benim][role=button]`)].some((e) => e.closest('[data-message-row]').textContent.includes(d)), [AD, damga], { timeout: 20000 }));
  const stil = kapsar && await benim.evaluate((e) => ({ yazi: getComputedStyle(e, '::after').content, ad: e.getAttribute('aria-label'), boyut: parseFloat(getComputedStyle(e).fontSize) }));
  adim(`${ad}: üye kendisini kapsadığını görüyor ve duyuyor`, kapsar && stil.yazi.includes('siz de') && /^@\S+ \(siz de\), takım$/.test(stil.ad), JSON.stringify(stil));
  if (!kapsar) { await u.context.close(); return; }
  const oran = await karsitlik(benim);
  adim(`${ad}: vurgunun yazısı okunuyor`, oran >= 4.5 && stil.boyut >= 14, `${oran.toFixed(2)}, ${stil.boyut}px`);
  await u.resim('uye');

  // Sayfa açılırken sohbet en alta kayar. Kayma açık kutuyu kapatır, bu yüzden önce durması beklenir.
  for (let once = -1, simdi = 0; Math.abs(once - simdi) > 0.5; await u.page.waitForTimeout(400)) { once = simdi; simdi = (await benim.boundingBox())?.y ?? 0; }
  const kart = u.page.locator('.takim-kutu');
  const kartAcik = u.page.locator('.takim-kutu[data-acik]');
  const kapandi = () => bekle(kart.waitFor({ state: 'hidden', timeout: 3000 }));
  if (ayar.dokunma) {
    const hedef = await benim.evaluate((e) => { const s = getComputedStyle(e, '::before'); return Math.min(parseFloat(s.width), parseFloat(s.height)); });
    adim(`${ad}: dokunma alanı en az 44 piksel`, hedef >= 44, `${hedef}`);
    await benim.tap();
  } else {
    await benim.hover();
  }
  adim(`${ad}: adlar ${ayar.dokunma ? 'dokununca' : 'üstüne gelince'} açıldı`, (await gorunur(kartAcik)) && (await kart.locator('li').count()) > 1);
  await u.page.waitForTimeout(250);
  const boylar = await kart.evaluate((k) => Math.min(...[...k.querySelectorAll('p, li')].map((e) => parseFloat(getComputedStyle(e).fontSize))));
  adim(`${ad}: kutu ekranın içinde, yazı en az 14 piksel`, (await icinde(kart)) && boylar >= 14 && (await tasma(u.page)) <= 0);
  adim(`${ad}: hareket ortak eğriyi kullanıyor`, (await kart.evaluate((k) => getComputedStyle(k).transitionTimingFunction)).split(/,\s*(?=cubic)/).every((e) => e === EGRI));
  await u.resim('kutu');
  if (ayar.dokunma) {
    const okunan = await u.page.locator('.takim-duyuru[role=status]').textContent();
    adim(`${ad}: ekran okuyucuya bütün adlar yazıldı`, (await kart.locator('li').allTextContents()).every((kisi) => okunan.includes(kisi)), okunan);
    await benim.tap();
    adim(`${ad}: ikinci dokunuş kutuyu kapattı`, await kapandi());
    {
      const olay = (tur) => benim.evaluate((e, [ad, Tur]) => {
        const k = e.getBoundingClientRect();
        e.dispatchEvent(new window[Tur](ad, { bubbles: true, cancelable: true, pointerId: 7, pointerType: 'touch', isPrimary: true, clientX: k.x + 9, clientY: k.y + 9 }));
      }, [tur, tur === 'click' ? 'MouseEvent' : 'PointerEvent']);
      await olay('pointerdown');
      await u.page.waitForTimeout(900);
      await olay('pointerup');
      await olay('click');
      const menu = u.page.getByRole(en < 768 ? 'dialog' : 'menu').first();
      const eylemler = await gorunur(menu, 3000);
      const kutular = await kartAcik.count();
      // Uzun basış Raven'indir: mesajın eylemlerini açar, takım kutusunu açmaz.
      adim(`${ad}: uzun basış mesajın eylemlerini açtı, kutu açılmadı`, eylemler && kutular === 0, JSON.stringify({ eylemler, kutular }));
      await u.resim('uzun-basis');
      await u.page.keyboard.press('Escape');
      await bekle(menu.waitFor({ state: 'detached', timeout: 5000 }));
    }
  } else {
    await kart.hover();
    await u.page.waitForTimeout(300);
    adim(`${ad}: fare kutunun üstündeyken kutu açık kaldı`, (await kartAcik.count()) === 1);
    await benim.click();
    await kart.locator('li').first().click();
    adim(`${ad}: kutunun içine basınca kutu açık kaldı`, (await kartAcik.count()) === 1);
    await u.page.keyboard.press('Escape');
    adim(`${ad}: Escape kutuyu kapattı`, await kapandi());
    await u.page.waitForTimeout(400);
    adim(`${ad}: fare oynamadan başka kutu açılmadı`, (await kartAcik.count()) === 0);
    await u.kutu.hover();
    await benim.hover();
    await gorunur(kartAcik);
    await u.kutu.hover();
    adim(`${ad}: fare ayrılınca kutu kapandı`, await kapandi());
  }

  // --- Klavye
  await benim.focus();
  const cizgi = () => benim.evaluate((e) => { const s = getComputedStyle(e); return `${s.textDecorationLine} ${s.outlineStyle} ${s.boxShadow}`; });
  await u.page.evaluate(() => delete document.documentElement.dataset.takimKlavye);
  const kipsiz = await cizgi();
  await u.page.keyboard.press('Tab');
  await u.page.keyboard.press('Shift+Tab');
  adim(`${ad}: Shift+Tab ada geri döndü`, await benim.evaluate((e) => e === document.activeElement));
  await benim.focus();
  const kipli = await cizgi();
  adim(`${ad}: klavye odağı yalnız Tab kipinde, halkasız görünüyor`, kipsiz === 'none none none' && kipli === 'underline none none', `${kipsiz} / ${kipli}`);
  for (const tus of ['Enter', 'Space']) {
    await u.page.keyboard.press(tus);
    const acildi = await gorunur(kartAcik);
    const genis = await benim.getAttribute('aria-expanded');
    await u.page.keyboard.press('Escape');
    adim(`${ad}: ${tus} açtı, Escape kapattı, odak adda kaldı`, acildi && genis === 'true' && (await kapandi()) && (await benim.getAttribute('aria-expanded')) === 'false' && (await benim.evaluate((e) => e === document.activeElement)));
  }
  await u.page.keyboard.press('Enter');
  await gorunur(kartAcik);
  const kaydi = await benim.evaluate((e) => {
    let k = e.parentElement;
    while (k && !(k.scrollHeight > k.clientHeight && /auto|scroll/.test(getComputedStyle(k).overflowY))) k = k.parentElement;
    if (!k) return false;
    k.scrollTop = k.scrollTop ? 0 : 60;
    return true;
  });
  if (kaydi) adim(`${ad}: sohbet kayınca kutu kapandı`, await kapandi());
  else console.log(`ATLANDI | ${ad}: sohbet kayacak kadar uzun değil`);
  adim(`${ad}: üyenin ekranında hata yok`, u.hatalar.length === 0, u.hatalar.join(' ; '));
  await u.context.close();
}

/** Mesaj düzenlenince takım adı kalır. */
async function duzenleme() {
  const damga = `Düzenleme ${motorAdi}-${String(Date.now()).slice(-6)}`;
  const { context, page, kutu } = await ac('gonderen');
  await kutu.click();
  await kutu.pressSequentially(`${damga} @${TAKIM} ilk`);
  await kutu.press('Enter');
  const satir = page.locator('[data-message-row]', { hasText: damga }).last();
  await gorunur(satir.locator(AD));
  await page.waitForTimeout(500);
  await kutu.press('ArrowUp');
  const ic = page.locator('[data-message-row] [data-raven-editor] .ProseMirror');
  await gorunur(ic);
  await ic.click();
  await ic.press('ControlOrMeta+End');
  await ic.press('End');
  await ic.pressSequentially(' son');
  await ic.press('Enter');
  await bekle(ic.waitFor({ state: 'detached', timeout: 8000 }));
  adim('düzenleme: takım adı korundu', await gorunur(page.locator('[data-message-row]', { hasText: 'ilk son' }).filter({ hasText: damga }).locator(`${AD}[role=button]`)));
  await context.close();
}

/** Raven değişirse ya da sunucu yanıt vermezse kişi listesi eskisi gibi çalışır. */
async function bagsiz() {
  for (const durum of ['düzenleyici tanınmıyor', 'uç yanıt vermiyor']) {
    const g = await ac('gonderen', {
      reducedMotion: 'reduce',
      once: durum === 'uç yanıt vermiyor'
        ? () => { AbortSignal.timeout = () => AbortSignal.abort(); }
        : () => Object.defineProperty(HTMLElement.prototype, 'editor', { get: () => undefined, set() {}, configurable: true }),
    });
    await g.kutu.click();
    await g.kutu.pressSequentially('@');
    const satirlar = g.page.locator('[data-raven-editor] > .absolute.bottom-full button');
    adim(`bağsız, ${durum}: kişi listesi açıldı, takım yok`, (await gorunur(satirlar.nth(2))) && (await g.page.locator('[data-takim-bilgi]').count()) === 0);
    await g.kutu.press('Enter');
    adim(`bağsız, ${durum}: kişi seçildi`, await gorunur(g.kutu.locator('span[data-type="userMention"]')));
    adim(`bağsız, ${durum}: sayfa hatası yok, azaltılmış harekette geçiş yok`, g.hatalar.length === 0 && (await g.page.locator('.takim-kutu').evaluate((e) => getComputedStyle(e).transitionProperty)) === 'none', g.hatalar.join(' ; '));
    await g.temizle();
    await g.context.close();
  }
}

/** Yanıt geç gelse de ilk “@” takımı gösterir. */
async function yavas() {
  const g = await ac('gonderen', {
    once: () => {
      const asil = window.fetch;
      window.fetch = async (yer, ...kalan) => {
        if (String(yer).includes('teams.of_channel')) await new Promise((bitti) => { setTimeout(bitti, 1000); });
        return asil(yer, ...kalan);
      };
    },
  });
  await g.kutu.click();
  await g.kutu.pressSequentially('@');
  adim('yavaş bağlantı: ilk “@” takımı gösterdi', await gorunur(g.page.locator('[data-takim-bilgi]')));
  await g.temizle();
  await g.context.close();
}

/** Takım sayfa açıkken kurulursa ad yine tanınır. İlk yanıt takımsız verilir. */
async function yeniTakim() {
  const u = await ac('uye', {
    once: () => {
      const asil = window.fetch;
      let ilk = true;
      window.fetch = async (yer, ...kalan) => {
        if (!String(yer).includes('teams.of_channel') || !ilk) return asil(yer, ...kalan);
        ilk = false;
        return new Response(JSON.stringify({ message: { teams: [], mine: [] } }), { headers: { 'Content-Type': 'application/json' } });
      };
    },
  });
  adim('yeni takım: ad sayfa yenilenmeden tanındı', await gorunur(u.page.locator(`[data-message-row] ${AD}[data-takim-benim][role=button]`).last(), 15000));
  await u.context.close();
}

/** Zorunlu renk kipinde odağı yalnız çerçeve gösterir. */
async function zorunluRenk() {
  const u = await ac('uye', { forcedColors: 'active' });
  const ad = u.page.locator(`[data-message-row] ${AD}[role=button]`).last();
  await ad.waitFor({ timeout: 20000 });
  await u.page.keyboard.press('Tab');
  await ad.focus();
  const stil = await ad.evaluate((e) => { const s = getComputedStyle(e); return `${s.outlineStyle} ${s.outlineWidth} ${s.textDecorationLine}`; });
  adim('zorunlu renk: odağı yalnız çerçeve gösterdi', stil === 'solid 2px none', stil);
  await u.context.close();
}

/** Yazı iki kat büyüyünce liste ve kutu dar ekranda kalır. */
async function buyukYazi() {
  const ayar = { en: 320, boy: 640, dokunma: true, once: () => document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = '200%'; }) };
  const g = await ac('gonderen', ayar);
  await g.kutu.click();
  await g.kutu.pressSequentially('@');
  const liste = g.page.getByRole('listbox', { name: 'Kişiler ve takımlar' });
  await gorunur(liste);
  await g.page.waitForTimeout(200);
  adim('büyük yazı: liste ekranın içinde', await icinde(liste), JSON.stringify(await liste.boundingBox()));
  const adi = await liste.locator('[data-takim-bilgi] > :last-child').first().evaluate((e) => [e.clientWidth, e.scrollWidth]);
  adim('büyük yazı: takımın adı kesilmedi', adi[0] > 0 && adi[0] >= adi[1], adi.join('/'));
  await g.resim('buyuk-yazi-liste');
  await g.temizle();
  await g.context.close();
  const u = await ac('uye', ayar);
  const ad = u.page.locator(`[data-message-row] ${AD}[role=button]`).last();
  await ad.waitFor({ timeout: 20000 });
  await ad.tap();
  const kart = u.page.locator('.takim-kutu[data-acik]');
  adim('büyük yazı: kutu ekranın içinde', (await gorunur(kart)) && (await icinde(kart)), JSON.stringify(await kart.boundingBox().catch(() => null)));
  await u.page.waitForTimeout(250);
  await u.resim('buyuk-yazi-kutu');
  await u.context.close();
}

const isler = [
  ['320', () => ekran(320, 640, { dokunma: true })],
  ['360', () => ekran(360, 740, { dokunma: true })],
  ['375', () => ekran(375, 760, { tema: 'dark', dokunma: true })],
  ['390', () => ekran(390, 844, { dokunma: true })],
  ['844', () => ekran(844, 390, { dokunma: true })], // yatay telefon
  ['768', () => ekran(768, 1024, { dokunma: true })],
  ['1280', () => ekran(1280, 800)],
  ['1280 koyu', () => ekran(1280, 800, { tema: 'dark' })],
  ['düzenleme', duzenleme],
  ['bağsız', bagsiz],
  ['yavaş', yavas],
  ['yeni takım', yeniTakim],
  ['zorunlu renk', zorunluRenk],
  ['büyük yazı', buyukYazi],
].filter(([ad]) => !YALNIZ || YALNIZ === ad);
// Ekranlar sırayla denenir. Aynı kanala gelen yeni mesaj öteki ekranı kaydırır ve açık kutuyu kapatır.
for (const [ad, dene] of isler) await dene().catch((e) => adim(`${ad}: denetim bitti`, false, String(e).slice(0, 400)));
await tarayici.close();
console.log(`SONUC ${motorAdi}: ${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan || !gecen ? 1 : 0);
