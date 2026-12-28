// Yetki değişince modül ne yapar? Sohbet sitesinin yerini bu dosyadaki küçük sunucu tutar.
// Çalıştırma: node frontend/testler/yetki-denetimi.mjs [chromium|webkit]
// Frappe gerekmez. Playwright başka klasördeyse PLAYWRIGHT_KOK o klasörün package.json dosyasını gösterir.
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { extname } from 'node:path';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const KANALLAR = ['a-kanali', 'b-kanali'];
let uyelik, oturumlar, kodSayisi, siteKapali, girisArizasi, kodKopuk;
const sifirla = () => { uyelik = new Set(KANALLAR); oturumlar = new Set(); kodSayisi = 0; siteKapali = false; girisArizasi = 0; kodKopuk = false; };
const KANCALI = { js: 'text/javascript', css: 'text/css' };
const SAYFA = `<!doctype html><html lang="tr"><meta charset="utf-8"><title>Deneme</title><div id="kap" style="height:600px"></div>
<script type="module">
import { sohbetModulunuBagla } from '/modul/sohbet-modulu.js';
window.gizlendi = 0;
window.kodIstegi = 0;
sohbetModulunuBagla(document.getElementById('kap'), { sohbetAdresi: location.origin, modulAdresi: '/modul/',
  kodAl: async () => { window.kodIstegi += 1; const y = await fetch('/kod', { method: 'POST' }); return y.ok ? (await y.json()).kod : null; },
  gizle: () => { window.gizlendi += 1; } });
</script></html>`;
const sunucu = createServer(async (istek, yanit) => {
  const adres = new URL(istek.url, 'http://x');
  const json = (durum, govde) => { yanit.writeHead(durum, { 'content-type': 'application/json' }); yanit.end(JSON.stringify(govde)); };
  if (adres.pathname === '/') { yanit.writeHead(200, { 'content-type': 'text/html' }); return yanit.end(SAYFA); }
  if (adres.pathname.startsWith('/modul/')) {
    const dosya = new URL('../sohbet-modulu/' + adres.pathname.slice(7).replace(/[^a-z.-]/g, ''), import.meta.url);
    yanit.writeHead(200, { 'content-type': KANCALI[extname(dosya.pathname).slice(1)] || 'text/plain' });
    return yanit.end(await readFile(dosya));
  }
  if (adres.pathname === '/kod') { kodSayisi += 1; if (kodKopuk) return istek.socket.destroy(); return uyelik.size ? json(200, { kod: 'k' + kodSayisi }) : json(404, {}); }
  if (siteKapali) return istek.socket.destroy();
  if (adres.pathname.endsWith('redeem_code') && girisArizasi) return girisArizasi === 'kes' ? istek.socket.destroy() : json(girisArizasi, {});
  if (adres.pathname.endsWith('redeem_code')) { const b = 'b' + kodSayisi; oturumlar.add(b); return json(200, { message: { access_token: b } }); }
  const belirtec = (istek.headers.authorization || '').slice(7);
  if (!uyelik.size || !oturumlar.has(belirtec)) return json(403, {});
  if (adres.pathname.endsWith('get_all_channels')) return json(200, { message: { channels: [...uyelik].map((k) => ({ name: k, channel_name: k, workspace: 'Alan' })) } });
  if (adres.pathname.endsWith('get_messages')) {
    const kanal = adres.searchParams.get('channel_id');
    if (!uyelik.has(kanal)) return json(403, {});
    return json(200, { message: { messages: [{ name: 'm-' + kanal, owner: 'x', text: `<p>gizli ${kanal}</p>`, message_type: 'Text', creation: '2026-12-24 10:00:00' }] } });
  }
  return json(200, { message: [] });
});
await new Promise((tamam) => sunucu.listen(0, '127.0.0.1', tamam));
const ADRES = `http://127.0.0.1:${sunucu.address().port}/`;

let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not !== '' ? ' | ' + not : ''}`); };
const motor = process.argv[2] === 'webkit' ? webkit : chromium;
const tarayici = await motor.launch();
console.log('tarayici', motor.name(), tarayici.version());
async function ac(genislik = 390) {
  sifirla();
  const c = await tarayici.newContext({ viewport: { width: genislik, height: 700 } });
  const s = await c.newPage();
  // Sayfanın saati testte ilerletilir. Böylece 15 saniyelik döngü beklenmez.
  await s.clock.install();
  await s.goto(ADRES);
  await s.locator('[data-kanal="a-kanali"]').waitFor();
  return s;
}
const ilerlet = async (s, sn) => { for (let i = 0; i < sn; i += 1) { await s.clock.runFor(1000); await new Promise((r) => setTimeout(r, 25)); } };
const mesajVar = (s, kanal) => s.getByText(`gizli ${kanal}`).count();
const kanalVar = (s, kanal) => s.locator(`[data-kanal="${kanal}"]`).count();

for (const genislik of [320, 1100]) {
  const s = await ac(genislik);
  await s.locator('[data-kanal="a-kanali"]').click();
  await s.getByText('gizli a-kanali').waitFor();
  uyelik.delete('a-kanali');
  await ilerlet(s, 6);
  adim(`${genislik}: çıkarılan kişinin açık kanalı 6 saniyede kapandı`, (await mesajVar(s, 'a-kanali')) === 0);
  adim(`${genislik}: çıkarılan kanal listede yok, öteki kanal duruyor`, (await kanalVar(s, 'a-kanali')) === 0 && (await kanalVar(s, 'b-kanali')) === 1);
  adim(`${genislik}: kişi nedenini okuyor`, await s.getByRole('status').getByText('Bu kanal artık size açık değil.').isVisible().catch(() => false));
  await ilerlet(s, 30);
  adim(`${genislik}: kanal kapanınca art arda kod istenmedi`, kodSayisi <= 2, `${kodSayisi} kod`);
  await s.context().close();
}
{
  const s = await ac();
  await s.locator('[data-kanal="a-kanali"]').click();
  await s.getByText('gizli a-kanali').waitFor();
  uyelik.clear();
  await ilerlet(s, 6);
  adim('son kanaldan çıkarılan kişinin sohbeti kapandı', (await mesajVar(s, 'a-kanali')) === 0 && (await s.evaluate(() => window.gizlendi)) === 1);
  const once = kodSayisi;
  await ilerlet(s, 60);
  adim('kapanan sohbet yeni kod istemedi', kodSayisi === once, `${kodSayisi} kod`);
  await s.context().close();
}
{
  const s = await ac();
  await s.locator('[data-kanal="a-kanali"]').click();
  await s.getByText('gizli a-kanali').waitFor();
  oturumlar.clear();
  await ilerlet(s, 16);
  adim('oturumu biten kişi kanalında kaldı, tek yeni kod istendi', (await mesajVar(s, 'a-kanali')) === 1 && kodSayisi === 2, `${kodSayisi} kod`);
  siteKapali = true;
  await ilerlet(s, 20);
  adim('ağ kesilince ekran kapanmadı', (await mesajVar(s, 'a-kanali')) === 1 && (await s.evaluate(() => window.gizlendi)) === 0);
  await s.context().close();
}
{
  const s = await ac();
  await s.locator('[data-kanal="b-kanali"]').focus();
  uyelik.delete('a-kanali');
  await ilerlet(s, 16);
  adim('klavye odağı listedeyken de çıkarılan kanal düştü', (await kanalVar(s, 'a-kanali')) === 0);
  adim('odak aynı kanalda kaldı', await s.evaluate(() => document.activeElement?.dataset?.kanal === 'b-kanali'));
  await s.context().close();
}
for (const [ad, boz] of [['giriş 503', () => { girisArizasi = 503; }], ['giriş koptu', () => { girisArizasi = 'kes'; }], ['kod ucu koptu', () => { kodKopuk = true; }]]) {
  const s = await ac();
  await s.locator('[data-kanal="a-kanali"]').click();
  await s.getByText('gizli a-kanali').waitFor();
  await s.locator('.cs-kutu').fill('yarım yazı');
  boz();
  oturumlar.clear();
  await ilerlet(s, 32);
  const duruyor = async () => (await s.locator('.cs-kutu').inputValue({ timeout: 1000 }).catch(() => null)) === 'yarım yazı';
  adim(`${ad}: sohbet gizlenmedi, taslak durdu`, (await s.evaluate(() => window.gizlendi)) === 0 && await duruyor());
  // Tarayıcı kopan bağlantıyı kendisi de yeniden dener. Bu yüzden modülün isteği sayfada sayılır.
  const kodIstegi = await s.evaluate(() => window.kodIstegi);
  adim(`${ad}: kod 15 saniyede birden sık istenmedi`, kodIstegi <= 4, `${kodIstegi} istek`);
  girisArizasi = 0;
  kodKopuk = false;
  await ilerlet(s, 32);
  adim(`${ad}: sonraki yenileme oturumu açtı, taslak durdu`, oturumlar.size > 0 && (await mesajVar(s, 'a-kanali')) === 1 && await duruyor());
  uyelik.clear();
  await ilerlet(s, 6);
  adim(`${ad}: izin gerçekten kalkınca sohbet hemen kapandı`, (await mesajVar(s, 'a-kanali')) === 0 && (await s.evaluate(() => window.gizlendi)) === 1);
  await s.context().close();
}
await tarayici.close();
sunucu.close();
console.log(`TOPLAM ${gecen + kalan} adım, ${gecen} geçti, ${kalan} kaldı`);
process.exitCode = kalan ? 1 : 0;
