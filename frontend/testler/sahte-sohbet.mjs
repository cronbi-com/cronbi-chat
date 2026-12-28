// Panel sohbeti testlerinin taklit sunucusu. Canlıda kullanılmaz, dışarıya istek göndermez.
//
// İki ayrı adres açar, canlıdaki gibi:
//   1. Panel: deneme sayfası, modülün dosyaları ve tek kullanımlık kod. İstoç panelinin güvenlik başlığını taşır.
//   2. Sohbet sitesi: modülün kullandığı uçlar. Panelden gelen istek CORS ön sorusundan geçer.
//
// Elle bakmak için: node frontend/testler/sahte-sohbet.mjs   (adresi yazar, Ctrl+C ile kapanır)
// Bütün kişiler, mesajlar ve dosyalar kurgudur.
import { randomUUID } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { extname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { crc32, deflateSync } from 'node:zlib';

const MODUL = process.env.MODUL_KLASORU || fileURLToPath(new URL('../sohbet-modulu/', import.meta.url));
const TURLER = { '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };
const SAYFA = `<!doctype html><html lang="tr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><title>Panel denemesi</title>
<style>html,body{margin:0}#kap{height:100dvh}</style></head><body><div id="kap"></div><script type="module">
window.ihlaller = [];
document.addEventListener('securitypolicyviolation', (o) => window.ihlaller.push(o.violatedDirective + ' ' + o.blockedURI.slice(0, 40)));
const { sohbetModulunuBagla } = await import('/modul/sohbet-modulu.js');
const ayar = new URLSearchParams(location.search);
window.gizlendi = 0;
window.baglanti = sohbetModulunuBagla(document.getElementById('kap'), {
  sohbetAdresi: 'SOHBET', modulAdresi: '/modul/', tema: ayar.get('tema') || 'sistem',
  kodAl: async () => { const y = await fetch('/kod', { method: 'POST' }); return y.ok ? (await y.json()).kod : null; },
  gizle: () => { window.gizlendi += 1; },
});
</script></body></html>`;

/** Küçük bir PNG resmi üretir. Renk soldan sağa değişir. */
export function pngYap(en, boy) {
  const satir = Buffer.alloc(1 + en * 3);
  for (let x = 0; x < en; x += 1) satir.set([40 + Math.round((160 * x) / en), 120, 150], 1 + x * 3);
  const parca = (ad, veri) => {
    const govde = Buffer.concat([Buffer.from(ad), veri]);
    const boyut = Buffer.alloc(4), ozet = Buffer.alloc(4);
    boyut.writeUInt32BE(veri.length);
    ozet.writeUInt32BE(crc32(govde));
    return Buffer.concat([boyut, govde, ozet]);
  };
  const baslik = Buffer.alloc(13);
  baslik.writeUInt32BE(en, 0);
  baslik.writeUInt32BE(boy, 4);
  baslik.set([8, 2, 0, 0, 0], 8);
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), parca('IHDR', baslik),
    parca('IDAT', deflateSync(Buffer.concat(Array.from({ length: boy }, () => satir)))), parca('IEND', Buffer.alloc(0)),
  ]);
}

/** Dosyanın türünü adından değil içeriğinden bulur. Gerçek sunucu da böyle yapar. */
function icerikTuru(veri) {
  if (veri.subarray(1, 4).toString() === 'PNG') return 'image/png';
  if (veri[0] === 0xff && veri[1] === 0xd8) return 'image/jpeg';
  if (veri.subarray(0, 3).toString() === 'GIF') return 'image/gif';
  if (veri.subarray(0, 5).toString() === '%PDF-') return 'application/pdf';
  return 'application/octet-stream';
}

function formuOku(veri, tur) {
  const sinir = Buffer.from(`--${/boundary=([^;]+)/.exec(tur)[1]}`);
  const alanlar = {};
  for (let yer = veri.indexOf(sinir); yer !== -1;) {
    const sonraki = veri.indexOf(sinir, yer + sinir.length);
    if (sonraki === -1) break;
    const parca = veri.subarray(yer + sinir.length + 2, sonraki - 2);
    const ara = parca.indexOf('\r\n\r\n');
    const ust = parca.subarray(0, ara).toString('utf8');
    const icerik = parca.subarray(ara + 4);
    const dosya = /filename="([^"]*)"/.exec(ust);
    alanlar[/ name="([^"]*)"/.exec(ust)[1]] = dosya ? { ad: dosya[1], veri: icerik } : icerik.toString('utf8');
    yer = sonraki;
  }
  return alanlar;
}

const duzYazi = (html) => String(html || '').replace(/<[^>]*>/g, ' ').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
const sadelestir = (metin) => metin.replace(/[Iİı]/g, 'i').toLowerCase();

export const BEN = 'ada@ornek.test';
const KISILER = [
  [BEN, 'Ada Geliştirici'], ['isil@ornek.test', 'Işıl Şahin'], ['ismail@ornek.test', 'İsmail Öz'],
  ['cagri@ornek.test', 'Çağrı Uzunsoyadlıoğlu Karamanlı'], ['kapali@ornek.test', 'Kapalı Hesap', { enabled: 0 }],
  ['bot@ornek.test', 'Destek Botu', { type: 'Bot' }], ['uzak@ornek.test', 'Uzak Kişi'],
].map(([name, full_name, ek]) => ({ name, full_name, enabled: 1, type: 'User', ...ek }));

/** Sunucunun bütün durumu. Test bu nesneyi değiştirerek hata, bekleme ve değişiklik üretir. */
function yeniDurum() {
  const d = {
    kanallar: [
      { name: 'destek', channel_name: 'destek', workspace: 'Örnek Şirket' },
      { name: 'satis', channel_name: 'satis', workspace: 'Örnek Şirket' },
    ],
    uyeler: { destek: KISILER.map((k) => k.name).filter((k) => k !== 'uzak@ornek.test'), satis: [BEN, 'isil@ornek.test'] },
    mesajlar: [], dosyalar: new Map(), istekler: [], yuklemeler: [], kodSayisi: 0, oturumlar: new Set(),
    /** Uç adının sonu → işlev(govde). `{ durum, govde, html, corsYok }` dönerse yanıt odur. */
    ariza: {},
    takimUcu: 'yok', // 'yok' (417), 'var'
    /** Eski sunucuda panel ve takım uçları yoktur. Değer, sunucunun döndüğü durumdur: 417 ya da 404. */
    eskiSunucu: 0,
    aramaSiniri: 30,
    sayac: 0,
  };
  d.mesaj = (ozellikler) => {
    d.sayac += 1;
    const zaman = ozellikler.creation || yerelZaman(new Date(Date.now() - (2000 - d.sayac) * 1000));
    const m = {
      name: `m${String(d.sayac).padStart(4, '0')}`, channel_id: 'destek', owner: 'isil@ornek.test', message_type: 'Text', text: '', file: null, file_size: 0,
      creation: zaman, modified: zaman, is_edited: 0, is_thread: 0, is_bot_message: 0, bot: null, is_reply: 0, message_reactions: null, ...ozellikler,
    };
    m.content ??= duzYazi(m.text);
    d.mesajlar.push(m);
    return m;
  };
  d.dosyaMesaji = (ad, veri, ozellikler = {}) => {
    const resim = icerikTuru(veri).startsWith('image/');
    const m = d.mesaj({ message_type: resim ? 'Image' : 'File', content: ad, file: `/private/files/${encodeURIComponent(ad)}?fid=${d.sayac}`, file_size: veri.length, ...ozellikler });
    d.dosyalar.set(m.name, veri);
    return m;
  };
  return d;
}

const yerelZaman = (t) => new Date(t.getTime() - t.getTimezoneOffset() * 60000).toISOString().replace('T', ' ').replace('Z', '000');

/** Ekranda bakılacak örnek konuşma. */
export function ornekKonusma(d) {
  const eski = d.mesaj({ text: '<p>Merhaba, <strong>teklif</strong> dosyasını bekliyorum.</p><ul><li>Kırmızı kalem</li><li>Mavi defter</li></ul>', creation: '2026-11-02 09:12:00.000000' });
  d.mesaj({ owner: 'ismail@ornek.test', text: `<p><span class="mention" data-type="userMention" data-id="${BEN}" data-label="Ada Geliştirici">@Ada Geliştirici</span> çizime bakabilir misiniz?</p>` });
  const resim = d.dosyaMesaji('Depo rafı çizimi.png', pngYap(480, 300), {
    thumbnail_width: 480, thumbnail_height: 300, text: '<p>Rafın son hâli böyle.</p>',
    message_reactions: JSON.stringify({ '👍': { count: 2, users: [BEN, 'ismail@ornek.test'], reaction: '👍', is_custom: 0 }, '🎉': { count: 1, users: ['isil@ornek.test'], reaction: '🎉', is_custom: 0 } }),
  });
  const dosya = d.dosyaMesaji('Aralık ayı fiyat teklifi uzun adlı belge.pdf', Buffer.from('%PDF-1.4 deneme'), { owner: 'ismail@ornek.test' });
  const benim = d.mesaj({ owner: BEN, text: '<p>Teşekkürler <span class="mention" data-type="userMention" data-id="isil@ornek.test" data-label="Işıl Şahin">@Işıl Şahin</span>, <a href="https://ornek.test/urun/1">Kırmızı Kalem (KLM-1)</a> fiyatını ekliyorum.</p>' });
  return { eski, resim, dosya, benim };
}

function uclar(d) {
  const mesajBul = (ad) => d.mesajlar.find((m) => m.name === ad);
  const kanalGorunur = (kanal) => d.kanallar.some((k) => k.name === kanal) || d.kanallar.some((k) => k.name === mesajBul(kanal)?.channel_id);
  const simdi = () => yerelZaman(new Date());
  const RET = { durum: 403, govde: { exc_type: 'PermissionError' } };
  return {
    'get_all_channels': () => ({ channels: d.kanallar }),
    'get_unread_count_for_channels': () => [],
    'raven_users.get_list': () => KISILER,
    'get_current_raven_user': () => ({ name: BEN, full_name: 'Ada Geliştirici' }),
    'products.search.search': (g) => (g.text ? { available: true, products: [{ title: 'Kırmızı Kalem', code: 'KLM-1', link: 'https://ornek.test/urun/1', kind: 'item' }] } : { available: true }),
    'track_visit': () => 'Ok',
    'get_channel_members': (g) => (kanalGorunur(g.channel_id) ? Object.fromEntries((d.uyeler[g.channel_id] || []).map((k) => [k, { is_admin: 0 }])) : RET),
    'teams.of_channel': () => (d.takimUcu === 'yok'
      ? { durum: 417, govde: { exc_type: 'ValidationError' } }
      : { teams: [{ name: 'devs', aliases: ['yazilim'], people: ['Ada Geliştirici', 'Işıl Şahin'], me: true }, { name: 'satis', aliases: [], people: ['İsmail Öz'], me: false }], mine: ['satis'] }),
    'chat_stream.get_messages': (g) => {
      if (!kanalGorunur(g.channel_id)) return RET;
      const hepsi = d.mesajlar.filter((m) => m.channel_id === g.channel_id);
      const limit = Number(g.limit), i = hepsi.findIndex((m) => m.name === g.base_message);
      // Raven de böyle yapar: aranan mesaj yoksa son mesajları verir.
      const bas = i === -1 ? Math.max(0, hepsi.length - limit) : Math.max(0, i - limit / 2);
      const son = i === -1 ? hepsi.length : Math.min(hepsi.length, i + limit / 2 + 1);
      return { messages: hepsi.slice(bas, son).reverse(), has_old_messages: bas > 0, has_new_messages: son < hepsi.length };
    },
    'raven_message.send_message': (g) => {
      const ust = g.is_reply ? mesajBul(g.linked_message) : null;
      // Takımın etiketini sunucu koyar.
      const text = d.takimUcu === 'var' ? g.text.replace(/(^|[\s>])@devs\b/g, '$1<span data-type="teamMention" data-id="devs">@devs</span>') : g.text;
      return d.mesaj({ channel_id: g.channel_id, owner: BEN, text, creation: simdi(), ...(ust ? { is_reply: 1, linked_message: ust.name, replied_message_details: JSON.stringify({ owner: ust.owner, content: ust.content, message_type: ust.message_type }) } : {}) });
    },
    'panel.messages.edit': (g) => {
      const m = mesajBul(g.message);
      if (!m || m.owner !== BEN || m.is_bot_message || m.message_type !== 'Text') return RET;
      Object.assign(m, { text: g.text, content: duzYazi(g.text), is_edited: 1, modified: simdi() });
      return null;
    },
    'delete_messages': (g) => {
      if (g.message_ids.some((ad) => mesajBul(ad)?.owner !== BEN)) return RET;
      d.mesajlar = d.mesajlar.filter((m) => !g.message_ids.includes(m.name) && !g.message_ids.includes(m.channel_id));
      return null;
    },
    'reactions.react': (g) => {
      const m = mesajBul(g.message_id);
      const tepkiler = JSON.parse(m.message_reactions || '{}');
      const ad = g.is_custom ? g.emoji_name : g.reaction;
      const t = (tepkiler[ad] ??= { count: 0, users: [], reaction: g.reaction, is_custom: g.is_custom ? 1 : 0 });
      t.users = t.users.includes(BEN) ? t.users.filter((k) => k !== BEN) : [...t.users, BEN];
      t.count = t.users.length;
      if (!t.count) delete tepkiler[ad];
      m.message_reactions = JSON.stringify(tepkiler);
      return 'Ok';
    },
    'panel.messages.search': (g) => {
      const aranan = sadelestir(g.text);
      const bulunan = d.mesajlar.filter((m) => m.message_type !== 'System' && sadelestir(m.content).includes(aranan)).reverse()
        .map((m) => {
          const kok = mesajBul(m.channel_id);
          return { name: m.name, channel_id: kok ? kok.channel_id : m.channel_id, thread: kok ? kok.name : null, owner: m.owner, is_bot_message: m.is_bot_message, bot: m.bot, creation: m.creation, message_type: m.message_type, excerpt: m.content.slice(0, 160) };
        }).filter((m) => d.kanallar.some((k) => k.name === m.channel_id));
      return { messages: bulunan.slice(0, d.aramaSiniri), more: bulunan.length > d.aramaSiniri };
    },
    'panel.files.read': (g) => {
      const m = mesajBul(g.message);
      if (!m || !kanalGorunur(m.channel_id)) return RET;
      const veri = d.dosyalar.get(m.name);
      return veri ? { durum: 200, ham: veri, tur: icerikTuru(veri) } : { durum: 404, govde: { exc_type: 'DoesNotExistError' } };
    },
    'upload_file_with_message': (g) => {
      const { ad, veri } = g.file;
      const hata = (durum, exc_type) => ({ durum, govde: { exc_type, exception: `x.${exc_type}` } });
      if (/virus/.test(ad)) return hata(417, 'VirusFoundError');
      if (/tarayici/.test(ad)) return hata(417, 'ScannerUnavailableError');
      if (/bozuk/.test(ad)) return hata(500, 'PdfReadError');
      if (/sinir/.test(ad)) return { durum: 413, html: '<html><h1>413 Request Entity Too Large</h1></html>' };
      if (/corssuz/.test(ad)) return { durum: 413, html: '<html><h1>413</h1></html>', corsYok: true };
      if (!kanalGorunur(g.channelID)) return RET;
      const resim = icerikTuru(veri).startsWith('image/');
      return d.dosyaMesaji(ad, veri, {
        channel_id: g.channelID, owner: BEN, text: g.caption || null, content: g.caption ? duzYazi(g.caption) : ad, creation: simdi(),
        ...(resim ? { thumbnail_width: 320, thumbnail_height: 200 } : {}),
      });
    },
  };
}

/** İki sunucuyu açar. `sifirla()` temiz bir durum verir. */
export async function sahteSohbetKur({ panelPortu = 0, sohbetPortu = 0 } = {}) {
  let durum = yeniDurum();
  let cagri = uclar(durum);
  let panelAdresi = '';

  const sohbet = createServer(async (istek, yanit) => {
    const adres = new URL(istek.url, 'http://x');
    const d = durum, ucler = cagri;
    const cors = { 'access-control-allow-origin': panelAdresi, vary: 'Origin' };
    const json = (kod, govde, ek = cors) => { yanit.writeHead(kod, { 'content-type': 'application/json', ...ek }); yanit.end(JSON.stringify(govde)); };
    if (istek.method === 'OPTIONS') {
      yanit.writeHead(204, { ...cors, 'access-control-allow-headers': 'authorization, content-type', 'access-control-allow-methods': 'GET, POST', 'access-control-max-age': '0' });
      return yanit.end();
    }
    const yontem = adres.pathname.replace('/api/method/', '');
    const belirtec = (istek.headers.authorization || '').slice(7);
    const uc = Object.keys(ucler).find((ad) => yontem.endsWith(ad));
    const kayit = { yontem, belirtec, sorgu: Object.fromEntries(adres.searchParams) };
    d.istekler.push(kayit);
    // Yavaş yükleme: sunucu baytları okumadan bekler, böylece tarayıcı ilerlemeyi yarıda görür.
    if (yontem.endsWith('upload_file_with_message') && d.okumaBeklesin) await d.okumaBeklesin;
    const parcalar = [];
    try { for await (const parca of istek) parcalar.push(parca); } catch { kayit.yarida = true; return undefined; }
    const veri = Buffer.concat(parcalar);
    const tur = istek.headers['content-type'] || '';
    if (tur.startsWith('multipart/form-data')) kayit.govde = formuOku(veri, tur);
    else kayit.govde = veri.length ? JSON.parse(veri.toString('utf8')) : kayit.sorgu;
    if (yontem.endsWith('redeem_code')) {
      const yeni = `b-${randomUUID()}`;
      d.oturumlar.add(yeni);
      return json(200, { message: { access_token: yeni } });
    }
    if (!d.oturumlar.has(belirtec)) return json(403, { exc_type: 'AuthenticationError' });
    if (d.eskiSunucu && /^cronbi_chat\.(panel|teams)\./.test(yontem)) {
      return json(d.eskiSunucu, d.eskiSunucu === 417 ? { exc_type: 'ValidationError', _server_messages: `Failed to get method for command ${yontem}` } : {});
    }
    if (!uc) return json(200, { message: [] });
    let sonuc = await d.ariza[uc]?.(kayit.govde);
    if (sonuc === 'kes') return istek.socket.destroy();
    if (sonuc === undefined) sonuc = ucler[uc](kayit.govde);
    if (uc === 'upload_file_with_message') d.yuklemeler.push(kayit.govde);
    if (sonuc?.ham) {
      yanit.writeHead(200, { ...cors, 'content-type': sonuc.tur, 'content-disposition': 'attachment', 'x-content-type-options': 'nosniff', 'cache-control': 'private, no-store' });
      return yanit.end(sonuc.ham);
    }
    if (sonuc?.html) {
      yanit.writeHead(sonuc.durum, { 'content-type': 'text/html', ...(sonuc.corsYok ? {} : cors) });
      return yanit.end(sonuc.html);
    }
    return sonuc?.durum ? json(sonuc.durum, sonuc.govde) : json(200, { message: sonuc });
  });
  await new Promise((tamam) => sohbet.listen(sohbetPortu, '127.0.0.1', tamam));
  const sohbetAdresi = `http://127.0.0.1:${sohbet.address().port}`;

  const BASLIKLAR = {
    'content-security-policy': `default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; font-src 'self' data:; connect-src 'self' ${sohbetAdresi}; frame-src blob:; child-src blob:; worker-src 'self'; frame-ancestors 'none'`,
    'permissions-policy': 'camera=(), microphone=(), geolocation=()',
    'cache-control': 'no-store',
  };
  const panel = createServer(async (istek, yanit) => {
    const { pathname } = new URL(istek.url, 'http://x');
    if (pathname === '/kod') {
      durum.kodSayisi += 1;
      yanit.writeHead(200, { 'content-type': 'application/json' });
      return yanit.end(JSON.stringify({ kod: `k${durum.kodSayisi}` }));
    }
    if (pathname.startsWith('/modul/')) {
      const ad = pathname.slice(7).replace(/[^a-z.-]/g, '');
      const icerik = await readFile(join(MODUL, ad)).catch(() => null);
      yanit.writeHead(icerik ? 200 : 404, { ...BASLIKLAR, 'content-type': TURLER[extname(ad)] || 'text/plain' });
      return yanit.end(icerik || '');
    }
    if (pathname !== '/') {
      yanit.writeHead(pathname === '/favicon.ico' ? 204 : 404);
      return yanit.end();
    }
    yanit.writeHead(200, { ...BASLIKLAR, 'content-type': 'text/html; charset=utf-8' });
    return yanit.end(SAYFA.replace('SOHBET', sohbetAdresi));
  });
  await new Promise((tamam) => panel.listen(panelPortu, '127.0.0.1', tamam));
  panelAdresi = `http://127.0.0.1:${panel.address().port}`;

  return {
    panelAdresi,
    sohbetAdresi,
    get durum() { return durum; },
    sifirla() {
      durum = yeniDurum();
      cagri = uclar(durum);
      return durum;
    },
    kapat() {
      for (const s of [panel, sohbet]) { s.closeAllConnections(); s.close(); }
    },
  };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const site = await sahteSohbetKur({ panelPortu: Number(process.env.PORT || 0), sohbetPortu: Number(process.env.SOHBET_PORTU || 0) });
  site.durum.takimUcu = 'var';
  ornekKonusma(site.durum);
  console.log(`Panel denemesi: ${site.panelAdresi}/?tema=acik`);
}
