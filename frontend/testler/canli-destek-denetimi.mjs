// Canlı destek kulakçığının uçtan uca denetimi. Gerçek sohbet sitesiyle konuşur.
// Çalıştırma: node frontend/testler/canli-destek-denetimi.mjs [chromium|webkit]
//
// Ortam değişkenleri:
//   Sohbet sitesinin değişkenleri canli-destek-ortak.mjs dosyasında yazılıdır.
//   PLAYWRIGHT_KOK  @playwright/test paketinin durduğu klasördeki bir dosya.
//   KANIT           Ekran görüntülerinin klasörü. Boşsa görüntü alınmaz.
//   RANDEVU_KOKU    Sohbet sitesindeki etkin bir "Cronbi Chat Source" kaydının adresi. Örneğin https://crm.ornek.test
// Sohbet sitesinde "deneme" adlı açık ve "kapali" adlı kapalı site kaydı olmalıdır.
// Bu sayfaların adresi, kayıttaki izinli adreslerden biri olmalıdır. PORT adresi değiştirir.
import { createRequire } from 'node:module';
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { SOHBET, ekipGonder, ekipYaz, konular, oku, pdf, raven } from './canli-destek-ortak.mjs';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motorAdi = process.argv[2] === 'webkit' ? 'webkit' : 'chromium';
const KANIT = process.env.KANIT;
const PORT = Number(process.env.PORT || 8582);
const SITE = `http://localhost:${PORT}`;
const KLASOR = new URL('../../cronbi_chat/public/canli-destek/', import.meta.url);
const CSP = `default-src 'none'; script-src 'self'; style-src 'self'; connect-src ${SOHBET}`;

let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not ? ' | ' + not : ''}`); };
/** Sonuç beklenen duruma gelene kadar yeniden okur. Yavaş bilgisayarda sabit süre yetmez. */
const okuyana = async (al, tamam, ms = 9000) => { for (const son = Date.now() + ms; ;) { const x = await al(); if (tamam(x) || Date.now() > son) return x; await new Promise((r) => setTimeout(r, 300)); } };
const bekle = (kosul, ms = 9000) => kosul.waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false);

// --- Deneme sitesi: sıkı CSP ile yayınlanır, dosyaları kendi adresinden verir -----------------
const TUR = { js: 'text/javascript', css: 'text/css' };
const sayfa = (govde, html = 'lang="tr"') => `<!doctype html><html ${html}><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Deneme</title><link rel="stylesheet" href="/site.css"></head>
<body><header>Site başlığı</header><main><h1>Örnek sayfa</h1><p><a href="/iki">İkinci sayfa</a></p>
<button id="kendi">Kendi düğmem</button><p class="uzun">Metin</p></main>${govde}</body></html>`;
const etiket = (ek) => `<script async src="/canli-destek/kulakcik.js" data-sohbet="${SOHBET}" ${ek}></script>`;
const SAYFALAR = {
  '/': sayfa(etiket('data-site="deneme"')),
  '/iki': sayfa(etiket('data-site="deneme"')),
  '/modul': sayfa(`<script type="module" src="/canli-destek/kulakcik.js" data-site="deneme" data-sohbet="${SOHBET}"></script>`),
  '/kapali': sayfa(etiket('data-site="kapali"')),
  '/yok': sayfa(etiket('data-site="yok"')),
  '/ulasilmaz': sayfa('<script async src="/canli-destek/kulakcik.js" data-site="deneme" data-sohbet="http://127.0.0.1:8599"></script>'),
  '/kendi': sayfa('<script src="/kendi.js"></script>'),
  '/koyu': sayfa(etiket('data-site="deneme" data-tema="koyu"')),
  '/ar': sayfa(etiket('data-site="deneme" data-dil="ar"'), 'lang="ar" dir="rtl"'),
  '/turuncu': sayfa(etiket('data-site="deneme" data-tema="acik"'), 'lang="tr" class="turuncu"'),
  '/degisken': sayfa(etiket('data-site="deneme" data-tema="acik"'), 'lang="tr" class="marka"'),
};
const DOSYALAR = {
  '/site.css': 'html{font-size:62.5%}body{margin:0;font:16px sans-serif}header{position:sticky;top:0;z-index:50;background:#eee;padding:16px}.uzun{height:2000px}*{box-sizing:border-box}button{outline:3px solid red}'
    + '.turuncu{--cronbi-destek-vurgu:#ff8600;--cronbi-destek-vurgu-ustu:#1b1f24}'
    + '.marka{--cronbi-destek-vurgu:rgb(120,20,60);--cronbi-destek-vurgu-ustu:rgb(255,255,255);--cronbi-destek-katman:40;--cronbi-destek-panel-katman:900;--cronbi-destek-dikey:30%;--cronbi-destek-alt-bosluk:80px;--cronbi-destek-yaricap:4px;--cronbi-destek-yazi:Georgia,serif}',
  '/kendi.js': `window.olaylar=[];addEventListener('cronbi-destek:durum',(o)=>olaylar.push(o.detail));
    const b=document.createElement('script');b.src='/canli-destek/kulakcik.js';b.onload=()=>CronbiDestek.baslat({site:'deneme',sohbet:'${SOHBET}',dil:'en',kulakcik:false});document.head.append(b);
    document.getElementById('kendi').addEventListener('click',()=>CronbiDestek.ac());`,
};
const sunucu = createServer(async (istek, yanit) => {
  const yol = new URL(istek.url, SITE).pathname;
  const tur = TUR[yol.split('.').pop()] || 'text/html';
  let govde = SAYFALAR[yol] ?? DOSYALAR[yol];
  if (yol.startsWith('/canli-destek/')) govde = await readFile(new URL(yol.slice(14), KLASOR)).catch(() => null);
  yanit.writeHead(govde ? 200 : 404, { 'Content-Type': `${tur}; charset=utf-8`, 'Content-Security-Policy': yol === '/ulasilmaz' ? CSP.replace(SOHBET, 'http://127.0.0.1:8599') : CSP });
  yanit.end(govde || '');
});
await new Promise((tamam) => sunucu.listen(PORT, tamam));

const browser = await (motorAdi === 'webkit' ? webkit : chromium).launch();
console.log('tarayici', motorAdi, browser.version());
let ziyaretci = 10;
const ag = 1 + Math.floor(Math.random() * 250);
async function ac(yol, genislik, yukseklik, { dogrudan = false, tarayici = browser, ...ayar } = {}) {
  const context = await tarayici.newContext({ viewport: { width: genislik, height: yukseklik }, locale: 'tr-TR', ...ayar });
  // Her deneme başka bir ziyaretçidir. Yoksa adres başına sınır testi durdurur.
  const adres = `198.18.${ag}.${ziyaretci++}`;
  if (!dogrudan) await context.route(`${SOHBET}/**`, (rota) => rota.continue({ headers: { ...rota.request().headers(), 'x-forwarded-for': adres } }));
  const page = await context.newPage();
  const istekler = [], hatalar = [];
  page.on('request', (r) => istekler.push({ url: r.url(), an: Date.now() }));
  page.on('pageerror', (e) => hatalar.push(String(e).slice(0, 200)));
  // Playwright, WebKit'te görüntü alırken sayfaya kendi stilini ekler ve CSP bunu geri çevirir.
  // Görüntüsüz çalıştırmada bu uyarı yoktur ve hiçbir uyarı atlanmaz.
  const kendiUyarisi = (metin) => KANIT && motorAdi === 'webkit' && metin.startsWith('Refused to apply a stylesheet because its hash');
  page.on('console', (m) => { if (!kendiUyarisi(m.text()) && ['error', 'warning'].includes(m.type())) hatalar.push(m.text().slice(0, 200)); });
  await page.goto(SITE + yol, { waitUntil: 'load' });
  return { context, page, istekler, hatalar };
}
const kulakcikBul = (page) => page.getByRole('button', { name: /^Canlı destek/ });
const panelBul = (page) => page.getByRole('dialog', { name: 'Canlı destek' });
const goruntu = (page, ad) => KANIT ? page.screenshot({ path: `${KANIT}/${motorAdi}-${ad}.png` }) : null;
const yazmaYeri = (page) => page.getByRole('textbox', { name: 'Mesajınız' });

// Gölge ağacının içinde ölçüm. Kimlik, küçük yazı, küçük hedef, taşma ve karşıtlık.
const OLCUM = `(() => {
  const kok = document.querySelector('cronbi-destek').shadowRoot, panel = kok.querySelector('.panel');
  const ayir = (r) => { const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true }); c.fillStyle = r; c.fillRect(0, 0, 1, 1); return [...c.getImageData(0, 0, 1, 1).data]; };
  const isik = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const zemin = (e) => { for (let x = e; x; x = x.parentElement) { const p = ayir(getComputedStyle(x).backgroundColor); if (p[3] === 255) return p; } return [255, 255, 255]; };
  const gorunen = [...panel.querySelectorAll('*')].filter((e) => e.checkVisibility());
  const yazilar = gorunen.filter((e) => e.matches('input, textarea') || [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
  const oran = (e) => { const a = isik(ayir(getComputedStyle(e).color)), b = isik(zemin(e)); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); };
  const hedefler = gorunen.filter((e) => e.matches('button, a.dugme, input, textarea')).map((e) => e.getBoundingClientRect());
  const p = panel.getBoundingClientRect(), yaz = kok.querySelector('textarea').getBoundingClientRect(), gonder = kok.querySelector('.gonder').getBoundingClientRect();
  return {
    yazi: Math.min(...yazilar.map((e) => parseFloat(getComputedStyle(e).fontSize))),
    alan: Math.min(...[...panel.querySelectorAll('input, textarea')].map((e) => parseFloat(getComputedStyle(e).fontSize))),
    hedef: Math.min(...hedefler.map((r) => Math.min(r.width, r.height))),
    karsitlik: Math.min(...yazilar.map(oran)),
    tasma: document.documentElement.scrollWidth - innerWidth,
    icTasma: Math.max(...gorunen.map((e) => e.getBoundingClientRect().right)) - p.right,
    panel: [p.left, p.top, p.right, p.bottom].map(Math.round), ekran: [innerWidth, innerHeight],
    yazAlt: Math.round(Math.max(yaz.bottom, gonder.bottom)), modal: panel.getAttribute('aria-modal'),
    ailesi: getComputedStyle(panel).fontFamily,
  };
})()`;
const olcuDenetle = (ad, o) => {
  adim(`${ad}: yazı en az 14, alan yazısı en az 16 piksel`, o.yazi >= 14 && o.alan >= 16, `${o.yazi} / ${o.alan}`);
  adim(`${ad}: dokunma hedefi en az 44 piksel`, o.hedef >= 44, `${o.hedef}`);
  adim(`${ad}: karşıtlık en az 4,5`, o.karsitlik >= 4.5, o.karsitlik.toFixed(2));
  adim(`${ad}: taşma yok`, o.tasma <= 0 && o.icTasma <= 0.5, `${o.tasma} / ${o.icTasma}`);
  adim(`${ad}: yazma yeri ve gönder düğmesi ekranda`, o.yazAlt <= o.ekran[1], `${o.yazAlt} / ${o.ekran[1]}`);
};

// iPhone'da ekran klavyesi saydamdır. Yazarken arkasında site görünmemeli.
async function klavyeArkasi() {
  const { context, page } = await ac('/', 320, 568, { hasTouch: true });
  await bekle(kulakcikBul(page));
  await page.evaluate(() => { document.body.style.minHeight = '3000px'; window.scrollTo(0, 100); });
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  const saydamlik = () => page.evaluate(() => document.body.style.opacity);
  adim('320: yazı alanına dokunmadan sayfa olduğu gibi durur', (await saydamlik()) === '');
  await yazmaYeri(page).tap();
  adim('320: yazarken klavyenin arkasında site görünmez', (await saydamlik()) === '0');
  // iOS, yazı alanına odaklanırken arkadaki sayfayı kaydırır.
  await page.evaluate(() => window.scrollTo(0, 700));
  await page.getByRole('button', { name: 'Kapat' }).tap();
  adim('320: panel kapanınca site geri gelir', (await saydamlik()) === '');
  adim('320: panel kapanınca sayfa eski yerinde', (await page.evaluate(() => window.scrollY)) === 100, await page.evaluate(() => window.scrollY));
  await context.close();
}

// Yatay iPhone'da klavye açılınca panele yaklaşık 126 piksel yükseklik kalır.
async function yatayKlavye() {
  const { context, page } = await ac('/', 874, 402, { hasTouch: true });
  await bekle(kulakcikBul(page));
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  const gorunuyor = async (oge) => { const k = await oge.boundingBox(); return k.y >= 0 && k.y + k.height <= 126; };
  const ad = page.getByRole('textbox', { name: /Adınız/ }), gonder = page.getByRole('button', { name: 'Gönder' }), kapat = page.getByRole('button', { name: 'Kapat' });
  await yazmaYeri(page).tap();
  await page.setViewportSize({ width: 874, height: 126 });
  await page.waitForTimeout(300);
  adim('yatay: klavye açıkken yazı alanı görünür', await gorunuyor(yazmaYeri(page)), JSON.stringify(await yazmaYeri(page).boundingBox()));
  adim('yatay: klavye açıkken “Gönder” düğmesi görünür', await gorunuyor(gonder));
  await ad.focus();
  await page.waitForTimeout(300);
  adim('yatay: klavye açıkken ad alanı görünür', await gorunuyor(ad), JSON.stringify(await ad.boundingBox()));
  await page.setViewportSize({ width: 874, height: 402 });
  await page.waitForTimeout(300);
  const k = await kapat.boundingBox();
  adim('yatay: klavye kapanınca panelin başı geri gelir', k.y >= 0 && k.y < 20, `${k.y}`);
  await context.close();
}

async function telefonYolculugu() {
  const { context, page, istekler, hatalar } = await ac('/', 320, 568, { hasTouch: true, reducedMotion: 'no-preference' });
  const kulakcik = kulakcikBul(page);
  adim('320: kulakçık göründü', await bekle(kulakcik));
  const k = await kulakcik.evaluate((e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return { r: [r.width, r.height, innerWidth - r.right, r.top + r.height / 2], ic: [s.borderTopLeftRadius, s.borderBottomLeftRadius], kenar: [s.borderTopRightRadius, s.borderBottomRightRadius], golge: s.boxShadow, cerceve: s.outlineStyle, yazi: parseFloat(getComputedStyle(e.querySelector('.kulakcik-yazi')).fontSize) }; });
  adim('320: kulakçık sağ kenarda, en az 44 piksel ve yüksekliğin yüzde 60\'ında', k.r[0] >= 44 && k.r[1] >= 44 && k.r[2] === 0 && Math.abs(k.r[3] - 568 * 0.6) < 2, k.r.join(', '));
  adim('320: kenara değen köşeler düz, diğer köşeler yuvarlak', k.kenar.every((x) => x === '0px') && k.ic.every((x) => parseFloat(x) > 0));
  adim('320: sitenin düğme stili kulakçığa bulaşmadı', k.cerceve === 'none' && k.yazi >= 14, `${k.cerceve} ${k.yazi}`);
  adim('320: panel dosyaları ilk açılıştan önce inmedi', !istekler.some((i) => /panel\.(js|css)/.test(i.url)));
  adim('320: görüşme yokken yeni mesaj sorulmadı', !istekler.some((i) => i.url.includes('.poll')));
  await goruntu(page, '320-kulakcik');

  await kulakcik.click();
  const panel = panelBul(page);
  adim('320: panel açıldı', await bekle(panel));
  await page.waitForTimeout(350);
  const o = await page.evaluate(OLCUM);
  olcuDenetle('320 ilk ekran', o);
  adim('320: panel tam ekran', o.panel.join() === '0,0,320,568' && o.modal === 'true', o.panel.join());
  adim('320: arkadaki sayfa kapalı', await page.evaluate(() => document.body.inert));
  const gizlilik = page.getByRole('link', { name: /Gizlilik metni/ });
  adim('320: gizlilik bağlantısı ilk mesajdan önce var', (await gizlilik.getAttribute('href')).endsWith('/gizlilik') && (await gizlilik.getAttribute('rel')).includes('noopener'));
  adim('320: telefonda klavye kendiliğinden açılmaz', await page.evaluate(() => !document.querySelector('cronbi-destek').shadowRoot.activeElement?.matches('input, textarea')));
  await goruntu(page, '320-ilk-ekran');

  await page.getByRole('button', { name: 'Gönder' }).click();
  adim('320: boş mesaj gönderilmedi', !istekler.some((i) => i.url.includes('.start')) && (await page.getByText('Önce mesajınızı yazın.').isVisible()));

  const damga = `d${Date.now()}`;
  const ilk = `Merhaba ${damga} <img src=x onerror="window.__kotu=1">`;
  await page.getByRole('textbox', { name: /Adınız/ }).fill('Ayşe <b>');
  await yazmaYeri(page).fill(ilk);
  await page.getByRole('button', { name: 'Gönder' }).click();
  adim('320: ilk mesaj ekibe ulaştı', (await bekle(page.getByText('Mesajınız ekibe ulaştı.'))) && (await page.getByText(ilk, { exact: true }).count()) === 1);
  const konu = (await konular(damga))[0];
  adim('320: kanalda konu açıldı', !!konu);
  const satirlar = await oku(konu);
  adim('320: konunun ilk mesajı ekibi uyarıyor', /ziyaretçi görür/.test(satirlar[0].text) && /not:/.test(satirlar[0].text), satirlar.map((x) => `${x.creation} ${x.text.replace(/<[^>]+>/g, '').slice(0, 24)}`).join(' | '));
  adim('320: ziyaretçinin HTML metni Raven\'de yazı olarak duruyor', satirlar.some((s) => s.text.includes('&lt;img')) && !satirlar.some((s) => s.text.includes('<img')));

  await ekipYaz(konu, '<p>not: iç bilgi ' + damga + '</p>');
  await ekipYaz(konu, `<p>Selam, <a href="https://ornek.test/yardim">yardım sayfası</a> <a href="javascript:window.__kotu=1">kötü</a></p>`);
  adim('320: ekibin yanıtı geldi', await bekle(page.getByText('Selam,')));
  const icerik = await panel.innerText();
  adim('320: "not:" mesajı ziyaretçide yok', !icerik.includes('iç bilgi'));
  adim('320: yalnız ilk ad görünüyor', icerik.includes('Cem') && !icerik.includes('Destek1') && !icerik.includes('Cem Destek'));
  const baglantilar = await page.evaluate(() => [...document.querySelector('cronbi-destek').shadowRoot.querySelectorAll('.mesaj a')].map((a) => [a.href, a.target, a.rel]));
  adim('320: yalnız güvenli bağlantı kaldı', baglantilar.length === 1 && baglantilar[0][0] === 'https://ornek.test/yardim' && baglantilar[0][1] === '_blank' && baglantilar[0][2].includes('noopener'), JSON.stringify(baglantilar));

  await yazmaYeri(page).fill('Teşekkürler');
  await page.getByRole('button', { name: 'Gönder' }).click();
  adim('320: ikinci mesaj ekranda', await bekle(page.getByText('Teşekkürler', { exact: true })));
  adim('320: mesaj kutusu boşaldı', (await yazmaYeri(page).inputValue()) === '');
  adim('320: ikinci mesaj aynı konuya düştü', (await okuyana(() => oku(konu), (x) => x.some((s) => s.text.includes('Teşekkürler')))).some((s) => s.text.includes('Teşekkürler')));
  olcuDenetle('320 görüşme', await page.evaluate(OLCUM));
  adim('320: mesaj balonunun iç boşluğu var', await page.getByText('Teşekkürler', { exact: true }).evaluate((e) => parseFloat(getComputedStyle(e).paddingLeft) >= 12));
  await goruntu(page, '320-gorusme');

  // Sayfa değişir, görüşme sürer.
  await page.goto(SITE + '/iki', { waitUntil: 'load' });
  await bekle(kulakcikBul(page));
  await ekipYaz(konu, '<p>Kapalıyken yazdım</p>');
  adim('320: panel kapalıyken okunmamış sayısı göründü', await bekle(page.getByRole('button', { name: /1 yeni mesaj/ }), 26000));
  await goruntu(page, '320-okunmamis');
  await kulakcikBul(page).click();
  adim('320: başka sayfada görüşme sürdü', (await bekle(page.getByText('Kapalıyken yazdım'))) && (await page.getByText(ilk, { exact: true }).isVisible()));
  const belirtec = await page.evaluate(() => JSON.parse(localStorage.getItem('cronbi-destek:deneme')));
  adim('320: depoda mesaj metni yok', !JSON.stringify(await page.evaluate(() => ({ ...localStorage, ...sessionStorage }))).includes('Teşekkürler') && !!belirtec);
  adim('320: anahtar hiçbir adreste yok', !istekler.some((i) => i.url.includes(belirtec.t)));

  // Görüşmeyi bitirme.
  await page.getByRole('button', { name: 'Görüşmeyi bitir' }).click();
  await page.getByRole('button', { name: 'Evet, bitir' }).click();
  adim('320: görüşme bitti', await bekle(page.getByText('Görüşme bitti.')));
  adim('320: anahtar silindi', (await page.evaluate(() => localStorage.length)) === 0);
  adim('320: ekip görüşmenin bittiğini gördü', (await oku(konu)).at(-1).text.includes('Ziyaretçi görüşmeyi bitirdi.'));
  adim('320: HTML çalışmadı', await page.evaluate(() => !window.__kotu && !document.querySelector('cronbi-destek').shadowRoot.querySelector('img')));
  adim('320: konsolda hata ve CSP uyarısı yok', hatalar.length === 0, hatalar.slice(0, 3).join(' || '));
  await context.close();
}

async function dosyalar() {
  const cizim = await browser.newPage({ viewport: { width: 900, height: 600 } });
  await cizim.setContent('<body style="margin:0;background:rgb(200,40,40)">');
  const resim = await cizim.screenshot();
  await cizim.close();

  for (const [ad, g, y] of [['320', 320, 568], ['1280', 1280, 800]]) {
    const { context, page, istekler, hatalar } = await ac('/', g, y, { hasTouch: g < 600, acceptDownloads: true });
    await kulakcikBul(page).click();
    await bekle(panelBul(page));
    const damga = `dosya${g}${Date.now()}`, uzun = `Uzun_dosya_adı_${'x'.repeat(50)}_şğı.pdf`;
    await yazmaYeri(page).fill(damga);
    await page.getByRole('button', { name: 'Gönder' }).click();
    await bekle(page.getByText('Mesajınız ekibe ulaştı.'));
    const konu = (await konular(damga))[0];
    const icerik = pdf(g);
    await ekipGonder(konu, [['gizli-maliyet.pdf', pdf(g + 1)]], '<p>not: müşteriye göstermeyin</p>');
    await ekipGonder(konu, [['liste.csv', Buffer.from('ad,tutar\n')]]);
    await ekipGonder(konu, [[uzun, icerik], ['Örnek ürün.png', resim]], '<p>Teklif ve resim ekte</p>');
    adim(`${ad} dosya: PDF, resim ve yazı geldi`, (await bekle(page.getByText('Teklif ve resim ekte'))) && (await page.getByText(uzun, { exact: true }).isVisible()));
    const tuval = page.getByRole('img', { name: 'Örnek ürün.png' });
    adim(`${ad} dosya: resim mesajın içinde göründü`, await bekle(tuval));
    const cizilen = await tuval.evaluate((e) => ({ renk: [...e.getContext('2d').getImageData(20, 20, 1, 1).data].slice(0, 3), oran: e.clientWidth / e.clientHeight, boy: e.clientHeight, sagi: e.getBoundingClientRect().right <= innerWidth }));
    adim(`${ad} dosya: resim doğru, oranı ve boyu yerinde`, Math.abs(cizilen.renk[0] - 200) < 12 && cizilen.renk[1] < 60 && Math.abs(cizilen.oran - 1.5) < 0.05 && cizilen.boy <= 240 && cizilen.sagi, JSON.stringify(cizilen));
    const metin = await panelBul(page).innerText();
    adim(`${ad} dosya: nota eklenen dosya ve başka türden dosya görünmüyor`, !/gizli-maliyet|liste\.csv|göstermeyin/.test(metin));
    adim(`${ad} dosya: tür ve boyut yazıyor`, /PDF, 1 kB/.test(metin) && /Resim, \d+ kB/.test(metin), metin.match(/(PDF|Resim), .*/g)?.join(' | '));
    adim(`${ad} dosya: son mesaj görünen yerde`, await page.getByText('Teklif ve resim ekte').evaluate((e) => e.getBoundingClientRect().bottom <= e.closest('.govde').getBoundingClientRect().bottom + 1));
    olcuDenetle(`${ad} dosya`, await page.evaluate(OLCUM));
    await goruntu(page, `${g}-dosya`);

    // İkinci inişte hata olur. Ziyaretçi bunu görür ve yeniden dener.
    const dugme = page.getByRole('button', { name: `İndir: ${uzun}` });
    const uc = '**/cronbi_chat.live.api.file';
    await context.route(uc, (rota) => rota.fulfill({ status: 503, headers: { 'Access-Control-Allow-Origin': SITE }, contentType: 'application/json', body: '{"message":{"ok":false,"code":"unavailable"}}' }));
    await dugme.click();
    adim(`${ad} dosya: inmeyen dosya için yazı çıktı`, await bekle(page.getByText('Dosya inmedi. Yeniden deneyin.')));
    await context.unroute(uc);
    await page.evaluate(() => { window.turler = []; const asil = URL.createObjectURL; URL.createObjectURL = (b) => { turler.push(b.type); return asil.call(URL, b); }; });
    const [inen] = await Promise.all([page.waitForEvent('download', { timeout: 9000 }), dugme.click()]).catch(() => []);
    // macOS, "ğ" gibi harfleri dosya adında iki parça olarak yazar. Ad yine aynıdır.
    adim(`${ad} dosya: PDF kendi adıyla indi`, inen?.suggestedFilename().normalize('NFC') === uzun, inen?.suggestedFilename());
    adim(`${ad} dosya: PDF eksiksiz indi`, !!inen && icerik.equals(await readFile(await inen.path())));
    // iPhone, PDF türündeki dosyayı indirmez, sitenin yerine açar. Bu, simülatörde görüldü.
    adim(`${ad} dosya: iPhone'da site açık kalsın diye dosya indirme türüyle verilir`, (await page.evaluate(() => turler.join())) === 'application/octet-stream');
    adim(`${ad} dosya: hata yazısı kalktı`, !(await page.getByText('Dosya inmedi. Yeniden deneyin.').isVisible()));
    const once = istekler.filter((i) => i.url.endsWith('.file')).length;
    const [resimInen] = await Promise.all([page.waitForEvent('download', { timeout: 9000 }), page.getByRole('button', { name: 'İndir: Örnek ürün.png' }).click()]).catch(() => []);
    adim(`${ad} dosya: görünen resim ikinci kez istenmeden indi`, !!resimInen && resim.equals(await readFile(await resimInen.path())) && istekler.filter((i) => i.url.endsWith('.file')).length === once);
    const belirtec = await page.evaluate(() => JSON.parse(localStorage.getItem('cronbi-destek:deneme')).t);
    adim(`${ad} dosya: adreslerde anahtar ve dosya yolu yok`, !istekler.some((i) => i.url.includes(belirtec) || i.url.includes('/files/')));
    const zemin = () => dugme.evaluate((e) => [getComputedStyle(e).backgroundColor, getComputedStyle(e.closest('.dosya')).backgroundColor]);
    if (g > 600) {
      await dugme.hover();
      await page.waitForTimeout(400);
      const [ustunde, kart] = await zemin();
      adim(`${ad} dosya: fare düğmenin üstündeyken düğme belli olur`, ustunde !== kart, `${ustunde} ${kart}`);
    }

    // Resimler sırayla iner. Yoksa çok sayıda resim telefonun belleğini doldurur.
    const resimler = page.locator('.onizleme');
    let acikIstek = 0, enCok = 0;
    await context.route(uc, async (rota) => {
      enCok = Math.max(enCok, ++acikIstek);
      await new Promise((tamam) => setTimeout(tamam, 150));
      await rota.continue({ headers: { ...rota.request().headers(), 'x-forwarded-for': `198.18.${ag}.250` } });
      acikIstek--;
    });
    await ekipGonder(konu, ['bir', 'iki', 'üç', 'dört'].map((x) => [`${x}.png`, resim]));
    adim(`${ad} dosya: dört resim de göründü ve sırayla indi`, (await bekle(resimler.nth(4), 20000)) && enCok === 1, `${await resimler.count()} resim, aynı anda ${enCok}`);
    await context.unroute(uc);

    // Görüşme başka yerde bitmişse düğme ekrandan kalkar. Odak yine panelde kalır.
    let bitik = false;
    await context.route(uc, (rota) => !bitik ? rota.fallback() : rota.fulfill({ status: 410, headers: { 'Access-Control-Allow-Origin': SITE }, contentType: 'application/json', body: '{"message":{"ok":false,"code":"gone"}}' }));
    await page.reload({ waitUntil: 'load' });
    await kulakcikBul(page).click();
    await bekle(dugme);
    await bekle(resimler.nth(4), 20000);
    await dugme.focus();
    bitik = true;
    await page.keyboard.press('Enter');
    adim(`${ad} dosya: biten görüşmede odak panelde kaldı`, (await bekle(page.getByText('Görüşme bitti.').first())) && (await page.evaluate(() => !!document.querySelector('cronbi-destek').shadowRoot.activeElement)));

    const beklenmeyen = hatalar.filter((h) => !/503|410/.test(h));
    adim(`${ad} dosya: sıkı CSP altında hata yok`, beklenmeyen.length === 0, beklenmeyen[0]);
    await context.close();
  }
}

// CRM'in randevu bağlantısı uzun bir adres olarak değil, bir düğme olarak görünür.
async function randevu() {
  const kok = process.env.RANDEVU_KOKU || '';
  adim('randevu: RANDEVU_KOKU yazıldı', !!kok);
  if (!kok) return;
  const adres = `${kok}/api/method/sales_partner_core.rest.yonlendir?yol=randevu/${'aZ9_-'.repeat(8)}abc`;
  const yabanci = adres.replace(kok, 'https://baska.ornek.test');
  for (const [yol, genislik, yukseklik] of [['/', 320, 568], ['/koyu', 390, 844], ['/ar', 360, 640], ['/', 844, 390], ['/', 1280, 800]]) {
    const ad = `randevu ${yol} ${genislik}`;
    const { context, page, hatalar } = await ac(yol, genislik, yukseklik, { hasTouch: genislik < 1000 });
    await page.getByRole('button', { name: /^(Canlı destek|Live support)/ }).click();
    const kutu = page.getByRole('textbox', { name: /^(Mesajınız|Your message)$/ });
    const damga = `r${Date.now()}${genislik}`;
    await kutu.fill(`Randevu istiyorum ${damga}`);
    await page.getByRole('button', { name: /^(Gönder|Send)$/ }).click();
    await bekle(page.getByText(/Mesajınız ekibe ulaştı|Our team has your message/));
    const konu = (await konular(damga))[0];
    const baglanti = (x) => `<a href="${x}">${x}</a>`;
    await ekipYaz(konu, `<p>Size uygun saati seçin: ${baglanti(adres)}</p><p>Aynısı: ${baglanti(adres)}</p><p>Sonra ${baglanti(yabanci)}</p>`);
    await ekipYaz(konu, `<p>${baglanti(adres)}</p>`);
    const dugmeler = page.getByRole('link', { name: /^(Randevu saatinizi seçin|Choose your appointment time)/ });
    adim(`${ad}: düğme göründü`, await bekle(dugmeler.nth(1)));
    adim(`${ad}: aynı mesajda aynı bağlantı bir düğme olur`, (await dugmeler.count()) === 2, String(await dugmeler.count()));
    const o = await dugmeler.first().evaluate((e) => {
      const r = e.getBoundingClientRect(), kok = e.getRootNode(), li = e.closest('li');
      return { href: e.href, hedef: e.target, rel: e.rel, yukseklik: r.height, boyut: parseFloat(getComputedStyle(e).fontSize), cizgi: getComputedStyle(e).textDecorationLine,
        yazi: li.querySelector('.metin').innerText, digerleri: [...li.querySelectorAll('.metin a')].map((a) => a.href), bos: [...kok.querySelectorAll('.metin')].some((m) => !m.textContent.trim()) };
    });
    adim(`${ad}: düğme doğru adresi yeni sekmede açar`, o.href === adres && o.hedef === '_blank' && o.rel.includes('noopener') && o.rel.includes('noreferrer'), JSON.stringify([o.href === adres, o.hedef, o.rel]));
    adim(`${ad}: düğme en az 44 piksel, yazısı en az 16 piksel`, o.yukseklik >= 44 && o.boyut >= 16, `${o.yukseklik} / ${o.boyut}`);
    adim(`${ad}: uzun adres yazıda görünmüyor`, !o.yazi.includes(kok) && o.yazi.includes('Size uygun saati seçin:'), o.yazi.slice(0, 80));
    adim(`${ad}: tanınmayan adres bağlantı olarak kaldı`, o.digerleri.join() === yabanci, o.digerleri.join().slice(0, 80));
    adim(`${ad}: boş balon yok`, !o.bos);
    // Adres yazıdan çıkınca cümle bozulmaz. Ekibin bağlantıya yazdığı sözler kalır.
    if (yol === '/' && genislik === 844) {
      const ikinci = adres.replace('abc', 'xyz');
      const bag = (x, y) => `<a href="${x}">${y}</a>`;
      const ornekler = [
        [`<p>Tarih için ${bag(adres, 'demo/kurulum')} sayfasını açın</p>`, 'Tarih için demo/kurulum sayfasını açın', 1],
        [`<p>${baglanti(adres)}.</p>`, '', 1],
        [`<ul><li><p>${baglanti(adres)}</p></li></ul>`, '', 1],
        [`<p>Saat seçin: ${baglanti(adres)}. Görüşmek üzere</p>`, 'Saat seçin: Görüşmek üzere', 1],
        [`<p>Şuradan ${baglanti(adres)} seçin</p>`, 'Şuradan seçin', 1],
        [`<p>Saatinizi buradan seçin ${baglanti(adres)}.</p>`, 'Saatinizi buradan seçin.', 1],
        [`<p>Demo ${baglanti(adres)}</p><p>Kurulum ${baglanti(ikinci)}</p>`, 'Demo\n\nKurulum', 2],
      ];
      for (const [html] of ornekler) await ekipYaz(konu, html);
      await bekle(page.getByText(/^Demo\s+Kurulum$/));
      const sonuc = await page.evaluate((n) => [...document.querySelector('cronbi-destek').shadowRoot.querySelectorAll('.mesaj.ekibin')].slice(-n).map((li) => {
        const d = [...li.querySelectorAll('.randevu')].map((e) => e.getBoundingClientRect());
        return [li.querySelector('.metin')?.textContent ?? '', d.length, d.length < 2 || d[1].top - d[0].bottom >= 8];
      }), ornekler.length);
      ornekler.forEach(([html, yazi, adet], i) => adim(`${ad}: "${yazi || 'yalnız düğme'}"`, sonuc[i]?.[0] === yazi && sonuc[i][1] === adet && sonuc[i][2], JSON.stringify(sonuc[i])));
      await page.emulateMedia({ forcedColors: 'active' });
      adim(`${ad}: zorunlu renklerde düğmenin sınırı var`, motorAdi === 'webkit' || await dugmeler.first().evaluate((e) => getComputedStyle(e).borderTopStyle === 'solid'));
      await page.emulateMedia({ forcedColors: 'none' });
    }
    olcuDenetle(ad, await page.evaluate(OLCUM));
    await dugmeler.last().scrollIntoViewIfNeeded();
    await goruntu(page, `randevu${yol.replace('/', '-')}-${genislik}`);
    if (genislik === 1280) {
      // Safari'de Tab, bağlantıya ancak Option tuşuyla ulaşır.
      const tus = motorAdi === 'webkit' ? 'Alt+Tab' : 'Tab';
      let ulasti = false;
      await page.getByRole('button', { name: 'Kapat' }).focus();
      for (let i = 0; i < 8 && !ulasti; i++) {
        await page.keyboard.press(tus);
        ulasti = await dugmeler.first().evaluate((e) => e.getRootNode().activeElement === e);
      }
      const isaret = await dugmeler.first().evaluate((e) => { const s = getComputedStyle(e, '::after'), k = getComputedStyle(e); return [s.content, s.height, k.outlineStyle, k.boxShadow]; });
      adim(`${ad}: klavyeyle ulaşılır, odak işareti çevrelemez`, ulasti && isaret[0] !== 'none' && isaret[1] === '3px' && isaret[2] === 'none' && isaret[3] === 'none', `${ulasti} ${isaret.join(' ')}`);
      const [yeni] = await Promise.all([context.waitForEvent('page'), page.keyboard.press('Enter')]);
      adim(`${ad}: Enter sayfayı yeni sekmede açar`, !!yeni);
      await yeni.close();
    }
    adim(`${ad}: konsolda hata yok`, hatalar.length === 0, hatalar.slice(0, 2).join(' || '));
    await context.close();
  }
}

async function digerTelefonlar() {
  for (const [ad, g, y] of [['360', 360, 640], ['375', 375, 667], ['390', 390, 844], ['yatay', 568, 320], ['yatay 667', 667, 375]]) {
    const { context, page, hatalar } = await ac('/', g, y, { hasTouch: true });
    await kulakcikBul(page).click();
    await bekle(panelBul(page));
    await page.waitForTimeout(350);
    const o = await page.evaluate(OLCUM);
    olcuDenetle(ad, o);
    adim(`${ad}: tam ekran`, o.panel.join() === `0,0,${g},${y}`, o.panel.join());
    adim(`${ad}: konsolda hata yok`, hatalar.length === 0, hatalar[0]);
    if (ad === '375' || ad === 'yatay') await goruntu(page, `${ad}-ilk-ekran`);
    if (ad === '375') {
      // Telefon döner: yazılan metin ve açık panel korunur.
      await yazmaYeri(page).fill('Yarım kalan mesaj');
      await page.setViewportSize({ width: 667, height: 375 });
      adim('375: yön değişince metin ve odak korundu', (await yazmaYeri(page).inputValue()) === 'Yarım kalan mesaj' && await page.evaluate(() => document.querySelector('cronbi-destek').shadowRoot.activeElement?.tagName === 'TEXTAREA'));
      // Ekran klavyesi yerine geçen kısa görünüm.
      await page.setViewportSize({ width: 375, height: 300 });
      await page.waitForTimeout(150);
      const k = await page.evaluate(OLCUM);
      adim('375: klavye açıkken yazma yeri görünür', k.yazAlt <= 300, `${k.yazAlt}`);
    }
    await context.close();
  }
}

async function genisEkran() {
  const { context, page, hatalar } = await ac('/', 1280, 800);
  const kulakcik = kulakcikBul(page);
  await bekle(kulakcik);
  await kulakcik.click();
  await bekle(panelBul(page));
  await page.waitForTimeout(350);
  const o = await page.evaluate(OLCUM);
  olcuDenetle('1280', o);
  adim('1280: panel sağ altta', o.panel[2] < 1280 && o.panel[2] > 1230 && o.panel[3] < 800 && o.panel[0] > 800, o.panel.join());
  adim('1280: odak yazma yerinde', await page.evaluate(() => document.querySelector('cronbi-destek').shadowRoot.activeElement?.tagName === 'TEXTAREA'));
  await goruntu(page, '1280-ilk-ekran');
  const damga = `g${Date.now()}`;
  await yazmaYeri(page).fill(`Soru ${damga}`);
  await page.keyboard.press('Enter');
  adim('1280: Enter gönderdi', (await bekle(page.getByText('Mesajınız ekibe ulaştı.'))) && (await page.getByText(`Soru ${damga}`, { exact: true }).count()) === 1);
  const konu = (await konular(damga))[0];
  const { name } = await ekipYaz(konu, '<p>Yanlış bilgi</p>');
  await bekle(page.getByText('Yanlış bilgi'));
  await goruntu(page, '1280-gorusme');
  await raven('frappe.client.set_value', { doctype: 'Raven Message', name, fieldname: 'text', value: '<p>not: yanlış bilgi</p>' });
  adim('1280: nota çevrilen mesaj ziyaretçiden kalktı', await page.getByText('Yanlış bilgi').waitFor({ state: 'hidden', timeout: 9000 }).then(() => true, () => false));

  // İkinci sekme aynı görüşmeyi sürdürür.
  const ikinci = await context.newPage();
  await ikinci.goto(SITE + '/iki', { waitUntil: 'load' });
  await kulakcikBul(ikinci).click();
  adim('1280: ikinci sekme aynı görüşmeyi gösterdi', await bekle(ikinci.getByText(`Soru ${damga}`, { exact: true })));
  await ikinci.close();
  adim('1280: konsolda hata yok', hatalar.length === 0, hatalar[0]);
  await context.close();

  const tablet = await ac('/', 768, 1024, { hasTouch: true });
  await kulakcikBul(tablet.page).click();
  await bekle(panelBul(tablet.page));
  await tablet.page.waitForTimeout(350);
  const t = await tablet.page.evaluate(OLCUM);
  olcuDenetle('768', t);
  adim('768: panel tam ekran değil', t.panel[0] > 0 && t.panel[1] > 0 && t.modal === 'true', t.panel.join());
  await goruntu(tablet.page, '768-ilk-ekran');
  // Sınır: 599 tam ekran, 600 ve 601 yan panel.
  for (const [g, tam] of [[599, true], [600, false], [601, false]]) {
    await tablet.page.setViewportSize({ width: g, height: 1024 });
    await tablet.page.waitForTimeout(50);
    const { panel } = await tablet.page.evaluate(OLCUM);
    adim(`${g}: ${tam ? 'tam ekran' : 'yan panel'}`, (panel.join() === `0,0,${g},1024`) === tam, panel.join());
  }
  await tablet.context.close();
}

/** Panel açıkken sayfanın üstüne yarı saydam siyah bir örtü gelir. Sayfa bulanıklaşır ve kullanılamaz. */
async function ortu() {
  const { context, page, hatalar } = await ac('/', 1280, 800, { reducedMotion: 'no-preference' });
  await bekle(kulakcikBul(page));
  adim('örtü: panel kapalıyken örtü yok', await page.evaluate(() => !document.querySelector('cronbi-destek').shadowRoot.querySelector('.ortu')?.checkVisibility()));
  await page.evaluate(() => scrollTo(0, 400));
  const yer = () => page.evaluate(() => [scrollY, document.querySelector('h1').getBoundingClientRect().left]);
  const once = await yer();
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await page.waitForTimeout(350);
  const o = await page.evaluate(() => {
    const k = document.querySelector('cronbi-destek').shadowRoot, e = k.querySelector('.ortu'), s = getComputedStyle(e), r = e.getBoundingClientRect();
    return { zemin: s.backgroundColor, bulanik: s.backdropFilter || s.webkitBackdropFilter, saydamlik: s.opacity, yer: [r.left, r.top, r.right, r.bottom], ustte: k.elementFromPoint(300, 300) === e, baslik: k.elementFromPoint(300, 10) === e, inert: document.body.inert, modal: k.querySelector('.panel').getAttribute('aria-modal') };
  });
  adim('örtü: yüzde 50 siyah', /^rgba\(0, 0, 0, 0\.5\)$/.test(o.zemin) && o.saydamlik === '1', `${o.zemin} ${o.saydamlik}`);
  adim('örtü: arka plan 2 piksel bulanık', o.bulanik === 'blur(2px)', o.bulanik);
  adim('örtü: bütün ekranı ve sitenin başlığını kaplar', o.yer.join() === '0,0,1280,800' && o.ustte && o.baslik, o.yer.join());
  adim('örtü: arkadaki sayfa kapalı', o.inert && o.modal === 'true');
  await page.mouse.move(300, 300);
  await page.mouse.wheel(0, 600);
  await page.waitForTimeout(200);
  adim('örtü: arkadaki sayfa kaymaz ve yer değiştirmez', (await yer()).join() === once.join(), `${once.join()} -> ${(await yer()).join()}`);
  await goruntu(page, '1280-ortu');
  // Panelin boş yerine tıklamak kapatmaz. Escape yine çalışır.
  await yazmaYeri(page).fill('Yarım kalan yazı');
  await page.getByRole('heading', { name: 'Canlı destek' }).click();
  adim('örtü: panelin içine tıklamak kapatmaz', await panelBul(page).isVisible());
  await page.locator('cronbi-destek .govde').click({ position: { x: 5, y: 5 } });
  await page.keyboard.press('Escape');
  adim('örtü: boş yere tıkladıktan sonra Escape kapatır', await panelBul(page).waitFor({ state: 'hidden', timeout: 3000 }).then(() => true, () => false));
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await page.waitForTimeout(550); // İlk yarım saniyedeki vuruş, çift tıklama sayılır.
  await page.mouse.click(300, 300);
  adim('örtü: örtüye tıklamak kapatır', await panelBul(page).waitFor({ state: 'hidden', timeout: 3000 }).then(() => true, () => false));
  adim('örtü: kapanınca örtü kalkar, sayfa ve odak geri gelir', await page.evaluate(() => { const k = document.querySelector('cronbi-destek').shadowRoot; return !k.querySelector('.ortu').checkVisibility() && !document.body.inert && !document.documentElement.style.overflow && k.activeElement?.className === 'kulakcik'; }) && (await yer()).join() === once.join());
  await kulakcikBul(page).click();
  adim('örtü: yazılan metin kapanınca silinmez', (await yazmaYeri(page).inputValue()) === 'Yarım kalan yazı');
  // Tablette ekran klavyesi açılır: panel klavyenin üstüne çıkar.
  await page.evaluate(() => { Object.defineProperty(visualViewport, 'height', { get: () => 450, configurable: true }); visualViewport.dispatchEvent(new Event('resize')); });
  await page.waitForTimeout(100);
  const t = await page.evaluate(OLCUM);
  adim('örtü: tablette klavye açıkken panel klavyenin üstünde', t.panel[3] <= 450 && t.panel[1] >= 0 && t.yazAlt <= 450, t.panel.join());
  // iOS görünen alanı aşağı kaydırabilir. Başlık ve "Kapat" düğmesi yine görünür.
  await page.evaluate(() => { Object.defineProperty(visualViewport, 'offsetTop', { get: () => 200, configurable: true }); visualViewport.dispatchEvent(new Event('scroll')); });
  await page.waitForTimeout(100);
  const u = await page.evaluate(OLCUM);
  adim('örtü: tablette görünen alan kaysa da panel onun içinde', u.panel[1] >= 200 && u.panel[3] <= 650, u.panel.join());
  adim('örtü: konsolda hata yok', hatalar.length === 0, hatalar[0]);
  await context.close();
}

/** Site kendi ayarlarını geri alır. Panel bunları yalnız açıkken değiştirir. */
async function sayfaDurumu() {
  const { context, page } = await ac('/', 1280, 800, { reducedMotion: 'no-preference' });
  await bekle(kulakcikBul(page));
  // Panel dosyaları insin. Çift tıklamanın ikinci vuruşu o zaman örtüye denk gelir.
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await page.keyboard.press('Escape');
  await panelBul(page).waitFor({ state: 'hidden' });
  const k = await kulakcikBul(page).boundingBox();
  await page.mouse.dblclick(k.x + k.width - 4, k.y + k.height / 2);
  await page.waitForTimeout(500);
  adim('durum: çift tıklama paneli açık bırakır', await panelBul(page).isVisible());
  await page.evaluate(() => CronbiDestek.kapat());
  await panelBul(page).waitFor({ state: 'hidden' });

  const kur = () => page.evaluate(() => { document.documentElement.style.overflowY = 'scroll'; document.body.style.opacity = '0.9'; });
  const oku = () => page.evaluate(() => { const h = document.documentElement.style; return [h.overflowX, h.overflowY, h.paddingRight, document.body.style.opacity, document.body.inert].join('|'); });
  await kur();
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await page.setViewportSize({ width: 599, height: 800 });
  await page.waitForTimeout(100);
  await page.keyboard.press('Escape');
  await panelBul(page).waitFor({ state: 'hidden' });
  await page.setViewportSize({ width: 1280, height: 800 });
  adim('durum: sitenin kendi stilleri geri geldi', (await oku()) === '|scroll||0.9|false', await oku());
  await page.evaluate(() => { document.body.style.opacity = '0.5'; visualViewport.dispatchEvent(new Event('resize')); });
  adim('durum: panel kapalıyken sitenin stiline dokunulmaz', (await oku()).includes('|0.5|'), await oku());
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await page.evaluate(() => { document.querySelector('cronbi-destek').shadowRoot.activeElement?.blur(); });
  await page.keyboard.press('Escape');
  adim('durum: odak kaybolsa da Escape kapatır', await panelBul(page).waitFor({ state: 'hidden', timeout: 2000 }).then(() => true, () => false));
  await page.evaluate(() => CronbiDestek.ac());
  await bekle(panelBul(page));
  await page.evaluate(() => CronbiDestek.kaldir());
  adim('durum: açıkken kaldırılınca sayfa açılır', (await oku()) === '|scroll||0.5|false', await oku());
  await context.close();

  // Windows'ta kaydırma çubuğu yer kaplar. Çubuk kalkınca örtü o yeri de kaplar, sayfa yana kaymaz.
  if (motorAdi !== 'chromium') return;
  const tarayici = await chromium.launch({ ignoreDefaultArgs: ['--hide-scrollbars'] });
  const c = await ac('/', 1280, 800, { tarayici });
  await c.page.evaluate(() => {
    document.body.style.minHeight = '3000px';
    const stil = new CSSStyleSheet(); // Bu kural macOS'ta da yer kaplayan çubuk çizer.
    stil.replaceSync('::-webkit-scrollbar { width: 16px }');
    document.adoptedStyleSheets = [stil];
  });
  await bekle(kulakcikBul(c.page));
  const olcu = () => c.page.evaluate(() => ({ cubuk: innerWidth - document.documentElement.clientWidth, sayfa: document.body.getBoundingClientRect().width, ortu: document.querySelector('cronbi-destek').shadowRoot.querySelector('.ortu')?.getBoundingClientRect().width }));
  const once = await olcu();
  await kulakcikBul(c.page).click();
  await bekle(panelBul(c.page));
  const sonra = await olcu();
  adim('durum: görünen kaydırma çubuğunun yeri de örtülür', once.cubuk > 0 && sonra.ortu === 1280 && sonra.sayfa === once.sayfa, JSON.stringify([once, sonra]));
  await tarayici.close();
}

/** Yanıtlar taklittir: öbekler, bitirme odağı ve sorunlu durumlar gerçek saat beklemeden denenir. */
async function taklit() {
  const { context, page } = await ac('/', 375, 667, { dogrudan: true });
  const an = Date.now(), m = (id, name, dk) => ({ id, from: 'agent', name, at: an - dk * 60e3, parts: [{ text: id }] });
  const messages = [m('bir', 'Cem', 30), m('iki', 'Cem', 29), m('uc', 'Ayla', 28), m('dort', 'Ayla', 10), { id: 'bes', from: 'visitor', name: '', at: an - 9 * 60e3, parts: [{ text: 'bes' }] }];
  let kapanma = 500;
  await context.route(`${SOHBET}/api/method/cronbi_chat.live.api.*`, async (rota) => {
    const uc = rota.request().url().split('.').pop(), basliklar = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'content-type' };
    if (rota.request().method() === 'OPTIONS') return rota.fulfill({ status: 204, headers: basliklar });
    if (uc === 'send') return; // Yanıt hiç gelmez, mesaj bekler.
    if (uc === 'close') { await new Promise((r) => setTimeout(r, 400)); if (kapanma === 500) return rota.fulfill({ status: 500, headers: basliklar, json: {} }); }
    if (uc === 'config') return rota.continue();
    return rota.fulfill({ headers: basliklar, json: { message: { ok: true, token: 'x'.repeat(40), cursor: '1', messages } } });
  });
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await yazmaYeri(page).fill('Merhaba');
  await page.getByRole('button', { name: 'Gönder' }).click();
  await bekle(page.getByText('dort', { exact: true }));
  const devam = () => page.evaluate(() => [...document.querySelector('cronbi-destek').shadowRoot.querySelectorAll('.mesaj')].map((e) => Number(e.classList.contains('devam'))).join(''));
  adim('taklit: başka kişi ve 5 dakikadan uzun ara yeni öbek açar', (await devam()) === '01000', await devam());
  await yazmaYeri(page).fill('Bekleyen');
  await page.getByRole('button', { name: 'Gönder' }).click();
  await bekle(page.getByText('Gönderiliyor…'));
  adim('taklit: bekleyen mesaj eski mesaja yapışmaz', (await devam()) === '010000', await devam());

  // Safari'de fareyle basılan düğme odak almaz. Bu yüzden yol klavyeyle yürünür.
  const klavyeyleBitir = async () => {
    await page.getByRole('button', { name: 'Görüşmeyi bitir' }).focus();
    await page.keyboard.press('Enter');
    await page.keyboard.press('Enter');
  };
  const odakta = () => page.evaluate(() => { const e = document.querySelector('cronbi-destek').shadowRoot.activeElement; return e?.innerText || e?.className || ''; });
  await klavyeyleBitir();
  await page.waitForTimeout(200);
  adim('taklit: görüşme biterken odak kaybolmaz', (await odakta()) === 'Evet, bitir', await odakta());
  await bekle(page.getByText('Görüşme bitirilemedi.'));
  adim('taklit: bitirme olmazsa odak düğmeye döner', (await odakta()) === 'Görüşmeyi bitir', await odakta());
  kapanma = 200;
  await klavyeyleBitir();
  await bekle(page.getByText('Görüşme bitti.'));
  adim('taklit: görüşme bitince odak yeni görüşme düğmesinde', (await odakta()) === 'Yeni görüşme başlat', await odakta());
  await context.close();
}

/** Karşılama yazısının arkasında halkalar vardır. Karşıtlık, çizilen piksellerden ölçülür. */
async function karsilama() {
  const olc = await browser.newPage();
  for (const [ad, yol, g, y] of [['kendi rengi', '/', 320, 568], ['yatay', '/', 844, 390], ['geniş', '/', 1280, 800], ['koyu', '/koyu', 375, 667], ['turuncu site', '/turuncu', 375, 667], ['turuncu yatay', '/turuncu', 667, 375]]) {
    const { context, page } = await ac(yol, g, y);
    await kulakcikBul(page).click();
    await bekle(panelBul(page));
    await page.waitForTimeout(350);
    const yazi = page.locator('cronbi-destek .karsilama');
    const renk = await yazi.evaluate((e) => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = getComputedStyle(e).color; c.fillRect(0, 0, 1, 1); e.style.color = 'transparent'; return [...c.getImageData(0, 0, 1, 1).data]; });
    const resim = (await yazi.screenshot()).toString('base64');
    const oran = await olc.evaluate(async ([veri, r]) => {
      const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }, isik = (a, i = 0) => 0.2126 * f(a[i]) + 0.7152 * f(a[i + 1]) + 0.0722 * f(a[i + 2]);
      const b = await createImageBitmap(new Blob([Uint8Array.from(atob(veri), (h) => h.charCodeAt(0))])), c = document.createElement('canvas');
      c.width = b.width; c.height = b.height;
      const x = c.getContext('2d'); x.drawImage(b, 0, 0);
      const p = x.getImageData(0, 0, c.width, c.height).data, y = isik(r);
      let en = 21;
      for (let i = 0; i < p.length; i += 4) { const z = isik(p, i); en = Math.min(en, (Math.max(y, z) + 0.05) / (Math.min(y, z) + 0.05)); }
      return en;
    }, [resim, renk]);
    adim(`karşılama, ${ad}: çizilen zeminde karşıtlık en az 4,5`, oran >= 4.5, oran.toFixed(2));
    await goruntu(page, `karsilama-${ad.replace(/ /g, '-')}`);
    await context.close();
  }
  // Kök yazı iki katına çıkınca satırlar üst üste binmez ve yazı baştan görünür.
  const { context, page } = await ac('/', 375, 667);
  await page.evaluate(() => { document.documentElement.style.fontSize = '32px'; });
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  await page.waitForTimeout(350);
  const b = await page.evaluate(() => { const k = document.querySelector('cronbi-destek').shadowRoot, s = getComputedStyle(k.querySelector('textarea')), g = k.querySelector('.gonder').getBoundingClientRect(), i = k.querySelector('.gonder svg').getBoundingClientRect(); return { satir: parseFloat(s.lineHeight) / parseFloat(s.fontSize), kayma: k.querySelector('.govde').scrollTop, simge: Math.abs(g.left + g.width / 2 - i.left - i.width / 2), halka: getComputedStyle(k.querySelector('.govde')).outlineStyle }; });
  adim('büyük yazı: satır aralığı yazıyla büyür', b.satir >= 1.4, `${b.satir}`);
  adim('büyük yazı: karşılama baştan görünür', b.kayma === 0, `${b.kayma}`);
  adim('gönder simgesi düğmenin ortasında', b.simge < 0.6, `${b.simge}`);
  await page.keyboard.press('Tab');
  await page.locator('cronbi-destek .govde').evaluate((e) => { e.tabIndex = 0; e.focus(); });
  adim('kayan karşılama: çevre halkası yok, düz çizgi var', await page.locator('cronbi-destek .govde').evaluate((e) => { const s = getComputedStyle(e); return s.outlineStyle === 'none' && parseFloat(s.borderBottomWidth) >= 3; }));
  await context.close();
  await olc.close();
}

/** Aynı kişinin art arda yazdığı mesajlar tek öbekte durur. Ad ekran okuyucuda kalır. */
async function obek() {
  const { context, page } = await ac('/', 390, 844, { hasTouch: true });
  await kulakcikBul(page).click();
  await bekle(panelBul(page));
  const damga = `o${Date.now()}`;
  await yazmaYeri(page).fill(damga);
  await page.getByRole('button', { name: 'Gönder' }).click();
  await bekle(page.getByText('Mesajınız ekibe ulaştı.'));
  const konu = (await konular(damga))[0];
  await ekipYaz(konu, '<p>Birinci yanıt</p>');
  await ekipYaz(konu, '<p>İkinci yanıt</p>');
  await bekle(page.getByText('İkinci yanıt'));
  const x = await page.evaluate(() => [...document.querySelector('cronbi-destek').shadowRoot.querySelectorAll('.ekibin')].map((e) => { const k = e.querySelector('.kim').getBoundingClientRect(); return { ad: e.querySelector('.kim').textContent, gorunur: k.width > 2, ust: e.getBoundingClientRect().top, alt: e.getBoundingClientRect().bottom }; }));
  adim('öbek: ad bir kez görünür, her mesajda okunur', x.length === 2 && x[0].gorunur && !x[1].gorunur && x.every((e) => e.ad.startsWith('Cem')), JSON.stringify(x));
  adim('öbek: art arda mesajlar yakın durur', x[1].ust - x[0].alt <= 6, `${x[1].ust - x[0].alt}`);
  await yazmaYeri(page).fill('Bir\nİki\nÜç\nDört');
  const uzun = await yazmaYeri(page).evaluate((e) => [e.clientHeight, e.scrollHeight]);
  adim('yazma yeri: yazıyla birlikte büyür', uzun[0] >= uzun[1] - 1 && uzun[0] > 90, uzun.join());
  await yazmaYeri(page).fill('Satır\n'.repeat(30));
  adim('yazma yeri: büyüme sınırlıdır ve düğme ekranda kalır', (await page.evaluate(OLCUM)).yazAlt <= 844 && (await yazmaYeri(page).evaluate((e) => e.clientHeight)) <= 140);
  await goruntu(page, '390-obek');
  await context.close();
}

async function klavyeVeHareket() {
  const { context, page } = await ac('/', 1280, 800);
  const kulakcik = kulakcikBul(page);
  await bekle(kulakcik);
  // Safari ailesi düğmeye Tab ile gitmez, Option+Tab ile gider. Bu, macOS'in kendi ayarıdır.
  const TAB = motorAdi === 'webkit' ? 'Alt+Tab' : 'Tab';
  const odak = () => page.evaluate(() => {
    const e = document.querySelector('cronbi-destek').shadowRoot.activeElement;
    if (!e) return null;
    const s = getComputedStyle(e), a = getComputedStyle(e, '::after');
    return { ad: e.getAttribute('aria-label') || e.innerText || e.tagName, cevre: s.outlineStyle !== 'none' || /inset|0px 0px 0px [1-9]/.test(s.boxShadow), cizgi: (a.content !== 'none' && a.content !== 'normal' && parseFloat(a.height) >= 3) || parseFloat(s.borderBottomWidth) >= 3 || (s.textDecorationLine.includes('underline') && parseFloat(s.textDecorationThickness) >= 3) };
  });
  await kulakcik.focus();
  adim('klavye: Tab olmadan işaret yok', !(await odak()).cizgi);
  for (let i = 0; i < 12 && !(await odak())?.ad.startsWith('Canlı'); i++) await page.keyboard.press(TAB);
  await page.keyboard.press('Shift+' + TAB); await page.keyboard.press(TAB);
  let d = await odak();
  adim('klavye: kulakçıkta çevrelemeyen işaret var', d?.cizgi && !d.cevre, JSON.stringify(d));
  await page.keyboard.press('Enter');
  await bekle(panelBul(page));
  await page.waitForTimeout(350);
  const durak = [];
  for (let i = 0; i < 3 && !(await odak())?.ad.startsWith('Kapat'); i++) await page.keyboard.press('Shift+' + TAB);
  for (let i = 0; i < 6; i++) { const x = await odak(); if (x) durak.push(x); await page.keyboard.press(TAB); }
  adim('klavye: panelde her durakta işaret var, çevre halkası yok', durak.length >= 4 && durak.every((x) => x.cizgi && !x.cevre), durak.filter((x) => !x.cizgi || x.cevre).map((x) => x.ad).join() || `${durak.length} durak`);
  await page.getByRole('button', { name: 'Kapat' }).focus();
  await goruntu(page, '1280-klavye-dugme');
  await yazmaYeri(page).focus();
  await goruntu(page, '1280-klavye-alan');
  await page.keyboard.press('Escape');
  adim('klavye: Escape kapattı ve odak kulakçığa döndü', await panelBul(page).waitFor({ state: 'hidden', timeout: 3000 }).then(() => true, () => false) && (await odak())?.ad.startsWith('Canlı'));
  await page.mouse.click(300, 400);
  adim('klavye: işaretçi göstergeyi kapattı', await page.evaluate(() => !document.querySelector('cronbi-destek').shadowRoot.querySelector('[data-klavye]')));
  const h = await page.evaluate(() => ['.kulakcik', '.panel', '.ortu'].map((s) => { const x = getComputedStyle(document.querySelector('cronbi-destek').shadowRoot.querySelector(s)); return [x.transitionDuration, x.transitionTimingFunction, x.transitionProperty, x.transitionDelay]; }));
  adim('hareket: süre pozitif, eğri onaylı', h.every((x) => x[0].split(',').every((v) => parseFloat(v) > 0) && x[1].split(/,(?=\s*[a-z])/).every((e) => e.trim() === 'cubic-bezier(0.65, 0, 0.35, 1)') && !x[2].includes('all') && x[3].split(',').every((v) => parseFloat(v) === 0)), JSON.stringify(h));
  // Hızlı aç-kapa: son istek geçerli olur.
  await page.evaluate(() => { CronbiDestek.ac(); CronbiDestek.kapat(); CronbiDestek.ac(); });
  await page.waitForTimeout(500);
  adim('hareket: hızlı aç ve kapa son durumu korudu', await panelBul(page).isVisible());
  await page.emulateMedia({ reducedMotion: 'reduce' });
  adim('hareket: az hareket tercihinde geçiş yok', await page.evaluate(() => getComputedStyle(document.querySelector('cronbi-destek').shadowRoot.querySelector('.panel')).transitionDuration.split(',').every((v) => parseFloat(v) === 0)));
  await page.evaluate(() => CronbiDestek.kapat());
  adim('hareket: az hareket tercihinde kapanma çalıştı', await panelBul(page).waitFor({ state: 'hidden', timeout: 2000 }).then(() => true, () => false));
  if (motorAdi === 'chromium') {
    await page.emulateMedia({ forcedColors: 'active' });
    await kulakcik.focus();
    const halka = () => kulakcik.evaluate((e) => getComputedStyle(e).outlineStyle + ' ' + getComputedStyle(e).outlineWidth);
    const once = await halka();
    await page.keyboard.press('Tab'); await page.keyboard.press('Shift+Tab');
    adim('yüksek karşıtlık: halka yalnız klavye modunda var', once.startsWith('none') && (await halka()) === 'solid 2px', `${once} -> ${await halka()}`);
  }
  await context.close();
}

async function siteBaglantisi() {
  // İşletim sistemi koyu tema ister, "koyu" kendisi seçilir, site değişkenleri uygulanır.
  for (const [ad, yol, renk, koyu] of [['sistem koyu', '/', 'dark', true], ['data-tema koyu', '/koyu', 'light', true], ['data-tema acik', '/degisken', 'dark', false]]) {
    const { context, page } = await ac(yol, 375, 667, { colorScheme: renk });
    await bekle(kulakcikBul(page));
    const yer = await kulakcikBul(page).evaluate((e) => { const r = e.getBoundingClientRect(); return r.top + r.height / 2; });
    await kulakcikBul(page).click();
    await bekle(panelBul(page));
    await page.waitForTimeout(350);
    const isik = await page.evaluate(() => { const c = document.createElement('canvas').getContext('2d'); c.fillStyle = getComputedStyle(document.querySelector('cronbi-destek').shadowRoot.querySelector('.panel')).backgroundColor; c.fillRect(0, 0, 1, 1); const d = c.getImageData(0, 0, 1, 1).data; return (d[0] + d[1] + d[2]) / 3; });
    adim(`${ad}: zemin doğru`, koyu ? isik < 80 : isik > 200, `${isik}`);
    olcuDenetle(ad, await page.evaluate(OLCUM));
    await goruntu(page, `375-${ad.replace(/ /g, '-')}`);
    if (yol === '/degisken') {
      const s = await page.evaluate(() => { const k = document.querySelector('cronbi-destek').shadowRoot, t = getComputedStyle(k.querySelector('.kulakcik')), p = getComputedStyle(k.querySelector('.panel')); return { renk: t.backgroundColor, katman: t.zIndex, panel: p.zIndex, kose: t.borderTopLeftRadius, yazi: p.fontFamily }; });
      adim('site değişkenleri: renk, iki katman, yer, köşe ve yazı', s.renk === 'rgb(120, 20, 60)' && s.katman === '40' && s.panel === '900' && Math.abs(yer - 667 * 0.3) < 2 && s.kose === '4px' && s.yazi.startsWith('Georgia'), JSON.stringify(s));
      await page.setViewportSize({ width: 320, height: 300 });
      await page.evaluate(() => { CronbiDestek.kapat(); document.documentElement.style.setProperty('--cronbi-destek-dikey', '95%'); });
      await panelBul(page).waitFor({ state: 'hidden' });
      adim('site değişkenleri: alt boşluk korunur', await kulakcikBul(page).evaluate((e) => e.getBoundingClientRect().bottom <= innerHeight - 80 + 1));
    }
    await context.close();
  }

  const kendi = await ac('/kendi', 1280, 800);
  await kendi.page.waitForFunction(() => window.olaylar?.some((o) => o.hazir), null, { timeout: 9000 }).catch(() => {});
  adim('kendi düğmesi: hazır olayı geldi, kulakçık yok', (await kendi.page.evaluate(() => JSON.stringify(olaylar.at(-1)))) === '{"hazir":true,"acik":false,"okunmamis":0}' && (await kendi.page.getByRole('button', { name: /Live support/ }).count()) === 0);
  await kendi.page.locator('#kendi').click();
  adim('kendi düğmesi: panel İngilizce açıldı', await bekle(kendi.page.getByRole('dialog', { name: 'Live support' })));
  adim('kendi düğmesi: açık olayı geldi', await kendi.page.evaluate(() => olaylar.at(-1).acik));
  await kendi.page.keyboard.press('Escape');
  adim('kendi düğmesi: odak sitenin düğmesine döndü', await kendi.page.evaluate(() => document.activeElement.id === 'kendi' && !olaylar.at(-1).acik));
  await kendi.page.evaluate(() => CronbiDestek.kaldir());
  adim('kaldir: iz bırakmadı', await kendi.page.evaluate(() => !document.querySelector('cronbi-destek') && !olaylar.at(-1).hazir));
  adim('kendi düğmesi: konsolda hata yok', kendi.hatalar.length === 0, kendi.hatalar[0]);
  await kendi.context.close();

  const ar = await ac('/ar', 375, 667);
  const arTus = ar.page.getByRole('button', { name: /^Live support/ });
  adim('Arapça: İngilizce metin, kulakçık sol kenarda', (await bekle(arTus)) && await arTus.evaluate((e) => { const s = getComputedStyle(e); return e.getBoundingClientRect().left === 0 && s.borderTopLeftRadius === '0px' && parseFloat(s.borderTopRightRadius) > 0; }));
  await goruntu(ar.page, '375-arapca-kulakcik');
  await ar.context.close();

  // Bu sayfada istekler yakalanmaz. Tarayıcı kendi CORS ön isteğini gerçekten yapar.
  const modul = await ac('/modul', 375, 667, { dogrudan: true });
  await kulakcikBul(modul.page).click();
  adim('type=module: panel açıldı', await bekle(panelBul(modul.page)));
  await yazmaYeri(modul.page).fill('Modül denemesi');
  await modul.page.getByRole('button', { name: 'Gönder' }).click();
  adim('type=module: gerçek CORS ile mesaj ulaştı', (await bekle(modul.page.getByText('Mesajınız ekibe ulaştı.'))) && modul.hatalar.length === 0, modul.hatalar[0]);
  await modul.context.close();

  for (const yol of ['/kapali', '/yok', '/ulasilmaz']) {
    const { context, page, hatalar } = await ac(yol, 375, 667);
    await page.waitForTimeout(1200);
    // Ulaşılamayan adreste tarayıcı kendi ağ hatasını yazar. Bunu hiçbir betik susturamaz.
    const bizim = hatalar.filter((h) => yol !== '/ulasilmaz' || !/ERR_|Failed to load|Could not connect|access control|due to|Fetch API/i.test(h));
    adim(`${yol}: hiçbir şey görünmedi ve hata yok`, (await page.evaluate(() => { const e = document.querySelector('cronbi-destek'); return !e || !e.shadowRoot.querySelector('button')?.checkVisibility(); })) && bizim.length === 0, bizim[0]);
    await context.close();
  }
}

async function soruSikligi() {
  const sira = `s${Date.now()}`;
  const { context, page, istekler } = await ac('/', 1280, 800);
  await kulakcikBul(page).click();
  await yazmaYeri(page).fill(`Sıklık ${sira}`);
  await page.keyboard.press('Enter');
  await bekle(page.getByText('Mesajınız ekibe ulaştı.'));
  const say = async (ms) => { const bas = Date.now(); await page.waitForTimeout(ms); return istekler.filter((i) => i.url.includes('.poll') && i.an >= bas).length; };
  const acik = await say(13000);
  adim('sıklık: açık panel yaklaşık 4 saniyede bir sorar', acik >= 2 && acik <= 4, `13 saniyede ${acik}`);
  await page.keyboard.press('Escape');
  const kapali = await say(13000);
  adim('sıklık: kapalı panel daha seyrek sorar', kapali <= 1, `13 saniyede ${kapali}`);
  await page.evaluate(() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true }); document.dispatchEvent(new Event('visibilitychange')); });
  await page.evaluate(() => CronbiDestek.ac());
  const gizli = await say(6000);
  adim('sıklık: sayfa gizliyken sormaz', gizli === 0, `${gizli}`);

  // Bağlantı kesilir: mesaj kaybolmaz, ziyaretçi yeniden dener, mesaj bir kez gider.
  await page.evaluate(() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); });
  await page.waitForTimeout(500);
  await context.setOffline(true);
  const damga = `k${Date.now()}`;
  const konu = (await konular(sira))[0];
  await yazmaYeri(page).fill(damga);
  await page.keyboard.press('Enter');
  adim('kesinti: gönderilemedi yazısı ve yeniden dene düğmesi var', await bekle(page.getByRole('button', { name: 'Yeniden gönder' }), 14000));
  await context.setOffline(false);
  await page.getByRole('button', { name: 'Yeniden gönder' }).click();
  await page.getByText('Gönderiliyor…').waitFor({ state: 'hidden', timeout: 9000 }).catch(() => {});
  const giden = konu ? (await oku(konu)).filter((m) => m.text.includes(damga)).length : -1;
  const ekranda = await page.getByText(damga, { exact: true }).count();
  adim('kesinti: mesaj bir kez gitti', giden === 1 && ekranda === 1, `Raven ${giden}, ekran ${ekranda}`);
  await context.close();
}

/** Zayıf bağlantı, iki pencere ve dolan görüşme. Sohbet sitesinin yanıtı yalnız burada yarıda kesilir. */
async function aksakliklar() {
  // İki görünen pencere birbirini art arda uyandırmaz.
  const iki = await ac('/', 1280, 800);
  let soru = 0;
  iki.context.on('request', (r) => { if (r.url().includes('.poll')) soru += 1; });
  await kulakcikBul(iki.page).click();
  await yazmaYeri(iki.page).fill(`Pencere ${Date.now()}`);
  await iki.page.keyboard.press('Enter');
  await bekle(iki.page.getByText('Mesajınız ekibe ulaştı.'));
  const ikinci = await iki.context.newPage();
  await ikinci.goto(SITE + '/iki', { waitUntil: 'load' });
  await kulakcikBul(ikinci).click();
  await bekle(panelBul(ikinci));
  soru = 0;
  await ikinci.waitForTimeout(12000);
  adim('iki pencere: 12 saniyede en çok 8 soru', soru >= 2 && soru <= 8, `${soru}`);
  await iki.context.close();

  // İlk mesaj ulaştı ama yanıtı kayboldu. Sonraki mesaj ikinci bir görüşme açmaz.
  const { context, page } = await ac('/', 390, 844, { hasTouch: true });
  const damga = `y${Date.now()}`;
  const yol = '**/cronbi_chat.live.api.start';
  let ilkIstek = true;
  await context.route(yol, async (rota) => {
    const istek = { headers: { ...rota.request().headers(), 'x-forwarded-for': `198.19.${ag}.1` } };
    if (!ilkIstek) return rota.continue(istek);
    ilkIstek = false;
    await rota.fetch(istek);
    return rota.abort();
  });
  const gonder = async (metin) => { await yazmaYeri(page).fill(metin); await page.getByRole('button', { name: 'Gönder', exact: true }).click(); };
  await kulakcikBul(page).click();
  await gonder(`Birinci ${damga}`);
  await bekle(page.getByRole('button', { name: 'Yeniden gönder' }));
  await gonder(`İkinci ${damga}`);
  await bekle(page.getByText('Mesajınız ekibe ulaştı.'));
  const acilan = await konular(damga);
  const yazilan = acilan[0] ? (await okuyana(() => oku(acilan[0]), (x) => x.some((m) => m.text.includes(`İkinci ${damga}`)))).filter((m) => m.text.includes(damga)).map((m) => m.text.match(/(Birinci|İkinci) y/)?.[1]) : [];
  adim('kayıp yanıt: tek görüşme açıldı, iki mesaj sırayla ve birer kez gitti', acilan.length === 1 && yazilan.join() === 'Birinci,İkinci', `${acilan.length} görüşme: ${yazilan}`);
  adim('kayıp yanıt: gönderilemedi yazısı kalmadı', (await page.getByRole('button', { name: 'Yeniden gönder' }).count()) === 0);

  // Dolan görüşmede yazılan metin kaybolmaz.
  const ret = (kod, durum) => (rota) => rota.fulfill({ status: durum, headers: { 'Access-Control-Allow-Origin': SITE }, contentType: 'application/json', body: JSON.stringify({ message: { ok: false, code: kod } }) });
  await context.route('**/cronbi_chat.live.api.send', ret('full', 409));
  await gonder('Uzun ve önemli soru');
  await bekle(page.getByText('Bu görüşme doldu.'));
  await page.getByRole('button', { name: 'Görüşmeyi bitir' }).click();
  await page.getByRole('button', { name: 'Evet, bitir' }).click();
  adim('görüşme bitti: ekran okuyucuya duyuruldu', await bekle(page.getByRole('status').filter({ hasText: 'Görüşme bitti.' })));
  await page.getByRole('button', { name: 'Yeni görüşme başlat' }).click();
  adim('dolan görüşme: gönderilmeyen metin yazma yerine döndü', (await yazmaYeri(page).inputValue()) === 'Uzun ve önemli soru', await yazmaYeri(page).inputValue());

  // Süresi geçen ilk mesaj yeni anahtarla yeniden gider.
  const anahtarlar = [];
  await context.unroute(yol);
  await context.route(yol, (rota) => {
    anahtarlar.push(rota.request().postDataJSON().client_id);
    return anahtarlar.length === 1 ? ret('gone', 410)(rota) : rota.continue({ headers: { ...rota.request().headers(), 'x-forwarded-for': `198.19.${ag}.2` } });
  });
  await page.getByRole('button', { name: 'Gönder', exact: true }).click();
  await page.getByRole('button', { name: 'Yeniden gönder' }).click();
  adim('süresi geçen ilk mesaj: ikinci denemede gitti', (await bekle(page.getByText('Mesajınız ekibe ulaştı.'))) && anahtarlar.length === 2 && anahtarlar[0] !== anahtarlar[1], anahtarlar.length + ' deneme');
  const yapi = await page.evaluate(() => { const k = document.querySelector('cronbi-destek').shadowRoot; return [k.querySelector('ol').getAttribute('role'), k.querySelector('[role=log] > ol > li') !== null]; });
  adim('mesaj listesi ekran okuyucuda liste olarak kaldı', yapi[0] === null && yapi[1], yapi.join());
  await context.close();

  // Panel dosyası inmezse ziyaretçi bunu öğrenir ve yeniden deneyebilir.
  const eksik = await ac('/', 320, 568, { hasTouch: true });
  await eksik.context.route('**/canli-destek/panel.js*', (rota) => rota.abort());
  await bekle(kulakcikBul(eksik.page));
  await kulakcikBul(eksik.page).click();
  const yazi = eksik.page.getByText('Canlı destek açılmadı. Yeniden deneyin.');
  await bekle(yazi);
  const y = await yazi.evaluate((e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return { r: [r.left, r.top, innerWidth - r.right, innerHeight - r.bottom, r.width].map(Math.round), boy: parseFloat(s.fontSize) }; }).catch(() => null);
  adim('panel inmedi: görünen bir yazı var ve ekrana sığıyor', !!y && y.r.every((x) => x >= 0) && y.r[4] > 100 && y.boy >= 14, JSON.stringify(y));
  adim('panel inmedi: kulakçık yerinde', await kulakcikBul(eksik.page).isVisible());
  await eksik.context.unroute('**/canli-destek/panel.js*');
  await kulakcikBul(eksik.page).click();
  adim('panel inmedi: ikinci tıklamada açıldı ve yazı kalktı', (await bekle(panelBul(eksik.page))) && !(await yazi.isVisible()));
  await eksik.context.close();
}

const isler = { telefonYolculugu, dosyalar, randevu, klavyeArkasi, yatayKlavye, digerTelefonlar, genisEkran, ortu, sayfaDurumu, taklit, karsilama, obek, klavyeVeHareket, siteBaglantisi, soruSikligi, aksakliklar };
const secilen = process.argv[3] ? { [process.argv[3]]: isler[process.argv[3]] } : isler;
// Bölümler birbirinden bağımsızdır ve birlikte çalışır.
await Promise.all(Object.entries(secilen).map(([ad, is]) => is().catch((hata) => adim(`${ad} yarıda kaldı`, false, String(hata).split('\n')[0].slice(0, 260)))));
await browser.close();
sunucu.close();
console.log(`SONUC ${motorAdi}: ${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
