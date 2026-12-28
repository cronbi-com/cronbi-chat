// Sohbet modülünün tarayıcı denetimi. İzole tarayıcıda çalışır.
// Çalıştırma: node frontend/testler/modul-denetimi.mjs [chromium|webkit]
// Önce yerel sohbet sitesi ve frontend/deneme/panel_vekili.py çalışıyor olmalı.
import { createRequire } from 'node:module';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motorAdi = process.argv[2] === 'webkit' ? 'webkit' : 'chromium';
const PANEL = process.env.PANEL_ADRESI || 'http://panel.localhost:8530';
// Sohbet sitesi başka porttaysa SOHBET_ADRESI o adresi gösterir.
const SOHBET = process.env.SOHBET_ADRESI || 'http://chat.localhost:8520';
const SAYFA = PANEL + '/deneme/index.html';
const sayfaAdresi = (sorgu) => (sorgu.includes('sohbet=') ? SAYFA + sorgu : `${SAYFA}${sorgu ? sorgu + '&' : '?'}sohbet=${SOHBET}`);
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not ? ' | ' + not : ''}`); };

const browser = await (motorAdi === 'webkit' ? webkit : chromium).launch();
console.log('tarayici', motorAdi, browser.version());

async function ac(genislik, yukseklik, sorgu = '', ayar = {}) {
  const context = await browser.newContext({ viewport: { width: genislik, height: yukseklik }, locale: 'tr-TR', ...ayar });
  const page = await context.newPage();
  const istekler = [], hatalar = [];
  page.on('request', (r) => istekler.push(r.url()));
  page.on('pageerror', (e) => hatalar.push(String(e).slice(0, 140)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push(m.text().slice(0, 140)); });
  await page.goto(sayfaAdresi(sorgu), { waitUntil: 'domcontentloaded' });
  return { context, page, istekler, hatalar };
}

// --- Telefon, 320 piksel ---------------------------------------------------
{
  const { context, page, istekler, hatalar } = await ac(320, 640);
  const kanal = page.getByRole('button', { name: /segika-crm/ });
  let acildi = true;
  try { await kanal.waitFor({ state: 'visible', timeout: 20000 }); } catch { acildi = false; }
  adim('320: giriş yapıldı ve kanal listesi göründü', acildi);
  adim('320: kişi yalnız kendi kanalını görüyor', (await page.getByRole('button', { name: /thoptan-istoc-crm/ }).count()) === 0);

  const olcu = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet');
    const yazilar = [...kok.querySelectorAll('*')].filter((e) => e.childNodes.length && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
    const enKucuk = Math.min(...yazilar.map((e) => parseFloat(getComputedStyle(e).fontSize)));
    const dugmeler = [...kok.querySelectorAll('button, a, input, textarea')].filter((e) => e.offsetParent);
    const enKisa = Math.min(...dugmeler.map((e) => e.getBoundingClientRect().height));
    return { enKucuk, enKisa, tasma: document.documentElement.scrollWidth - document.documentElement.clientWidth, yazi: getComputedStyle(kok).fontFamily };
  });
  adim('320: en küçük yazı en az 14 piksel', olcu.enKucuk >= 14, `${olcu.enKucuk}px`);
  adim('320: dokunma hedefi en az 44 piksel', olcu.enKisa >= 44, `${olcu.enKisa}px`);
  adim('320: sayfa yana taşmıyor', olcu.tasma <= 1, `taşma ${olcu.tasma}px`);
  adim('320: yazı tipi listesinin başı Outfit', /^"?Outfit/.test(olcu.yazi), olcu.yazi.slice(0, 40));

  await kanal.click();
  const mesaj = page.getByText('TLP-0001').first();
  let goruldu = true;
  try { await mesaj.waitFor({ state: 'visible', timeout: 15000 }); } catch { goruldu = false; }
  adim('320: kanal açıldı ve talep mesajı göründü', goruldu);
  const href = await page.evaluate(() => [...document.querySelectorAll('.cronbi-sohbet a')].map((a) => a.href).find((h) => h.includes('TLP-0001')) || '');
  adim('320: talep bağlantısı korundu', href.endsWith('/crm/destek/TLP-0001'), href);
  adim('320: bağlantı yeni sekmede ve güvenli açılıyor', await page.evaluate(() => [...document.querySelectorAll('.cronbi-sohbet .cs-mesaj a')].every((a) => a.target === '_blank' && a.rel.includes('noopener'))));
  adim('320: geri düğmesi var', await page.getByRole('button', { name: 'Kanallara dön' }).isVisible());

  const metin = 'Deneme mesajı ' + Date.now() + ' <img src=x onerror="window.__kotu=1">';
  await page.getByRole('textbox', { name: 'Mesaj' }).fill(metin);
  // iPhone'da odak kutudan çıkarsa klavye kapanır, düğme yer değiştirir ve dokunuş boşa gider.
  await page.evaluate(() => { window.__cikis = 0; document.querySelector('.cs-kutu').addEventListener('blur', () => { window.__cikis++; }); });
  await page.getByRole('button', { name: 'Gönder' }).click();
  adim('320: "Gönder" düğmesine dokununca klavye açık kalır', (await page.evaluate(() => window.__cikis)) === 0);
  let yazildi = true;
  try { await page.getByText(metin.slice(0, 27)).first().waitFor({ state: 'visible', timeout: 15000 }); } catch { yazildi = false; }
  adim('320: gönderilen mesaj listede göründü', yazildi);
  adim('320: mesajdaki HTML çalışmadı', await page.evaluate((aranan) => !window.__kotu && ![...document.querySelectorAll('.cronbi-sohbet .cs-mesaj')].some((e) => e.textContent.includes(aranan) && e.querySelector('img')), metin.slice(0, 27)));
  // Kısa konuşmada mesaj, yazma yerinin hemen üstünde durur. Yoksa ekran klavyesi açıkken görünmez.
  const aralik = await page.evaluate(() => {
    const liste = document.querySelector('.cs-mesajlar'), hepsi = [...liste.querySelectorAll('.cs-mesaj')], ilk = hepsi[0];
    hepsi.slice(1).forEach((m) => { m.style.display = 'none'; });
    const fark = liste.getBoundingClientRect().bottom - ilk.getBoundingClientRect().bottom;
    hepsi.forEach((m) => { m.style.display = ''; });
    liste.scrollTop = liste.scrollHeight;
    return Math.round(fark);
  });
  adim('320: tek mesaj yazma yerinin hemen üstünde', aralik >= 0 && aralik <= 24, `${aralik}px`);
  adim('320: mesaj kutusu gönderimden sonra boşaldı', (await page.getByRole('textbox', { name: 'Mesaj' }).inputValue()) === '');

  // Alıntılı yanıt: yanıtlanan mesaj, yanıtın üstünde görünür.
  const ilk = page.locator('.cs-mesaj', { hasText: metin.slice(0, 27) }).first();
  await ilk.getByRole('button', { name: 'Yanıtla' }).click();
  adim('320: yanıt şeridi yanıtlanan mesajı gösterdi', await page.locator('.cs-yanit-seridi', { hasText: metin.slice(0, 27) }).isVisible());
  const yanitMetni = 'Yanıt denemesi ' + Date.now();
  await page.getByRole('textbox', { name: 'Mesaj' }).fill(yanitMetni);
  await page.getByRole('button', { name: 'Gönder' }).click();
  const yanit = page.locator('.cs-mesaj', { hasText: yanitMetni }).first();
  let yanitGoruldu = true;
  try { await yanit.waitFor({ state: 'visible', timeout: 15000 }); } catch { yanitGoruldu = false; }
  adim('320: yanıt gönderildi', yanitGoruldu);
  adim('320: yanıtın üstünde alıntılanan mesaj görünüyor', yanitGoruldu && (await yanit.locator('.cs-alinti', { hasText: metin.slice(0, 27) }).isVisible()));
  adim('320: alıntıdaki HTML çalışmadı', await page.evaluate(() => !window.__kotu && !document.querySelector('.cronbi-sohbet .cs-alinti img')));
  adim('320: gönderimden sonra yanıt şeridi kapandı', (await page.locator('.cs-yanit-seridi').count()) === 0);
  await ilk.getByRole('button', { name: 'Yanıtla' }).click();
  await page.getByRole('button', { name: 'Yanıttan vazgeç' }).click();
  adim('320: "Yanıttan vazgeç" şeridi kapattı', (await page.locator('.cs-yanit-seridi').count()) === 0);

  await page.getByRole('button', { name: 'Kanallara dön' }).click();
  adim('320: geri dönünce kanal listesi göründü', await kanal.isVisible());
  adim('320: masaüstü katmanı indirilmedi', !istekler.some((u) => u.includes('masaustu')), `${istekler.length} istek`);
  adim('320: belirteç ve kod hiçbir adreste yok', !istekler.some((u) => /code=|access_token|token=/.test(u)));
  adim('320: tarayıcı deposu boş', (await page.evaluate(() => localStorage.length + sessionStorage.length)) === 0);
  adim('320: konsolda hata yok', hatalar.length === 0, hatalar.slice(0, 2).join(' || '));
  await page.screenshot({ path: process.env.KANIT ? `${process.env.KANIT}/modul-${motorAdi}-320.png` : undefined }).catch(() => {});

  // Klavye: mesaj kutusundan Tab ile "Gönder" düğmesine geçilir.
  // Odak görünür olmalı, öğeyi çevreleyen halka olmamalı.
  await kanal.click();
  await page.getByRole('textbox', { name: 'Mesaj' }).click();
  adim('320: işaretçiyle odaklanınca görünür odak kapalı', await page.evaluate(() => !document.querySelector('.cronbi-sohbet').dataset.klavye));
  // Safari ailesi düğmeye Tab ile gitmez, Option+Tab ile gider. Bu, macOS'in kendi ayarıdır.
  await page.keyboard.press(motorAdi === 'webkit' ? 'Alt+Tab' : 'Tab');
  const odak = await page.evaluate(() => { const e = document.activeElement; const s = getComputedStyle(e); return { ad: e.textContent.trim(), ic: !!e.closest('.cronbi-sohbet'), cerceve: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0, golge: s.boxShadow !== 'none', isaret: s.textDecorationLine.includes('underline') && parseFloat(s.textDecorationThickness) >= 3 }; });
  adim('320: Tab odağı "Gönder" düğmesine taşıdı', odak.ic && odak.ad === 'Gönder', odak.ad);
  adim('320: klavye odağında çevreleyen halka yok', !odak.cerceve && !odak.golge, JSON.stringify(odak));
  adim('320: klavye odağının görünür işareti var', odak.isaret);
  await page.mouse.click(160, 200);
  adim('320: işaretçi görünür odağı kapatıyor', await page.evaluate(() => !document.querySelector('.cronbi-sohbet').dataset.klavye));
  await context.close();
}

// --- Kod alınamazsa modül gizlenir, hata ekranı çıkmaz -------------------------
{
  const { context, page, hatalar } = await ac(320, 640, '?kod=yok');
  await page.waitForFunction(() => document.body.dataset.sohbet === 'gizli', null, { timeout: 15000 }).catch(() => {});
  const durum = await page.evaluate(() => ({ gizli: document.body.dataset.sohbet === 'gizli', metin: document.getElementById('kap').innerText.trim() }));
  adim('kod yok: modül ev sahibine gizlenmesini söyledi', durum.gizli);
  adim('kod yok: ekranda hata yazısı yok', durum.metin === '', durum.metin.slice(0, 60));
  adim('kod yok: konsolda hata yok', hatalar.length === 0, hatalar.slice(0, 2).join(' || '));
  await context.close();
}

// --- Sohbet sitesi kapalıysa modül gizlenir -----------------------------------
{
  const { context, page } = await ac(320, 640, '?sohbet=http://chat.localhost:8599');
  await page.waitForFunction(() => document.body.dataset.sohbet === 'gizli', null, { timeout: 20000 }).catch(() => {});
  const durum = await page.evaluate(() => ({ gizli: document.body.dataset.sohbet === 'gizli', metin: document.getElementById('kap').innerText.trim() }));
  adim('sohbet sitesi yok: modül gizlendi ve hata yazısı yok', durum.gizli && durum.metin === '', durum.metin.slice(0, 60));
  await context.close();
}

// --- Masaüstü, 1280 piksel: ayrı katman yalnız burada iner -----------------------
{
  const { context, page, istekler, hatalar } = await ac(1280, 800);
  const kanal = page.getByRole('button', { name: /segika-crm/ });
  await kanal.waitFor({ state: 'visible', timeout: 20000 }).catch(() => {});
  await page.waitForFunction(() => document.querySelector('.cronbi-sohbet')?.dataset.duzen === 'genis', null, { timeout: 10000 }).catch(() => {});
  adim('1280: masaüstü katmanı indi', istekler.some((u) => u.includes('masaustu.js')) && istekler.some((u) => u.includes('masaustu.css')));
  await kanal.click();
  await page.getByText('TLP-0001').first().waitFor({ state: 'visible', timeout: 15000 }).catch(() => {});
  adim('1280: kanal listesi ve mesajlar yan yana', (await kanal.isVisible()) && (await page.getByText('TLP-0001').first().isVisible()));
  adim('1280: sayfa yana taşmıyor', (await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)) <= 1);
  adim('1280: konsolda hata yok', hatalar.length === 0, hatalar.slice(0, 2).join(' || '));
  await page.screenshot({ path: process.env.KANIT ? `${process.env.KANIT}/modul-${motorAdi}-1280.png` : undefined }).catch(() => {});
  await context.close();
}

// --- iPhone 4 ekranı (320 x 480): ölçümler, tema ve hareket ----------------------
const KARSITLIK = `(() => {
  const ayir = (r) => { const m = r.match(/[\\d.]+/g).map(Number); return m.length >= 3 ? m : [0, 0, 0]; };
  const isik = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const zemin = (e) => { for (let x = e; x; x = x.parentElement) { const c = getComputedStyle(x).backgroundColor; const p = ayir(c); if (!(c.startsWith('rgba') && p[3] === 0) && c !== 'transparent') return p; } return [255, 255, 255]; };
  let enDusuk = 99, kim = '';
  for (const e of document.querySelectorAll('.cronbi-sohbet *')) {
    if (!e.offsetParent || ![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const a = isik(ayir(getComputedStyle(e).color)), b = isik(zemin(e));
    const oran = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    if (oran < enDusuk) { enDusuk = oran; kim = e.className + ':' + e.textContent.trim().slice(0, 20); }
  }
  return { enDusuk: Math.round(enDusuk * 100) / 100, kim, kokZemin: getComputedStyle(document.querySelector('.cronbi-sohbet')).backgroundColor };
})()`;
for (const tema of ['light', 'dark']) {
  const { context, page, hatalar } = await ac(320, 480, '', { colorScheme: tema });
  const kanal = page.getByRole('button', { name: /segika-crm/ });
  await kanal.waitFor({ state: 'visible', timeout: 20000 }).catch(() => {});
  const liste = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet'), ust = kok.querySelector('.cs-ust'), satir = kok.querySelector('.cs-satir');
    const s = getComputedStyle(satir), u = getComputedStyle(ust);
    return { ustYukseklik: ust.getBoundingClientRect().height, satirYukseklik: satir.getBoundingClientRect().height, satirIc: parseFloat(s.paddingLeft), ustIc: parseFloat(u.paddingLeft), baslikSol: ust.querySelector('.cs-baslik').getBoundingClientRect().left, adSol: satir.querySelector('.cs-satir-ad').getBoundingClientRect().left, sure: s.transitionDuration, egri: s.transitionTimingFunction, ozellik: s.transitionProperty };
  });
  adim(`iPhone 4 ${tema}: üst şerit ve satır en az 56 piksel`, liste.ustYukseklik >= 56 && liste.satirYukseklik >= 56, `üst ${liste.ustYukseklik}px, satır ${liste.satirYukseklik}px`);
  adim(`iPhone 4 ${tema}: yan boşluk 16 piksel ve başlık ile satır aynı hizada`, liste.satirIc === 16 && liste.ustIc === 16 && Math.abs(liste.baslikSol - liste.adSol) < 0.5, `satır ${liste.satirIc}px, üst ${liste.ustIc}px, hiza farkı ${Math.abs(liste.baslikSol - liste.adSol)}px`);
  adim(`iPhone 4 ${tema}: geçiş süresi sıfırdan büyük ve eğri simetrik`, liste.sure.split(',').every((d) => parseFloat(d) > 0) && liste.egri.includes('cubic-bezier(0.65, 0, 0.35, 1)') && !liste.ozellik.includes('all'), `${liste.sure} | ${liste.egri} | ${liste.ozellik}`);
  const k1 = await page.evaluate(KARSITLIK);
  adim(`iPhone 4 ${tema}: liste metninin karşıtlığı en az 4,5`, k1.enDusuk >= 4.5, `${k1.enDusuk} (${k1.kim})`);
  const koyuMu = (rgb) => { const [r, g, b] = rgb.match(/[\d.]+/g).map(Number); return (r + g + b) / 3 < 80; };
  adim(`iPhone 4 ${tema}: zemin temaya uyuyor`, koyuMu(k1.kokZemin) === (tema === 'dark'), k1.kokZemin);

  await kanal.click();
  await page.getByText('TLP-0001').first().waitFor({ state: 'visible', timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(400);
  const konusma = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet'), yaz = kok.querySelector('.cs-yaz'), kutu = kok.querySelector('.cs-kutu'), gonder = kok.querySelector('.cs-gonder'), liste = kok.querySelector('.cs-mesajlar'), ust = kok.querySelector('.cs-konusma .cs-ust');
    const y = yaz.getBoundingClientRect(), l = liste.getBoundingClientRect(), u = ust.getBoundingClientRect();
    const mesajlar = [...kok.querySelectorAll('.cs-mesaj')].map((m) => m.getBoundingClientRect());
    return { yazAlt: y.bottom, pencere: innerHeight, kutuYukseklik: kutu.getBoundingClientRect().height, gonderYukseklik: gonder.getBoundingClientRect().height, gonderGenislik: gonder.getBoundingClientRect().width, listeYukseklik: l.height, ustAlt: u.bottom, listeUst: l.top, aralik: mesajlar.length > 1 ? mesajlar[1].top - mesajlar[0].bottom : 12, mesajSol: mesajlar[0]?.left, mesajSag: innerWidth - (mesajlar[0]?.right ?? 0), tasma: document.documentElement.scrollWidth - innerWidth };
  });
  adim(`iPhone 4 ${tema}: mesaj kutusu ekranın içinde`, konusma.yazAlt <= konusma.pencere + 0.5, `alt kenar ${konusma.yazAlt}px, ekran ${konusma.pencere}px`);
  adim(`iPhone 4 ${tema}: mesaj kutusu ve gönder düğmesi en az 44 piksel`, konusma.kutuYukseklik >= 44 && konusma.gonderYukseklik >= 44 && konusma.gonderGenislik >= 44, `kutu ${konusma.kutuYukseklik}px, düğme ${konusma.gonderGenislik}x${konusma.gonderYukseklik}px`);
  adim(`iPhone 4 ${tema}: mesaj alanı ekranın en az yarısı`, konusma.listeYukseklik >= konusma.pencere * 0.5, `${konusma.listeYukseklik}px`);
  adim(`iPhone 4 ${tema}: mesajlar arası boşluk 12 piksel, yan boşluk 16 piksel`, Math.abs(konusma.aralik - 12) < 0.5 && Math.abs(konusma.mesajSol - 16) < 0.5 && konusma.mesajSag >= 15.5, `aralık ${konusma.aralik}px, sol ${konusma.mesajSol}px, sağ ${konusma.mesajSag}px`);
  adim(`iPhone 4 ${tema}: üst şerit ile mesaj alanı arasında boşluk yok`, Math.abs(konusma.listeUst - konusma.ustAlt) < 0.5 && konusma.tasma <= 0);
  const k2 = await page.evaluate(KARSITLIK);
  adim(`iPhone 4 ${tema}: konuşma metninin karşıtlığı en az 4,5`, k2.enDusuk >= 4.5, `${k2.enDusuk} (${k2.kim})`);
  adim(`iPhone 4 ${tema}: konsolda hata yok`, hatalar.length === 0, hatalar.slice(0, 2).join(' || '));
  await page.screenshot({ path: process.env.KANIT ? `${process.env.KANIT}/modul-${motorAdi}-iphone4-${tema}.png` : undefined }).catch(() => {});
  await context.close();
}

// --- Ev sahibi temayı kendisi seçebilir; az hareket tercihi geçişi kapatır -------------
{
  const { context, page } = await ac(320, 480, '?tema=koyu', { colorScheme: 'light', reducedMotion: 'reduce' });
  await page.getByRole('button', { name: /segika-crm/ }).waitFor({ state: 'visible', timeout: 20000 }).catch(() => {});
  const d = await page.evaluate(() => { const kok = document.querySelector('.cronbi-sohbet'); const [r, g, b] = getComputedStyle(kok).backgroundColor.match(/[\d.]+/g).map(Number); return { koyu: (r + g + b) / 3 < 80, sure: getComputedStyle(kok.querySelector('.cs-satir')).transitionDuration }; });
  adim('tema seçeneği: panel koyu temayı zorlayabiliyor', d.koyu);
  adim('az hareket tercihi: geçiş kapalı', d.sure.split(',').every((x) => parseFloat(x) === 0), d.sure);
  await context.close();
}

// --- Saf işlevler ---------------------------------------------------------------
{
  const { context, page } = await ac(320, 640, '?kod=yok');
  const s = await page.evaluate(async () => {
    const m = await import('../sohbet-modulu/sohbet-modulu.js');
    const temiz = (h) => { const d = document.createElement('div'); d.append(m.guvenliIcerik(h)); return d.innerHTML; };
    return {
      betik: temiz('<p>iyi</p><script>alert(1)<\/script><img src=x onerror=alert(1)>'),
      baglanti: temiz('<a href="javascript:alert(1)">x</a><a href="https://ornek.test/a">y</a>'),
      olay: temiz('<p onclick="alert(1)" style="position:fixed">z</p>'),
    };
  });
  adim('saf: betik ve resim atılır', s.betik === '<p>iyi</p>', s.betik);
  adim('saf: yalnız http bağlantısı kalır', !s.baglanti.includes('javascript') && s.baglanti.includes('https://ornek.test/a'), s.baglanti);
  adim('saf: olay ve stil özniteliği atılır', s.olay === '<p>z</p>', s.olay);
  await context.close();
}

// --- Temizlik: testin yazdığı mesajlar silinir ----------------------------------
{
  const cagir = async (yol, ayar = {}) => (await fetch(SOHBET + yol, { ...ayar, headers: { Origin: PANEL, ...(ayar.headers || {}) } })).json();
  const kod = (await (await fetch(PANEL.replace('panel.localhost', '127.0.0.1') + '/sohbet-yerel/kod', { method: 'POST', headers: { Origin: PANEL } })).json()).kod;
  const belirtec = (await cagir('/api/method/cronbi_chat.sso.exchange.redeem_code', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: kod }) })).message.access_token;
  const yetki = { Authorization: 'Bearer ' + belirtec };
  const mesajlar = (await cagir('/api/method/raven.api.chat_stream.get_messages?channel_id=helpdesk-segika-crm&limit=50&update_last_visit=false', { headers: yetki })).message.messages;
  const silinecek = mesajlar.filter((m) => /^(Deneme mesajı|Yanıt denemesi) \d+/.test(m.content || '')).map((m) => m.name);
  if (silinecek.length) await cagir('/api/method/raven.api.raven_message.delete_messages', { method: 'POST', headers: { ...yetki, 'Content-Type': 'application/json' }, body: JSON.stringify({ message_ids: silinecek }) });
  const kalanlar = (await cagir('/api/method/raven.api.chat_stream.get_messages?channel_id=helpdesk-segika-crm&limit=50&update_last_visit=false', { headers: yetki })).message.messages.filter((m) => /^(Deneme mesajı|Yanıt denemesi) \d+/.test(m.content || '')).length;
  adim('temizlik: test kendi mesajlarını sildi', kalanlar === 0, `${silinecek.length} mesaj silindi`);
}

// --- Yerleşim ve ev sahibi sayfa: kanal seçilmeden önceki ekran ------------------
{
  // Telefon: kanal seçilmeden önce boş konuşma bölmesi yer tutmaz. Liste bütün alanı kullanır.
  const { context, page } = await ac(320, 480);
  await page.getByRole('button', { name: /segika-crm/ }).waitFor({ state: 'visible', timeout: 20000 });
  const dar = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet');
    const yuk = (o) => Math.round(o.getBoundingClientRect().height);
    return { kok: yuk(kok), liste: yuk(kok.querySelector('.cs-liste')), konusma: getComputedStyle(kok.querySelector('.cs-konusma')).display };
  });
  adim('320: kanal seçilmeden önce boş konuşma bölmesi gizli', dar.konusma === 'none', dar.konusma);
  adim('320: kanal listesi modülün bütün yüksekliğini kullanıyor', Math.abs(dar.kok - dar.liste) <= 1, `modül ${dar.kok}px, liste ${dar.liste}px`);
  await context.close();
}
{
  // Geniş ekran: "Bir kanal seçin." yazısı sağ sütunda, listenin yanında durur.
  const { context, page } = await ac(1280, 800);
  await page.getByRole('button', { name: /segika-crm/ }).waitFor({ state: 'visible', timeout: 20000 });
  await page.getByText('Bir kanal seçin.').waitFor({ state: 'visible', timeout: 10000 });
  const genis = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet');
    const kutu = (o) => { const r = o.getBoundingClientRect(); return { sol: Math.round(r.left), ust: Math.round(r.top), sag: Math.round(r.right), alt: Math.round(r.bottom) }; };
    return { kok: kutu(kok), liste: kutu(kok.querySelector('.cs-liste')), ipucu: kutu(kok.querySelector('.cs-secim')) };
  });
  adim('1280: "Bir kanal seçin." yazısı sağ sütunda', genis.ipucu.sol >= genis.liste.sag - 1, JSON.stringify(genis));
  adim('1280: yazı listenin altına düşmüyor', genis.ipucu.ust < genis.liste.alt && genis.ipucu.alt <= genis.kok.alt + 1, JSON.stringify(genis.ipucu));
  adim('1280: kanal listesi modülün bütün yüksekliğini kullanıyor', Math.abs((genis.liste.alt - genis.liste.ust) - (genis.kok.alt - genis.kok.ust)) <= 1, JSON.stringify(genis.liste));
  await context.close();
}
for (const [tema, sema] of [['koyu', 'light'], ['acik', 'dark']]) {
  // Ev sahibi sayfa başlıklara kendi rengini verir. Modülün başlığı yine modülün metin rengini kullanır.
  const { context, page } = await ac(320, 480, `?tema=${tema}`, { colorScheme: sema });
  await page.addStyleTag({ content: 'h1, h2, h3, p { color: rgb(11, 13, 17); } @media (prefers-color-scheme: dark) { h1, h2, h3, p { color: rgb(255, 255, 255); } }' });
  await page.getByRole('button', { name: /segika-crm/ }).waitFor({ state: 'visible', timeout: 20000 });
  const renk = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet');
    const ton = (c) => { const [r, g, b] = c.match(/[\d.]+/g).map(Number); return 0.299 * r + 0.587 * g + 0.114 * b; };
    const baslik = getComputedStyle(kok.querySelector('.cs-liste .cs-baslik')).color;
    return { baslik, metin: getComputedStyle(kok).color, fark: Math.abs(ton(baslik) - ton(getComputedStyle(kok).backgroundColor)) };
  });
  adim(`${tema} tema, cihaz ${sema}: liste başlığı modülün metin rengini kullanıyor`, renk.baslik === renk.metin, JSON.stringify(renk));
  adim(`${tema} tema, cihaz ${sema}: liste başlığı zeminden ayırt ediliyor`, renk.fark >= 125, `ton farkı ${Math.round(renk.fark)}`);
  await context.close();
}
{
  // Ev sahibi sayfa renkleri kendi değişkenleriyle verebilir. Böylece modül ev sahibinin kimliğini taşır.
  const { context, page } = await ac(320, 480);
  await page.addStyleTag({ content: '#kap { --cronbi-sohbet-zemin: rgb(1, 2, 3); --cronbi-sohbet-metin: rgb(250, 251, 252); --cronbi-sohbet-cizgi: rgb(90, 91, 92); --cronbi-sohbet-yazi: "Ev Sahibi Yazisi", sans-serif; }' });
  await page.getByRole('button', { name: /segika-crm/ }).waitFor({ state: 'visible', timeout: 20000 });
  const ev = await page.evaluate(() => {
    const kok = document.querySelector('.cronbi-sohbet');
    return { zemin: getComputedStyle(kok).backgroundColor, metin: getComputedStyle(kok).color, cizgi: getComputedStyle(kok.querySelector('.cs-ust')).borderBottomColor, yazi: getComputedStyle(kok).fontFamily };
  });
  adim('ev sahibi değişkeni: zemin rengi ev sahibinden geliyor', ev.zemin === 'rgb(1, 2, 3)', ev.zemin);
  adim('ev sahibi değişkeni: metin rengi ev sahibinden geliyor', ev.metin === 'rgb(250, 251, 252)', ev.metin);
  adim('ev sahibi değişkeni: çizgi rengi ev sahibinden geliyor', ev.cizgi === 'rgb(90, 91, 92)', ev.cizgi);
  adim('ev sahibi değişkeni: yazı tipi ev sahibinden geliyor', /^"?Ev Sahibi Yazisi/.test(ev.yazi), ev.yazi.slice(0, 40));
  await context.close();
}

await browser.close();
console.log(`TOPLAM ${gecen + kalan} adım, ${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
