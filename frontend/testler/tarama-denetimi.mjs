// Dosya yüklenirken görünen virüs taraması bilgisinin denetimi. İzole tarayıcıda çalışır.
// Çalıştırma: node frontend/testler/tarama-denetimi.mjs [chromium|webkit]
//
// Sitenin ayarında gerçek bir ClamAV adresi bulunmalıdır (cronbi_chat_clamav).
// Virüs yerine EICAR deneme metni kullanılır. Bu metin zararsızdır, her tarayıcı program onu virüs sayar.
//
// Ortam değişkenleri: SOHBET_ADRESI, SOHBET_KISI, SOHBET_PAROLA, KANAL.
// RESIM_KLASORU yazılırsa ekran görüntüleri buraya kaydedilir.
import { createRequire } from 'node:module';
import { createServer, request as iste } from 'node:http';
import { join } from 'node:path';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motor = process.argv[2] === 'webkit' ? webkit : chromium;
const { SOHBET_ADRESI: ASIL = 'http://chat.localhost:8520', KANAL, RESIM_KLASORU: RESIM } = process.env;
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not ? ' | ' + not : ''}`); };
const gorunur = (yer, timeout = 12000) => yer.waitFor({ timeout }).then(() => true, () => false);

const SURUYOR = 'Virüs taraması yapılıyor', TEMIZ = 'Virüs bulunmadı';
const VIRUS = 'Virüs bulundu, dosya kaydedilmedi', YOK = 'Virüs taraması yapılamadı';
const eicar = ['X5O!P%@AP[4\\PZX54(P^)7CC)7}$', 'EICAR-STANDARD-', 'ANTIVIRUS-TEST-FILE!$H+H*'].join('');

/** Açılabilen, her seferinde farklı bir PDF. */
function pdf(dolgu = 0) {
  const parcalar = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R]/Count 1>>', '<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>'];
  let metin = `%PDF-1.4\n%${Math.random()}${'a'.repeat(dolgu)}\n`;
  const yerler = parcalar.map((p, i) => { const yer = metin.length; metin += `${i + 1} 0 obj${p}endobj\n`; return yer; });
  const tablo = metin.length;
  metin += `xref\n0 4\n0000000000 65535 f \n${yerler.map((y) => `${String(y).padStart(10, '0')} 00000 n \n`).join('')}trailer<</Size 4/Root 1 0 R>>\nstartxref\n${tablo}\n%%EOF`;
  return Buffer.from(metin);
}
// Frappe aynı kişinin aynı adlı iki dosyasını aynı anda alınca karıştırır. Bu yüzden her bölümün dosya adı ayrıdır.
const belge = (name, buffer = pdf()) => ({ name, mimeType: name.endsWith('pdf') ? 'application/pdf' : 'text/plain', buffer });

// Araya giren küçük sunucu, dosyanın tamamını alır ve yanıtı test izin verene kadar bekletir.
// Tarayıcının kendi araya girme yolu burada işe yaramaz, çünkü dosyayı hiç göndermeden bekletir.
const kapilar = new Map();
const SIRALI = 'sirali'; // bu işareti taşıyan yüklemeler sunucuya birer birer gider
let sira = Promise.resolve();
const araci = createServer(async (istek, yanit) => {
  if (istek.headers['x-deneme'] === SIRALI && istek.url.endsWith('/upload_file')) {
    const onceki = sira;
    sira = new Promise((t) => { yanit.on('close', t); });
    await onceki;
  }
  const asil = new URL(istek.url, ASIL);
  const giden = iste({ host: '127.0.0.1', port: asil.port, path: istek.url, method: istek.method, headers: istek.headers }, async (gelen) => {
    const kapi = istek.url.endsWith('/upload_file') && kapilar.get(istek.headers['x-deneme']);
    if (kapi) await kapi.acildi;
    if (kapi?.yerine) {
      gelen.resume();
      yanit.writeHead(kapi.yerine.status, { 'content-type': 'application/json', ...kapi.yerine.headers }).end(JSON.stringify(kapi.yerine.govde));
      return;
    }
    yanit.writeHead(gelen.statusCode, gelen.headers);
    gelen.pipe(yanit);
  });
  giden.on('error', () => yanit.destroy());
  istek.pipe(giden);
});
await new Promise((t) => araci.listen(0, '127.0.0.1', t));
const SOHBET = `http://${new URL(ASIL).hostname}:${araci.address().port}`;

const tarayici = await motor.launch();
const giris = await tarayici.newContext();
if (!(await giris.request.post(`${SOHBET}/api/method/login`, { form: { usr: process.env.SOHBET_KISI, pwd: process.env.SOHBET_PAROLA } })).ok()) throw new Error('giriş yapılamadı');
await giris.request.get(`${SOHBET}/raven`);
const oturum = await giris.storageState();

async function ac({ width = 390, height = 844, tema = 'light', hareketsiz = false } = {}) {
  const context = await tarayici.newContext({ storageState: oturum, viewport: { width, height }, colorScheme: tema, reducedMotion: hareketsiz ? 'reduce' : 'no-preference' });
  await context.addInitScript(() => localStorage.setItem('cronbi-bildirim-sonra', String(Date.now())));
  const page = await context.newPage();
  await page.goto(`${SOHBET}/raven/Helpdesk/${KANAL}`, { waitUntil: 'domcontentloaded' });
  await page.locator('form input[type=file][multiple]').first().waitFor({ state: 'attached', timeout: 25000 });
  await page.waitForFunction(() => window.cronbiTarama, null, { timeout: 8000 }).catch(() => {});
  return page;
}
const ekle = (page, ...dosyalar) => page.locator('form input[type=file][multiple]').first().setInputFiles(dosyalar);
/** Kutunun gösterdiği tarama yazısı. */
const yazilar = (page) => page.locator('form h4 + p').evaluateAll((p) => p.map((o) => getComputedStyle(o, '::after').content.replace(/^"|"$/g, '').replace('none', '')));
const bekleYazi = (page, metin, sira = 0) => page.waitForFunction(([m, s]) => {
  const o = document.querySelectorAll('form h4 + p')[s];
  return o && getComputedStyle(o, '::after').content.includes(m);
}, [metin, sira], { timeout: 12000 }).then(() => true, () => false);
/** Yanıtı bekletir ya da yerine başka yanıt verir. Dönen işlev yanıtı bırakır. */
async function beklet(page, yerine) {
  const ad = `kapi-${kapilar.size}`;
  let birak;
  kapilar.set(ad, { acildi: new Promise((t) => { birak = t; }), yerine });
  await page.context().setExtraHTTPHeaders({ 'x-deneme': ad });
  return birak;
}
const olc = (page) => page.locator('form h4 + p').first().evaluate((p) => {
  const yazi = getComputedStyle(p, '::after'), kutu = p.parentElement, cubuk = getComputedStyle(kutu, '::after');
  return {
    boy: parseFloat(yazi.fontSize), hareket: cubuk.animationName, egri: cubuk.animationTimingFunction, cubuk: cubuk.content !== 'none',
    tasma: document.documentElement.scrollWidth > innerWidth || p.scrollWidth > p.clientWidth + 1,
  };
});
const bolum = async (ad, is) => { try { await is(); } catch (hata) { adim(`${ad} bölümü sonuna kadar çalıştı`, false, hata.message.split('\n')[0]); } };

await Promise.all([
  bolum('temiz dosya', async () => {
    const page = await ac({ width: 320, height: 640 });
    const birak = await beklet(page);
    await ekle(page, belge('teklif.pdf'));
    adim('dosya gidince kutuda “Virüs taraması yapılıyor” yazar', await bekleYazi(page, SURUYOR));
    const o = await olc(page);
    adim('tarama sürerken çubuk hareket eder', o.cubuk && o.hareket !== 'none' && o.egri === 'cubic-bezier(0.65, 0, 0.35, 1)', JSON.stringify(o));
    adim('320 pikselde yazı en az 14 pikseldir ve taşmaz', o.boy >= 14 && !o.tasma, JSON.stringify(o));
    adim('ekran okuyucu taramayı duyar', await gorunur(page.getByRole('status').filter({ hasText: `teklif.pdf: ${SURUYOR}` })));
    adim('yanıt gelmeden “Virüs bulunmadı” yazmaz', !(await yazilar(page)).join().includes(TEMIZ));
    if (RESIM) await page.screenshot({ path: join(RESIM, `tarama-suruyor-${process.argv[2] || 'chromium'}.png`) });
    birak();
    adim('gerçek tarama bitince “Virüs bulunmadı” yazar', await bekleYazi(page, TEMIZ), (await yazilar(page)).join());
    adim('tarama bitince çubuk kalkar', !(await olc(page)).cubuk);
    if (RESIM) await page.screenshot({ path: join(RESIM, `tarama-temiz-${process.argv[2] || 'chromium'}.png`) });
    const once = await page.getByText('teklif', { exact: false }).count();
    await page.locator('form button[type=submit], form button[aria-label*="önder"]').last().click();
    adim('dosya kanala gönderilir', await page.waitForFunction(() => !document.querySelector('form h4 + p'), null, { timeout: 12000 }).then(() => true, () => false), `${once}`);
    await page.context().close();
  }),

  bolum('virüslü dosya', async () => {
    const page = await ac({ width: 1280, height: 800, tema: 'dark' });
    await ekle(page, belge('fatura.txt', Buffer.from(eicar)));
    adim('virüslü dosyada “Virüs bulundu, dosya kaydedilmedi” yazar', await bekleYazi(page, VIRUS), (await yazilar(page)).join());
    adim('sunucunun nedeni de ekranda çıkar', await gorunur(page.getByText('Bu dosyada virüs bulundu. Dosya kaydedilmedi.')));
    if (RESIM) await page.screenshot({ path: join(RESIM, `tarama-virus-${process.argv[2] || 'chromium'}.png`) });
    await page.context().close();
  }),

  bolum('taranamayan dosya', async () => {
    const page = await ac({ hareketsiz: true });
    const birak = await beklet(page, { status: 417, headers: { 'X-Cronbi-Chat-Scan': 'unavailable' }, govde: { exc_type: 'ScannerUnavailableError' } });
    await ekle(page, belge('hareketsiz.pdf'));
    await bekleYazi(page, SURUYOR);
    const o = await olc(page);
    adim('hareket azaltılınca çubuk durur, yazı kalır', o.hareket === 'none' && o.cubuk, JSON.stringify(o));
    birak();
    adim('tarama yapılamazsa bunu yazar', await bekleYazi(page, YOK), (await yazilar(page)).join());
    await page.context().close();
  }),

  bolum('sonucu bilinmeyen dosya', async () => {
    const page = await ac();
    const birak = await beklet(page, { status: 200, govde: { message: { name: 'a1', file_url: '/private/files/bilinmeyen.pdf', file_name: 'bilinmeyen.pdf', file_size: 300 } } });
    await ekle(page, belge('bilinmeyen.pdf'));
    await bekleYazi(page, SURUYOR);
    birak();
    await page.waitForFunction((m) => ![...document.querySelectorAll('form h4 + p')].some((p) => getComputedStyle(p, '::after').content.includes(m)), SURUYOR, { timeout: 8000 }).catch(() => {});
    adim('sunucu sonucu söylemezse ekran “temiz” demez', !(await yazilar(page)).join(''), (await yazilar(page)).join());
    await page.context().close();
  }),

  bolum('aynı adlı iki dosya', async () => {
    const page = await ac({ width: 768, height: 1024 });
    await page.context().setExtraHTTPHeaders({ 'x-deneme': SIRALI });
    await ekle(page, belge('ayni.txt', Buffer.from(`temiz ${Math.random()}`)), belge('ayni.txt', Buffer.from(eicar)));
    // Virüslü dosyanın kutusunda Raven'in kırmızı uyarı düğmesi, temiz dosyanınkinde silme düğmesi olur.
    const dogru = await page.waitForFunction(([temiz, virus]) => {
      const kutular = [...document.querySelectorAll('form h4 + p')].map((p) => [p.parentElement.parentElement.querySelector('button')?.title || '', getComputedStyle(p, '::after').content]);
      return kutular.length === 2 && kutular.filter(([ad, yazi]) => (/sil|kaldır|remove file/i.test(ad) && !/hata|error/i.test(ad) ? yazi.includes(temiz) : yazi.includes(virus))).length === 2
        && kutular.some(([, y]) => y.includes(temiz)) && kutular.some(([, y]) => y.includes(virus));
    }, [TEMIZ, VIRUS], { timeout: 12000 }).then(() => true, () => false);
    adim('aynı adlı iki dosyanın sonucu karışmaz', dogru, JSON.stringify(await page.locator('form h4 + p').evaluateAll((o) => o.map((p) => [p.parentElement.parentElement.querySelector('button')?.title, getComputedStyle(p, '::after').content]))));
    await page.context().close();
  }),

  bolum('kutusu kapanan dosya', async () => {
    const page = await ac({ width: 1280, height: 800 });
    const birakIlk = await beklet(page);
    await ekle(page, belge('kapanan.txt', Buffer.from(`temiz ${Math.random()}`)));
    await bekleYazi(page, SURUYOR);
    // Kişi başka kanala geçer ve aynı adlı, ama virüslü dosyayı ekler.
    await page.getByText('thoptan-istoc-crm').first().click();
    await page.waitForFunction(() => !document.querySelector('form h4 + p'), null, { timeout: 12000 });
    const birakIki = await beklet(page);
    await ekle(page, belge('kapanan.txt', Buffer.from(eicar)));
    await bekleYazi(page, SURUYOR);
    birakIlk();
    await page.waitForTimeout(1500);
    const once = (await yazilar(page)).join();
    adim('kapanan kutunun sonucu öteki dosyada görünmez', !once.includes(TEMIZ), once);
    birakIki();
    adim('ikinci dosya kendi sonucunu gösterir', await bekleYazi(page, VIRUS), (await yazilar(page)).join());
    await page.context().close();
  }),

  bolum('ekran okuyucu', async () => {
    const page = await ac();
    await ekle(page, belge('duyuru-bir.txt', Buffer.from(`temiz ${Math.random()}`)), belge('duyuru-iki.txt', Buffer.from(eicar)));
    const duyulan = await page.waitForFunction(([t, v]) => {
      const y = document.querySelector('.ct-duyuru')?.innerText || '';
      return y.includes(`duyuru-bir.txt: ${t}`) && y.includes(`duyuru-iki.txt: ${v}`);
    }, [TEMIZ, VIRUS], { timeout: 12000 }).then(() => true, () => false);
    adim('iki dosyanın sonucu da ekran okuyucuya gider', duyulan);
    await page.context().close();
  }),
]);

await tarayici.close();
araci.close();
console.log(`${gecen} geçti, ${kalan} kaldı`);
process.exit(kalan ? 1 : 0);
