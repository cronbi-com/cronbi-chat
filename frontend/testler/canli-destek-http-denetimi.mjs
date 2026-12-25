// Canlı destek uçlarının gerçek HTTP denetimi. Tarayıcı kullanmaz.
// Çalıştırma: node frontend/testler/canli-destek-http-denetimi.mjs
// Ortam değişkenleri canli-destek-ortak.mjs dosyasında yazılıdır.
import { request } from 'node:http';
import { randomUUID } from 'node:crypto';
import { AJAN, SOHBET, ekipGonder, konular, oku, pdf } from './canli-destek-ortak.mjs';

const SITE = 'http://localhost:8582';
const TABAN = '/api/method/cronbi_chat.live.api.';
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${!ok && not ? ' | ' + not : ''}`); };
const ag = 1 + Math.floor(Math.random() * 250);
let sayac = 1;
const yeniAdres = () => `198.19.${ag}.${sayac++}`;

/** Tam HTTP isteği. fetch bazı başlıkları kendi yazar, bu yüzden kullanılmaz. */
function iste(yol, { yontem = 'POST', govde, origin = SITE, adres = yeniAdres(), baslik = {} } = {}) {
  return new Promise((tamam, olmadi) => {
    const metin = govde === undefined ? undefined : typeof govde === 'string' ? govde : JSON.stringify(govde);
    const r = request(new URL(yol, SOHBET), { method: yontem, agent: false, headers: { 'Content-Type': 'application/json', 'X-Forwarded-For': adres, ...(origin ? { Origin: origin } : {}), ...(metin ? { 'Content-Length': Buffer.byteLength(metin) } : {}), ...baslik } }, (y) => {
      const parcalar = [];
      y.on('data', (p) => parcalar.push(p)).on('end', () => {
        const icerik = Buffer.concat(parcalar), ham = icerik.toString();
        let veri = null;
        try { veri = JSON.parse(ham); } catch { /* boş yanıt */ }
        if (y.statusCode !== 417 && y.statusCode !== 403 && ham.includes('_server_messages')) adim(`${yol}: Frappe'nin iç mesajı sızmadı`, false, ham.slice(0, 200));
        tamam({ durum: y.statusCode, cors: y.headers['access-control-allow-origin'], izin: y.headers, ham, icerik, m: veri?.message });
      });
    });
    r.on('error', olmadi).end(metin);
  });
}
const cagir = (uc, govde = {}, ek = {}) => iste(TABAN + uc, { govde: { site: 'deneme', ...govde }, ...ek });

// --- Durum kodları -----------------------------------------------------------------------------
let y = await cagir('config');
adim('config: açık site 200 ve CORS başlığı', y.durum === 200 && y.m.ok && y.cors === SITE, y.ham);
for (const [ad, govde, ek, cors] of [['kapalı site', { site: 'kapali' }, {}, SITE], ['olmayan site', { site: 'yok' }, {}, SITE], ['yabancı adres', {}, { origin: 'https://kotu.example' }, undefined], ['adres yok', {}, { origin: null }, undefined], ['bozuk adres', {}, { origin: 'https://[' }, undefined]]) {
  y = await cagir('config', govde, ek);
  adim(`config: ${ad} yalnız "unavailable" duyar`, y.durum === 200 && y.ham === '{"message":{"ok":false,"code":"unavailable"}}' && y.cors === cors, `${y.durum} ${y.cors} ${y.ham}`);
  y = await cagir('start', { text: 'x', client_id: randomUUID(), ...govde }, ek);
  adim(`start: ${ad} 403`, y.durum === 403 && y.ham === '{"message":{"ok":false,"code":"unavailable"}}', `${y.durum} ${y.ham.slice(0, 200)}`);
}
for (const [ad, yol, ek, durum, kod] of [
  ['anahtar adreste', 'poll?token=a', { govde: { site: 'deneme' } }, 400, 'invalid'],
  ['liste gövde', 'poll', { govde: '[]' }, 400, 'invalid'],
  ['yanlış anahtar', 'poll', { govde: { site: 'deneme', token: 'x'.repeat(43) } }, 410, 'gone'],
  ['boş metin', 'start', { govde: { site: 'deneme', text: ' ', client_id: randomUUID() } }, 400, 'invalid'],
  ['büyük gövde', 'start', { govde: { site: 'deneme', text: 'a'.repeat(20000) } }, 413, 'too-large'],
]) {
  y = await iste(TABAN + yol, ek);
  adim(`${ad}: ${durum}`, y.durum === durum && y.m?.code === kod, `${y.durum} ${y.ham.slice(0, 200)}`);
}
// Bu iki gövdeyi Frappe'nin kendisi geri çevirir. Uygulamaya ulaşmaz.
for (const [ad, govde] of [['bozuk JSON', '{bozuk'], ['yarım karakterli anahtar', `{"site":"deneme","token":"${'\\ud800'.repeat(43)}"}`]]) {
  y = await iste(TABAN + 'poll', { govde });
  adim(`${ad}: 417`, y.durum === 417, `${y.durum} ${y.ham.slice(0, 200)}`);
}
y = await iste(TABAN + 'config', { yontem: 'GET' });
adim('GET: 403', y.durum === 403, String(y.durum));

// --- Tarayıcının ön isteği ----------------------------------------------------------------------
const on = { 'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'content-type' };
y = await iste(TABAN + 'start', { yontem: 'OPTIONS', baslik: on });
adim('ön istek: kayıtlı adrese izin var', y.durum === 200 && y.cors === SITE && /content-type/i.test(y.izin['access-control-allow-headers'] || ''), JSON.stringify(y.izin));
y = await iste(TABAN + 'start', { yontem: 'OPTIONS', baslik: on, origin: 'https://kotu.example' });
adim('ön istek: yabancı adrese izin yok', !y.cors, y.cors);
y = await iste('/api/method/raven.api.raven_message.send_message', { yontem: 'OPTIONS', baslik: on });
adim('ön istek: başka uca izin yok', !y.cors, y.cors);

// --- Giriş yapmış kişi --------------------------------------------------------------------------
y = await cagir('start', { text: 'x', client_id: randomUUID() }, { baslik: { Authorization: `token ${AJAN}` } });
adim('giriş yapmış kişi: 403', y.durum === 403 && y.m?.code === 'unavailable', `${y.durum} ${y.ham.slice(0, 200)}`);
y = await cagir('config', {}, { baslik: { Cookie: 'sid=baskabiroturum' } });
adim('oturum çerezi: CORS izni yok', !y.cors, y.cors);

// --- Aynı anda gelen istekler -------------------------------------------------------------------
let temiz = true, ayrinti = '';
for (let tur = 0; tur < 6; tur++) {
  const damga = `es${Date.now()}`, govde = { text: `Merhaba ${damga}`, client_id: randomUUID() }, adres = yeniAdres();
  const cift = await Promise.all([0, 1, 2].map(() => cagir('start', govde, { adres })));
  const iyi = cift.every((c) => c.durum === 200 && c.m.messages.length === 1);
  const kokler = await konular(damga);
  const metinler = kokler.length === 1 ? await oku(kokler[0]) : [];
  // Yalnız son verilen anahtar geçerlidir. Tarayıcı yalnız kendi aldığı yanıtı bilir.
  const canli = await Promise.all(cift.map((c) => cagir('poll', { token: c.m?.token || '' }, { adres })));
  const gecerli = cift.find((c, i) => canli[i].durum === 200);
  const tekrar = { token: gecerli?.m.token, text: `İkinci ${damga}`, client_id: randomUUID() };
  const gonder = await Promise.all([0, 1, 2].map(() => cagir('send', tekrar, { adres })));
  const ikinci = kokler.length === 1 ? (await oku(kokler[0])).filter((m) => m.text.includes('İkinci')) : [];
  if (!iyi || kokler.length !== 1 || metinler.length !== 2 || canli.filter((c) => c.durum === 200).length !== 1 || !gonder.every((g) => g.durum === 200 && g.m.messages.length === 2) || ikinci.length !== 1) {
    temiz = false;
    ayrinti = `tur ${tur}: ${cift.map((c) => `${c.durum}/${c.m?.messages?.length}`)} kök ${kokler.length} metin ${metinler.length} canlı ${canli.map((c) => c.durum)} gönder ${gonder.map((g) => `${g.durum}/${g.m?.messages?.length}`)} ${ikinci.length}`;
  }
}
adim('aynı anda üç ilk mesaj: tek görüşme, tek metin, her yanıt dolu', temiz, ayrinti);

// --- Dosya --------------------------------------------------------------------------------------
{
  const damga = `ds${Date.now()}`, belge = pdf(70);
  const { token } = (await cagir('start', { text: damga, client_id: randomUUID() })).m;
  const konu = (await konular(damga))[0];
  await ekipGonder(konu, [['Teklif şğı.pdf', belge]]);
  await ekipGonder(konu, [['gizli.pdf', pdf(71)]], '<p>not: içeride kalsın</p>');
  const gelen = (await cagir('poll', { token })).m.messages.filter((x) => x.file);
  adim('dosya: listede yalnız ziyaretçiye giden PDF var', gelen.length === 1 && JSON.stringify(gelen[0].file) === JSON.stringify({ name: 'Teklif şğı.pdf', kind: 'pdf', size: belge.length }), JSON.stringify(gelen));
  const message = gelen[0]?.id;
  y = await cagir('file', { token, message });
  adim('dosya: içerik eksiksiz ve CORS başlığı var', y.durum === 200 && y.icerik.equals(belge) && y.cors === SITE, `${y.durum} ${y.cors}`);
  adim('dosya: tarayıcı içeriği sayfa olarak açmaz ve saklamaz', y.izin['content-type'] === 'application/pdf' && /^attachment/.test(y.izin['content-disposition']) && y.izin['x-content-type-options'] === 'nosniff' && /no-store/.test(y.izin['cache-control']), JSON.stringify(y.izin));
  const icerideki = (await oku(konu)).filter((x) => x.name !== message);
  const yanitlar = await Promise.all(icerideki.map((x) => cagir('file', { token, message: x.name })));
  adim('dosya: konunun başka hiçbir mesajı dosya vermez', yanitlar.length >= 3 && yanitlar.every((x) => x.durum === 404 && x.m?.code === 'no-file'), yanitlar.map((x) => x.durum).join());
  const baska = (await cagir('start', { text: 'Başka', client_id: randomUUID() })).m.token;
  y = await cagir('file', { token: baska, message });
  adim('dosya: başka görüşme alamaz', y.durum === 404 && y.m?.code === 'no-file', `${y.durum}`);
  y = await cagir('file', { token, message }, { origin: 'https://kotu.example' });
  adim('dosya: yabancı adres alamaz', y.durum === 403 && !y.cors && !y.icerik.includes('%PDF'), `${y.durum} ${y.cors}`);
  y = await iste(`${TABAN}file?message=${message}`, { yontem: 'GET' });
  adim('dosya: GET 403', y.durum === 403, String(y.durum));
  await cagir('close', { token });
  y = await cagir('file', { token, message });
  adim('dosya: biten görüşmede 410', y.durum === 410, String(y.durum));
}

// --- Sınır ve bitiş -----------------------------------------------------------------------------
const tek = yeniAdres();
let son;
for (let i = 0; i < 11; i++) son = await cagir('start', { text: 'Sınır', client_id: randomUUID() }, { adres: tek });
adim('11. görüşme: 429 ve bekleme süresi', son.durum === 429 && son.m.code === 'too-many' && son.m.retry_after > 0, `${son.durum} ${son.ham.slice(0, 160)}`);
// Ziyaretçinin kendi yazdığı adres sınırı aşmaz: başlık sağdan okunur.
son = await cagir('start', { text: 'Sınır', client_id: randomUUID() }, { adres: `203.0.113.200, ${tek}` });
adim('uydurma X-Forwarded-For sınırı aşmadı', son.durum === 429, String(son.durum));
const g = (await cagir('start', { text: 'Bitiş', client_id: randomUUID() })).m;
y = await cagir('close', { token: g.token });
adim('close: 200, sonra 410', y.durum === 200 && (await cagir('poll', { token: g.token })).durum === 410);

console.log(`SONUC http: ${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
