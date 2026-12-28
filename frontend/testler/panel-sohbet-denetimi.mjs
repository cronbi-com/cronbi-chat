// Panel sohbetinin tarayıcı testi: dosya, seslenme, arama, düzenleme, silme ve tepki.
// Çalıştırma: node frontend/testler/panel-sohbet-denetimi.mjs [chromium|webkit]
// Sohbet sitesinin yerini sahte-sohbet.mjs tutar. Frappe gerekmez.
// KANIT=<klasör> verilirse ekran görüntüleri o klasöre yazılır.
import { createRequire } from 'node:module';
import { BEN, ornekKonusma, pngYap, sahteSohbetKur } from './sahte-sohbet.mjs';
const require = createRequire(process.env.PLAYWRIGHT_KOK || import.meta.url);
const { chromium, webkit } = require('@playwright/test');

const motorAdi = process.argv[2] === 'webkit' ? 'webkit' : 'chromium';
const KANIT = process.env.KANIT;
const SEKME = motorAdi === 'webkit' ? 'Alt+Tab' : 'Tab'; // Safari ailesi düğmeye Option+Tab ile gider.
let gecen = 0, kalan = 0;
const adim = (ad, ok, not = '') => { ok ? gecen++ : kalan++; console.log(`${ok ? 'GECTI' : 'KALDI'} | ${ad}${not !== '' ? ' | ' + not : ''}`); };
const site = await sahteSohbetKur();
const tarayici = await (motorAdi === 'webkit' ? webkit : chromium).launch();
console.log('tarayici', motorAdi, tarayici.version());

/** Beklenen durum gelirse doğru döner. Gelmezse test durmaz, adım kalır. */
const olur = async (is, sure = 4000) => {
  for (const son = Date.now() + sure; Date.now() < son; await new Promise((r) => setTimeout(r, 40))) {
    if (await Promise.resolve().then(is).catch(() => false)) return true;
  }
  return false;
};
const gorunur = (yer, sure = 4000) => yer.waitFor({ state: 'visible', timeout: sure }).then(() => true, () => false);

async function ac({ en = 390, boy = 700, hazirla = () => {}, kanal = 'destek', tema = 'acik', saat = false, bekle = true, ...ayar } = {}) {
  const d = site.sifirla();
  const ek = hazirla(d) || {};
  const c = await tarayici.newContext({ viewport: { width: en, height: boy }, locale: 'tr-TR', acceptDownloads: true, ...ayar });
  const s = await c.newPage();
  s.setDefaultTimeout(5000);
  const hatalar = [];
  // WebKit, CORS başlığı olmayan yanıtı sayfa hatası olarak da bildirir. O yanıtı test bilerek üretir.
  s.on('pageerror', (e) => /access control checks/.test(e) || hatalar.push(String(e).slice(0, 200)));
  if (saat) await s.clock.install();
  await s.goto(`${site.panelAdresi}/?tema=${tema}`);
  await s.locator(`[data-kanal="${kanal}"]`).click({ timeout: 15000 });
  if (bekle) await s.locator('.cs-mesajlar:not([aria-busy]) > li').first().waitFor();
  const kutu = s.locator('.cs-kutu');
  return {
    d, s, c, kutu, hatalar, ...ek,
    mesaj: (metin) => s.locator('.cs-mesaj', { hasText: metin }).last(),
    dugme: (ad, yer = s) => yer.getByRole('button', { name: ad, exact: true }),
    gonder: () => s.locator('.cs-gonder').click(),
    dosyaSec: (...dosyalar) => s.locator('input[type=file]').setInputFiles(dosyalar),
    son: (uc) => d.istekler.filter((i) => i.yontem.endsWith(uc)).at(-1)?.govde,
    say: (uc) => d.istekler.filter((i) => i.yontem.endsWith(uc)).length,
    cek: (ad) => (KANIT ? s.waitForTimeout(100).then(() => s.screenshot({ path: `${KANIT}/${motorAdi}-${ad}.png` })) : null),
    async bitir(ad) {
      const ihlal = await s.evaluate(() => window.ihlaller).catch(() => ['sayfa yok']);
      adim(`${ad}: sayfa hatası ve güvenlik kuralı ihlali yok`, !hatalar.length && !ihlal.length, [...hatalar, ...ihlal].slice(0, 2).join(' || '));
      await c.close();
    },
  };
}
const dosya = (name, buffer, mimeType = 'application/octet-stream') => ({ name, mimeType, buffer: Buffer.from(buffer) });
/** Öğe ekranda ve üstü örtülmemiş mi? `kaydir` doğruysa önce öğeye kaydırılır. */
const gorundu = async (yer, kaydir) => {
  if (kaydir) await yer.evaluate((e) => e.scrollIntoView({ block: 'nearest' }));
  return yer.evaluate((e) => {
    const k = e.getBoundingClientRect(), ust = document.elementFromPoint(k.left + k.width / 2, k.top + k.height / 2);
    return k.top >= -0.5 && k.bottom <= innerHeight + 0.5 && Boolean(ust) && (e.contains(ust) || ust.contains(e));
  }).catch(() => false);
};
const odakta = (yer) => yer.evaluate((e) => e === document.activeElement).catch(() => false);

// PARCA=1/3 verilirse bölümlerin üçte biri çalışır. Böylece test birkaç süreçte koşulabilir.
const [PARCA, PARCALAR] = (process.env.PARCA || '1/1').split('/').map(Number);
let bolumNo = 0;
/** Bir bölüm çökerse öteki bölümler yine çalışır. */
async function bolum(ad, is) {
  const bas = performance.now();
  if (bolumNo++ % PARCALAR !== PARCA - 1) return;
  if (process.env.YALNIZ && !ad.includes(process.env.YALNIZ)) return;
  try { await is(); } catch (hata) { adim(`${ad}: bölüm tamamlandı`, false, String(hata).split('\n')[0].slice(0, 200)); }
  if (process.env.SURE) console.log(`SURE | ${ad} | ${Math.round(performance.now() - bas)} ms`);
}

await bolum('dosya gönderme', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d } = p;
  await p.dosyaSec(dosya('bir.pdf', '%PDF-1 a'), dosya('iki <img src=x onerror=window.kotu=1>.txt', 'b'), dosya('uc.png', pngYap(320, 200), 'image/png'));
  adim('dosya: üç dosya göndermeden önce kutuda göründü', (await s.locator('.cs-dosya-satiri').count()) === 3 && d.yuklemeler.length === 0);
  adim('dosya: seçilen resmin küçük önizlemesi göründü', await olur(() => s.locator('.cs-dosya-resim').evaluate((r) => r.naturalWidth > 0)));
  await p.dugme('Çıkar: bir.pdf').click();
  adim('dosya: “Çıkar” dosyayı listeden aldı', (await s.locator('.cs-dosya-satiri').count()) === 2);
  await p.kutu.fill('Açıklama <b>düz</b>\nikinci satır');
  await p.gonder();
  adim('dosya: iki dosya sırayla gitti ve liste boşaldı', await olur(async () => d.yuklemeler.length === 2 && (await s.locator('.cs-dosya-satiri').count()) === 0));
  const [ilk, ikinci] = d.yuklemeler;
  adim('dosya: her dosya özel olarak gönderildi', [ilk, ikinci].every((y) => y?.is_private === '1' && y.folder === 'Home' && y.compressImages === '0' && y.channelID === 'destek'), JSON.stringify({ ...ilk, file: ilk?.file?.ad }));
  adim('dosya: yazı ilk dosyanın açıklaması oldu', ilk?.caption === '<p>Açıklama &lt;b&gt;düz&lt;/b&gt;<br>ikinci satır</p>' && ikinci?.caption === undefined, ilk?.caption);
  adim('dosya: kutu boşaldı', (await p.kutu.inputValue()) === '');
  const kart = p.mesaj('Açıklama');
  adim('dosya: mesajda ad ve açıklama göründü', await gorunur(kart.locator('.cs-dosya-ad', { hasText: 'iki <img' })) && (await kart.locator('.cs-mesaj-govde').innerText()).includes('<b>düz</b>'));
  adim('dosya: dosya adındaki HTML çalışmadı', await s.evaluate(() => !window.kotu && !document.querySelector('.cs-dosya-ad img')));
  adim('dosya: gönderilen resim mesajda çizildi', await olur(() => s.locator('.cs-mesaj').last().locator('img.cs-resim').evaluate((r) => r.naturalWidth === 320 && r.src.startsWith('data:image/png'))));
  await p.mesaj('Merhaba').locator('.cs-yanitla').click();
  await p.dosyaSec(dosya('yanit.txt', 'x'));
  await p.gonder();
  adim('dosya: yanıt olarak gönderilen dosya yanıtı taşıdı', await olur(() => d.yuklemeler[2]?.is_reply === '1' && d.yuklemeler[2].linked_message === p.eski.name) && d.yuklemeler[2].caption === undefined);
  adim('dosya: yanıt şeridi kapandı', (await s.locator('.cs-yanit-seridi').count()) === 0);
  await p.bitir('dosya');
});

await bolum('dosya hataları', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d } = p;
  const satir = (ad) => s.locator('.cs-dosya-satiri', { hasText: ad });
  for (const [ad, yazi] of [
    ['virus.exe', 'Bu dosyada virüs bulundu. Dosya gönderilmedi.'], ['tarayici.txt', 'Virüs taraması şu anda yapılamıyor.'],
    ['bozuk.pdf', 'Sunucu bu dosyayı kabul etmedi.'], ['sinir.bin', 'Dosya çok büyük. Dosya gönderilmedi.'], ['corssuz.bin', 'Dosya gitmiş olabilir. Önce mesajlara bakın.'],
  ]) {
    await p.dosyaSec(dosya(ad, 'x'));
    if (ad === 'bozuk.pdf') await p.kutu.fill('Kaybolmasın');
    await p.gonder();
    adim(`dosya hatası: ${ad} nedenini yazdı`, await olur(async () => (await satir(ad).innerText()).includes(yazi)));
  }
  adim('dosya hatası: hatalı beş dosya da listede duruyor', (await s.locator('.cs-dosya-satiri').count()) === 5);
  adim('dosya hatası: hata oturumu yenilemedi ve sohbeti kapatmadı', d.kodSayisi === 1 && (await s.evaluate(() => window.gizlendi)) === 0);
  await p.dugme('Çıkar: bozuk.pdf').click();
  adim('dosya hatası: çıkarılan dosyanın yazısı kutuya döndü', (await p.kutu.inputValue()) === 'Kaybolmasın');
  await p.kutu.fill('');
  adim('dosya hatası: virüslü ve büyük dosyada “Yeniden dene” yok', (await p.dugme('Yeniden dene: virus.exe').count()) === 0 && (await p.dugme('Yeniden dene: sinir.bin').count()) === 0 && (await p.dugme('Yeniden dene: corssuz.bin').count()) === 1);
  adim('dosya hatası: listenin üstünde sayı var', (await s.locator('.cs-dosya-sayisi').innerText().catch(() => '')) === '4 dosya, 4 hatalı');
  d.ariza.upload_file_with_message = () => ({ durum: 200, govde: { message: {} } });
  await p.dugme('Yeniden dene: tarayici.txt').click();
  adim('dosya hatası: “Yeniden dene” dosyayı gönderdi', await olur(async () => (await satir('tarayici.txt').count()) === 0));
  delete d.ariza.upload_file_with_message;
  d.oturumlar.clear();
  await p.dosyaSec(dosya('oturum.txt', 'x'));
  await p.gonder();
  adim('dosya hatası: biten oturum bir kez yenilendi ve dosya gitti', await olur(() => d.mesajlar.some((m) => m.content === 'oturum.txt')) && d.kodSayisi === 2, `${d.kodSayisi} kod`);
  const once = d.istekler.length;
  await s.evaluate(() => {
    const t = new DataTransfer();
    const buyuk = new File(['x'], 'dev.zip');
    Object.defineProperty(buyuk, 'size', { value: 26 * 1024 * 1024 });
    Object.defineProperty(t, 'x', { value: 1 });
    const girdi = document.querySelector('input[type=file]');
    Object.defineProperty(girdi, 'files', { value: [buyuk], configurable: true });
    girdi.dispatchEvent(new Event('change'));
    delete girdi.files;
  });
  adim('dosya hatası: 25 MB üstü dosya gönderilmeden reddedildi', (await satir('dev.zip').innerText()).includes('En çok 25 MB') && (await p.dugme('Yeniden dene: dev.zip').count()) === 0);
  await p.gonder();
  adim('dosya hatası: büyük dosya için yükleme isteği çıkmadı', !d.istekler.slice(once).some((i) => i.yontem.includes('upload')));
  await p.bitir('dosya hataları');
});

await bolum('yükleme sürerken', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d } = p;
  let birak;
  d.okumaBeklesin = new Promise((r) => { birak = r; });
  await p.dosyaSec(dosya('uzun.bin', Buffer.alloc(20 * 1024 * 1024)), dosya('sonraki.txt', 'x'));
  await p.kutu.fill('Büyük dosya');
  await p.gonder();
  const satir = s.locator('.cs-dosya-satiri', { hasText: 'uzun.bin' });
  adim('yükleme: ilerleme yüzdesi göründü', await olur(async () => /Gönderiliyor: %\d+/.test(await satir.innerText())));
  adim('yükleme: ikinci dosya sırada bekliyor', (await s.locator('.cs-dosya-satiri', { hasText: 'sonraki.txt' }).innerText()).includes('Sırada bekliyor.'));
  await s.locator('.cs-geri').click();
  await s.locator('[data-kanal="satis"]').click();
  adim('yükleme: başka kanalda bu yükleme görünmüyor', (await s.locator('.cs-dosya-satiri').count()) === 0);
  await s.locator('.cs-geri').click();
  await s.locator('[data-kanal="destek"]').click();
  adim('yükleme: kanala dönünce yükleme yerinde duruyor', await gorunur(satir));
  await p.dugme('İptal: uzun.bin gönderilmesin').click();
  adim('yükleme: iptal edilen dosya listeden çıktı, yazısı kutuya döndü', (await satir.count()) === 0 && (await p.kutu.inputValue()) === 'Büyük dosya');
  birak();
  d.okumaBeklesin = null;
  adim('yükleme: sıradaki dosya kendi kanalına gitti', await olur(() => d.mesajlar.some((m) => m.content === 'sonraki.txt' && m.channel_id === 'destek')) && !d.mesajlar.some((m) => m.content === 'uzun.bin'));
  let bitir;
  d.ariza.upload_file_with_message = () => new Promise((r) => { bitir = () => r(undefined); });
  await p.kutu.fill('');
  await p.dosyaSec(dosya('denetim.txt', 'x'));
  await p.gonder();
  adim('yükleme: baytlar gidince “denetleniyor” yazdı', await gorunur(s.locator('.cs-dosya-durum', { hasText: 'Dosya denetleniyor ve kaydediliyor.' })));
  await p.dugme('İptal: denetim.txt gönderilmesin').click();
  adim('yükleme: geç iptalde görünür uyarı çıktı', await gorunur(s.locator('.cs-uyari', { hasText: 'Dosya gitmiş olabilir. Mesajlara bakın.' }), 1500));
  bitir?.();
  await olur(async () => (await s.locator('.cs-dosya-satiri').count()) === 0);
  d.okumaBeklesin = new Promise((r) => { birak = r; });
  await p.dosyaSec(dosya('kapanan.bin', Buffer.alloc(20 * 1024 * 1024)));
  await p.gonder();
  await gorunur(s.locator('.cs-dosya-durum', { hasText: 'Gönderiliyor' }));
  await s.evaluate(() => window.baglanti.kaldir());
  birak();
  await s.waitForTimeout(150);
  adim('yükleme: modül kaldırılınca yükleme durdu', !d.mesajlar.some((m) => m.content === 'kapanan.bin') && (await s.locator('.cronbi-sohbet').count()) === 0);
  await p.bitir('yükleme');
});

await bolum('yapıştırma ve bırakma', async () => {
  const p = await ac();
  const { s } = p;
  const olay = (tur, secici, dosyalar, turler = {}) => s.evaluate(([tur, secici, dosyalar, turler]) => {
    const t = new DataTransfer();
    for (const ad of dosyalar) t.items.add(new File(['x'], ad, { type: 'text/plain' }));
    for (const [k, v] of Object.entries(turler)) t.setData(k, v);
    const o = new Event(tur, { bubbles: true, cancelable: true });
    Object.defineProperty(o, tur === 'paste' ? 'clipboardData' : 'dataTransfer', { value: t });
    document.querySelector(secici).dispatchEvent(o);
    return o.defaultPrevented;
  }, [tur, secici, dosyalar, turler]);
  adim('yapıştırma: dosya listeye eklendi', (await olay('paste', '.cs-kutu', ['pano.txt'])) && (await s.locator('.cs-dosya-satiri').count()) === 1);
  adim('yapıştırma: tablodan gelen yazı dosya sayılmadı', !(await olay('paste', '.cs-kutu', ['tablo.png'], { 'text/plain': 'a', 'text/html': '<b>a</b>' })) && (await s.locator('.cs-dosya-satiri').count()) === 1);
  await olay('dragover', '.cs-mesajlar', ['a.txt']);
  adim('bırakma: bırakılacak yer göründü', await olur(() => s.locator('.cs-birak').evaluate((e) => getComputedStyle(e).opacity === '1')));
  await olay('drop', '.cs-mesajlar', ['a.txt', 'b.txt']);
  adim('bırakma: iki dosya eklendi ve yüzey kapandı', (await s.locator('.cs-dosya-satiri').count()) === 3 && await olur(() => s.locator('.cs-birak').evaluate((e) => getComputedStyle(e).visibility === 'hidden')));
  await p.bitir('yapıştırma');
});

await bolum('dosya alma', async () => {
  const p = await ac({
    hazirla: (d) => {
      const o = ornekKonusma(d);
      d.dosyaMesaji('kotu.svg', Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" onload="window.kotu=1"/>'), { message_type: 'Image' });
      d.dosyaMesaji('sayfa.html', Buffer.from('<script>window.kotu=1</script>'));
      d.dosyaMesaji('agir.png', pngYap(64, 64), { file_size: 7.2 * 1024 * 1024, thumbnail_width: 320, thumbnail_height: 200 });
      return o;
    },
  });
  const { s, d } = p;
  const okunan = () => d.istekler.filter((i) => i.yontem.endsWith('files.read')).map((i) => i.sorgu.message);
  adim('resim: resim olmayan “resim” çizilmedi, dosya olarak göründü', await gorunur(s.locator('.cs-dosya', { hasText: 'kotu.svg' })) && await s.evaluate(() => !window.kotu));
  adim('resim: 5 MB üstü resim kendiliğinden inmedi', !okunan().includes(d.mesajlar.at(-1).name) && await gorunur(s.getByRole('button', { name: /Resmi göster \(7,2 MB\)/ })));
  const [inen] = await Promise.all([s.waitForEvent('download'), p.dugme('İndir: sayfa.html').click()]);
  adim('indirme: HTML dosyası açılmadı, indi', inen.suggestedFilename() === 'sayfa.html' && p.c.pages().length === 1 && await s.evaluate(() => !window.kotu));
  const kartlar = p.mesaj('fiyat teklifi');
  adim('dosya: açıklamasız dosyada ad bir kez yazıldı', ((await kartlar.innerText()).match(/fiyat teklifi/g) || []).length === 1);
  const [pdf] = await Promise.all([s.waitForEvent('download'), kartlar.getByRole('button', { name: /^İndir/ }).click()]);
  adim('indirme: PDF doğru adla indi', pdf.suggestedFilename() === 'Aralık ayı fiyat teklifi uzun adlı belge.pdf', pdf.suggestedFilename());
  // Arıza yalnız bu dosyadadır. Kaydırma sırasında üstteki resim de istenebilir.
  const sayfa = d.mesajlar.find((m) => m.content === 'sayfa.html').name;
  d.ariza['panel.files.read'] = (g) => (g.message === sayfa ? { durum: 404, govde: { exc_type: 'DoesNotExistError' } } : undefined);
  await p.dugme('İndir: sayfa.html').click();
  adim('indirme: kalkan dosya anlaşılır yazı verdi', await gorunur(s.getByText('Bu dosya artık açılamıyor.')));
  d.ariza['panel.files.read'] = (g) => (g.message === sayfa ? 'kes' : undefined);
  await p.dugme('İndir: sayfa.html').click();
  adim('indirme: ağ hatası yeniden denenebiliyor', await gorunur(s.getByText('Dosya indirilemedi. Yeniden deneyin.')));
  delete d.ariza['panel.files.read'];
  const resimMesaji = p.mesaj('Rafın son hâli');
  await resimMesaji.scrollIntoViewIfNeeded();
  const resim = resimMesaji.getByRole('button', { name: /^Resmi büyüt/ });
  adim('resim: görünen resim çizildi', await gorunur(resim));
  await resim.focus();
  await s.keyboard.press('Enter');
  const pencere = s.locator('dialog.cs-buyuk');
  adim('resim: büyük görünüm açıldı, odak “Kapat”ta', await gorunur(pencere) && await odakta(p.dugme('Kapat', pencere)));
  const [buyuk] = await Promise.all([s.waitForEvent('download'), p.dugme('İndir', pencere).click()]);
  adim('resim: büyük görünümden indi', buyuk.suggestedFilename().normalize('NFC') === 'Depo rafı çizimi.png', buyuk.suggestedFilename());
  await s.keyboard.press('Escape');
  adim('resim: Escape kapattı, odak resme döndü', await olur(async () => !(await pencere.evaluate((e) => e.open)) && (await odakta(resim))));
  await p.bitir('dosya alma');
});

await bolum('seslenme', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  const liste = s.locator('.cs-seslenme-secimi');
  const satirlar = liste.getByRole('option');
  const acik = () => liste.evaluate((e) => e.dataset.acik === 'evet');
  await kutu.click();
  await kutu.pressSequentially('@');
  await gorunur(satirlar.first());
  const adlar = await satirlar.allInnerTexts();
  adim('seslenme: takım ucu yokken kişiler listelendi', adlar.join('|') === 'Çağrı Uzunsoyadlıoğlu Karamanlı|Işıl Şahin|İsmail Öz', adlar.join('|'));
  adim('seslenme: listede e-posta adresi yok', !(await liste.innerText()).includes('@ornek'));
  adim('seslenme: takım isteği oturumu yenilemedi', d.kodSayisi === 1 && (await s.evaluate(() => window.gizlendi)) === 0);
  await kutu.pressSequentially('isil');
  adim('seslenme: düz harfle “Işıl” bulundu', await olur(async () => (await satirlar.allInnerTexts()).join() === 'Işıl Şahin'));
  adim('seslenme: kutu combobox oldu', (await kutu.getAttribute('role')) === 'combobox' && Boolean(await kutu.getAttribute('aria-activedescendant')));
  await s.keyboard.press('Enter');
  adim('seslenme: Enter kişiyi yazdı, mesajı göndermedi', (await kutu.inputValue()) === '@Işıl Şahin ' && p.say('send_message') === 0 && !(await acik()) && (await kutu.getAttribute('role')) === null);
  await kutu.pressSequentially('a@b ali@ornek.test /ürün kal');
  await gorunur(s.locator('.urun-secimi:not(.cs-seslenme-secimi) .us-satir'));
  adim('seslenme: e-posta listeyi açmadı, yalnız ürün listesi açık', !(await acik()));
  await s.keyboard.press('Enter');
  await kutu.pressSequentially('@isma');
  await gorunur(satirlar.first());
  adim('seslenme: aynı anda tek liste açık', (await s.locator('.urun-secimi[data-acik="evet"]').count()) === 1);
  await s.keyboard.press('Escape');
  adim('seslenme: Escape listeyi kapattı, yazı durdu', !(await acik()) && (await kutu.inputValue()).endsWith('@isma'));
  await p.gonder();
  await olur(() => p.say('send_message') === 1);
  adim('seslenme: gönderilen HTML kişiyi ve ürünü taşıyor', p.son('send_message')?.text === '<p><span class="mention" data-type="userMention" data-id="isil@ornek.test" data-label="Işıl Şahin">@Işıl Şahin</span> a@b ali@ornek.test <a href="https://ornek.test/urun/1">Kırmızı Kalem (KLM-1)</a> @isma</p>', p.son('send_message')?.text);
  adim('seslenme: gönderilen ad mesajda vurgulu', await gorunur(p.mesaj('ali@ornek.test').locator('.cs-seslenme', { hasText: '@Işıl Şahin' })));
  await kutu.fill('');
  await kutu.pressSequentially('＠cagri');
  await gorunur(satirlar.first());
  await satirlar.first().click();
  await kutu.press('Backspace');
  await kutu.press('Backspace');
  await s.keyboard.press('Escape');
  await p.gonder();
  await olur(() => p.say('send_message') === 2);
  adim('seslenme: adı bozulan kişi düz yazı olarak gitti', p.son('send_message')?.text === '<p>@Çağrı Uzunsoyadlıoğlu Karamanl</p>', p.son('send_message')?.text);
  adim('seslenme: kişiye yapılan seslenme yazıyla da belli', await gorunur(p.mesaj('çizime bakabilir').getByText('Size seslenildi')));
  await p.bitir('seslenme');
});

await bolum('takım', async () => {
  const p = await ac({ hazirla: (d) => { d.takimUcu = 'var'; d.mesaj({ text: '<p><span data-type="teamMention" data-id="devs">@devs</span> bakın</p>' }); d.mesaj({ text: '<p><span data-type="teamMention" data-id="satis">@satis</span> size değil</p>' }); } });
  const { s, kutu } = p;
  adim('takım: kişinin takımına seslenme yazıyla belli', await gorunur(p.mesaj('bakın').getByText('Takımınıza seslenildi')));
  adim('takım: başka takım kişiye seslenme sayılmadı', (await p.mesaj('size değil').locator('.cs-bana').count()) === 0 && (await p.mesaj('size değil').locator('.cs-seslenme').count()) === 1);
  await kutu.click();
  await kutu.pressSequentially('@yaz');
  adim('takım: öteki adıyla bulundu', await gorunur(s.getByRole('option', { name: /@devs.*Takım: Ada Geliştirici, Işıl Şahin/s })));
  await s.keyboard.press('Tab');
  await kutu.pressSequentially('selam');
  await p.gonder();
  await olur(() => p.say('send_message') === 1);
  adim('takım: metne düz @devs yazıldı', p.son('send_message')?.text === '<p>@devs selam</p>', p.son('send_message')?.text);
  const benim = p.mesaj('selam');
  await p.dugme('Diğer', benim).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  await kutu.press('End');
  await kutu.pressSequentially('!');
  await p.gonder();
  await olur(() => p.say('messages.edit') === 1);
  adim('takım: düzenlemede takım düz yazı olarak döndü', p.son('messages.edit')?.text === '<p>@devs selam!</p>', p.son('messages.edit')?.text);
  await p.bitir('takım');
});

await bolum('arama', async () => {
  const p = await ac({ saat: true,
    hazirla: (d) => {
      const kok = d.mesaj({ text: '<p>Dizinin ana mesajı</p>', is_thread: 1 });
      const eski = d.mesaj({ text: '<p>KIRMIZI kalem &lt;img src=x onerror=window.kotu=1&gt;</p>', creation: '2026-11-02 09:12:00.000000' });
      for (let i = 0; i < 90; i += 1) d.mesaj({ text: `<p>Dolgu mesajı ${i}</p>` });
      const dizi = d.mesaj({ channel_id: kok.name, text: '<p>dizideki kırmızı not</p>' });
      return { kok, eski, dizi };
    },
  });
  const { s, d } = p;
  await s.locator('.cs-geri').click();
  const girdi = s.getByRole('searchbox', { name: 'Mesajlarda ara' });
  await girdi.click();
  await girdi.pressSequentially('k');
  adim('arama: tek harfte ne yapılacağı yazıyor, istek çıkmadı', await gorunur(s.getByText('En az iki harf yazın.')) && p.say('messages.search') === 0);
  await girdi.pressSequentially('ırmızı');
  const sonuclar = s.locator('.cs-sonuc');
  adim('arama: iki sonuç, en yeni önce', await olur(async () => (await sonuclar.count()) === 2) && (await sonuclar.first().innerText()).includes('konu dizisi'));
  adim('arama: hızlı yazınca tek istek çıktı', p.say('messages.search') <= 2, `${p.say('messages.search')} istek`);
  adim('arama: sonuçta kanal, kişi, gün ve vurgu var', /destek[\s\S]*Işıl Şahin, 2 Kasım[\s\S]*09:12/.test(await sonuclar.nth(1).innerText()) && (await sonuclar.nth(1).locator('mark').innerText()) === 'KIRMIZI');
  adim('arama: sonuçtaki HTML çalışmadı', await s.evaluate(() => !window.kotu && !document.querySelector('.cs-sonuc img')));
  await sonuclar.nth(1).click();
  const bulunan = p.mesaj('KIRMIZI kalem');
  const ortada = () => bulunan.evaluate((e) => { const l = e.closest('.cs-mesajlar').getBoundingClientRect(), k = e.getBoundingClientRect(); return k.top >= l.top && k.bottom <= l.bottom; });
  adim('arama: eski mesaj açıldı, görünüyor, vurgulandı ve odaklandı', await olur(ortada) && (await bulunan.getAttribute('data-aranan')) === 'evet' && await odakta(bulunan));
  adim('arama: eski mesajlara bakıldığı yazıyor', await gorunur(s.getByText('Eski mesajlara bakıyorsunuz')));
  const yenileme = p.say('get_messages');
  await s.clock.runFor(5400);
  await olur(() => p.say('get_messages') > yenileme);
  await s.waitForTimeout(150);
  adim('arama: yenileme son mesajlara atlatmadı', await ortada() && (await p.mesaj('Dolgu mesajı 89').count()) === 0);
  await p.dugme('Son mesajlara dön').click();
  adim('arama: “Son mesajlara dön” listeyi sona götürdü', await gorunur(p.mesaj('Dolgu mesajı 89')) && (await s.getByText('Eski mesajlara bakıyorsunuz').isHidden()));
  await s.locator('.cs-geri').click();
  adim('arama: geri dönünce sonuçlar ve odak yerinde', await odakta(sonuclar.nth(1)));
  await sonuclar.nth(1).click();
  await olur(ortada);
  await p.kutu.fill('yeni yazı');
  await p.gonder();
  adim('arama: gönderince son mesajlara dönüldü', await gorunur(p.mesaj('yeni yazı')) && (await s.getByText('Eski mesajlara bakıyorsunuz').isHidden()));
  await s.locator('.cs-geri').click();
  await sonuclar.first().click();
  adim('arama: dizideki mesaj dizide açıldı', await gorunur(p.mesaj('dizideki kırmızı not')) && (await s.locator('.cs-konusma .cs-baslik').first().innerText()) === 'Konu dizisi');
  await s.locator('.cs-geri').click();
  adim('arama: diziden geri dönünce kanal açıldı', await olur(async () => (await s.locator('.cs-konusma .cs-baslik').first().innerText()) === 'destek'));
  await s.locator('.cs-geri').click();
  d.mesajlar = d.mesajlar.filter((m) => m.name !== p.eski.name);
  await sonuclar.nth(1).click();
  adim('arama: silinen mesaj anlaşılır yazı verdi', await gorunur(s.getByText('Aradığınız mesaj bulunamadı. Mesaj silinmiş olabilir.')) && await gorunur(p.mesaj('Dolgu mesajı 89')));
  await s.locator('.cs-geri').click();
  d.ariza['panel.messages.search'] = () => ({ durum: 429, govde: {} });
  await girdi.fill('defter');
  adim('arama: sık arama uyarısı', await gorunur(s.getByText('Çok sık arama yaptınız. Bir dakika sonra yeniden deneyin.')));
  d.ariza['panel.messages.search'] = () => ({ durum: 500, govde: {} });
  await girdi.fill('defterim');
  await gorunur(p.dugme('Yeniden dene'));
  delete d.ariza['panel.messages.search'];
  await p.dugme('Yeniden dene').click();
  adim('arama: hatadan sonra “Yeniden dene” çalıştı, boş sonuç yazdı', await gorunur(s.getByText('Bu yazıyla eşleşen mesaj bulunamadı.')));
  d.aramaSiniri = 5;
  d.ariza['panel.messages.search'] = (g) => (g.text === 'dolgu' ? new Promise((r) => { setTimeout(() => r(undefined), 700); }) : undefined);
  await girdi.fill('dolgu');
  await s.waitForTimeout(330);
  await girdi.fill('dolgu mesajı');
  adim('arama: çok sonuçta not göründü', await gorunur(s.getByText('Yalnız en yeni sonuçlar görünüyor.')) && (await sonuclar.count()) === 5);
  await girdi.press('Escape');
  adim('arama: Escape aramayı temizledi, kanallar geri geldi', (await girdi.inputValue()) === '' && await s.locator('[data-kanal="destek"]').isVisible() && await odakta(girdi));
  await p.bitir('arama');
});

await bolum('düzenleme', async () => {
  const p = await ac({ hazirla: (d) => { const o = ornekKonusma(d); const bicimli = d.mesaj({ owner: BEN, text: '<p>Bu <strong>kalın</strong> yazı</p>' }); return { ...o, bicimli }; } });
  const { s, d, kutu } = p;
  adim('düzenleme: başkasının mesajında “Diğer” yok', (await p.dugme('Diğer', p.mesaj('çizime bakabilir')).count()) === 0 && (await p.dugme('Diğer', p.mesaj('Teşekkürler')).count()) === 1);
  await kutu.fill('yarım taslak');
  const duzenle = async (yer) => { await p.dugme('Diğer', yer).click(); await s.getByRole('menuitem', { name: 'Düzenle' }).click(); };
  await duzenle(p.mesaj('Bu kalın yazı'));
  adim('düzenleme: özel biçimli mesaj bozulmadan reddedildi', await gorunur(s.getByText('Bu mesajda özel biçim var. Mesajı sohbet sitesinde düzenleyin.')) && (await kutu.inputValue()) === 'yarım taslak');
  await duzenle(p.mesaj('Teşekkürler'));
  adim('düzenleme: kip açıldı, metin kutuda, odak kutuda', await gorunur(s.getByText('Mesajı düzenliyorsunuz')) && (await kutu.inputValue()) === 'Teşekkürler @Işıl Şahin, Kırmızı Kalem (KLM-1) fiyatını ekliyorum.' && await odakta(kutu) && (await s.locator('.cs-gonder').innerText()) === 'Kaydet');
  adim('düzenleme: dosya ekleme kapalı', await p.dugme('Dosya ekle').isDisabled());
  await s.keyboard.press('Escape');
  adim('düzenleme: Escape vazgeçirdi, yarım taslak geri geldi', (await kutu.inputValue()) === 'yarım taslak' && (await s.getByText('Mesajı düzenliyorsunuz').count()) === 0);
  await duzenle(p.mesaj('Teşekkürler'));
  await kutu.press('End');
  await kutu.pressSequentially(' Hemen.');
  d.ariza['panel.messages.edit'] = () => ({ durum: 500, govde: {} });
  await p.gonder();
  adim('düzenleme: hata yazıyı kaybettirmedi', await gorunur(s.getByText('Değişiklik kaydedilemedi. Yeniden deneyin.')) && (await kutu.inputValue()).endsWith('Hemen.'));
  delete d.ariza['panel.messages.edit'];
  await p.gonder();
  await olur(() => p.benim.is_edited === 1);
  adim('düzenleme: seslenme ve bağlantı korundu', p.benim.text === '<p>Teşekkürler <span class="mention" data-type="userMention" data-id="isil@ornek.test" data-label="Işıl Şahin">@Işıl Şahin</span>, <a href="https://ornek.test/urun/1">Kırmızı Kalem (KLM-1)</a> fiyatını ekliyorum. Hemen.</p>', p.benim.text);
  adim('düzenleme: mesajda “düzenlendi” yazıyor, taslak geri geldi', await gorunur(p.mesaj('Hemen.').getByText('düzenlendi')) && (await kutu.inputValue()) === 'yarım taslak');
  await duzenle(p.mesaj('Hemen.'));
  await kutu.press('End');
  await kutu.pressSequentially(' İki.');
  await p.gonder();
  adim('düzenleme: ikinci düzenleme de ekrana yansıdı', await gorunur(p.mesaj('Hemen. İki.')));
  await duzenle(p.mesaj('Hemen. İki.'));
  await kutu.fill('  ');
  await p.gonder();
  adim('düzenleme: boş mesaj kaydedilmedi', await gorunur(s.getByText('Mesaj boş kaydedilemez.')) && p.say('messages.edit') === 3);
  await p.dugme('Düzenlemekten vazgeç').click();
  await p.bitir('düzenleme');
});

await bolum('silme', async () => {
  const p = await ac({ saat: true, hazirla: (d) => { const o = ornekKonusma(d); const dizili = d.mesaj({ owner: BEN, text: '<p>Dizili mesajım</p>', is_thread: 1 }); const son = d.mesaj({ text: '<p>En son mesaj</p>' }); return { ...o, dizili, son }; } });
  const { s, d } = p;
  const pencere = s.locator('dialog.cs-pencere:not(.cs-buyuk)');
  const silmeyiAc = async (metin) => { await p.dugme('Diğer', p.mesaj(metin)).click(); await s.getByRole('menuitem', { name: 'Sil' }).click(); };
  await silmeyiAc('Teşekkürler');
  adim('silme: onay penceresi açıldı, odak “Vazgeç”te', await gorunur(pencere) && await odakta(p.dugme('Vazgeç', pencere)));
  adim('silme: pencerede mesajın özeti ve sonucu yazıyor', /Teşekkürler/.test(await pencere.innerText()) && (await pencere.innerText()).includes('Mesaj kalıcı olarak silinir. Geri alınamaz.') && !(await pencere.innerText()).includes('yanıtlar'));
  await s.keyboard.press('Escape');
  adim('silme: Escape silmedi, odak “Diğer”e döndü', p.say('delete_messages') === 0 && await olur(() => odakta(p.dugme('Diğer', p.mesaj('Teşekkürler')))));
  await silmeyiAc('Dizili mesajım');
  adim('silme: yanıtların da silineceği yazıyor', (await pencere.innerText()).includes('Bu mesajın altındaki yanıtlar da silinir.'));
  d.ariza.delete_messages = () => ({ durum: 500, govde: {} });
  await p.dugme('Mesajı sil', pencere).click();
  adim('silme: hata pencerede yazdı', await gorunur(pencere.getByText('Mesaj silinemedi. Yeniden deneyin.')));
  delete d.ariza.delete_messages;
  await p.dugme('Mesajı sil', pencere).click();
  adim('silme: mesaj silindi, odak komşu mesajda', await olur(async () => (await p.mesaj('Dizili mesajım').count()) === 0 && (await odakta(p.dugme('Yanıtla', p.mesaj('En son mesaj'))))));
  await silmeyiAc('Teşekkürler');
  d.mesajlar = d.mesajlar.filter((m) => m.name !== p.benim.name);
  await s.clock.runFor(5100);
  adim('silme: mesaj başka yerde silinince pencere kapandı', await olur(() => pencere.evaluate((e) => !e.open), 7000) && await gorunur(s.getByText('Bu mesaj zaten silinmiş.')));
  await p.bitir('silme');
});

await bolum('tepki', async () => {
  const p = await ac({ hazirla: (d) => { const o = ornekKonusma(d); d.mesaj({ text: '<p>Özel tepkili</p>', message_reactions: JSON.stringify({ logo: { count: 1, users: [BEN], reaction: '/files/logo.png', is_custom: 1 } }) }); return o; } });
  const { s, d } = p;
  const yer = p.mesaj('Özel tepkili');
  const ozel = yer.locator('.cs-tepki');
  adim('tepki: özel tepki yazıyla göründü', (await ozel.innerText()).includes(':logo:') && (await ozel.getAttribute('aria-pressed')) === 'true');
  await ozel.click();
  await olur(() => p.say('reactions.react') === 1);
  const g = p.son('reactions.react');
  adim('tepki: özel tepki kaldırıldı', g?.is_custom === true && g.emoji_name === 'logo' && g.reaction === '/files/logo.png' && await olur(async () => (await ozel.count()) === 0));
  const ver = p.dugme('Tepki ver', yer);
  await ver.focus();
  await s.keyboard.press('Enter');
  const menu = s.getByRole('menu', { name: 'Tepki seçin' });
  adim('tepki: menü klavyeyle açıldı, odak ilk tepkide', await gorunur(menu) && await odakta(menu.getByRole('menuitemcheckbox', { name: 'Beğendim' })) && (await ver.getAttribute('aria-expanded')) === 'true');
  await s.keyboard.press('ArrowRight');
  await s.keyboard.press('Escape');
  adim('tepki: Escape menüyü kapattı, odak düğmeye döndü', await odakta(ver) && (await ver.getAttribute('aria-expanded')) === 'false');
  await s.keyboard.press('Enter');
  await s.keyboard.press('ArrowRight');
  await s.keyboard.press('Enter');
  const cip = yer.locator('.cs-tepki');
  adim('tepki: tepki eklendi', await olur(async () => (await cip.getAttribute('aria-pressed')) === 'true') && (await cip.getAttribute('aria-label')) === 'Kalp tepkisi. Tepki verenler: siz' && (await cip.innerText()).includes('Siz'), await cip.getAttribute('aria-label'));
  const once = p.say('reactions.react');
  let birak;
  d.ariza['reactions.react'] = () => new Promise((r) => { birak = () => r(undefined); });
  await cip.dblclick();
  await olur(() => Boolean(birak));
  birak();
  adim('tepki: çift basış tek istek gönderdi ve tepki kalktı', await olur(async () => (await cip.count()) === 0) && p.say('reactions.react') === once + 1);
  adim('tepki: kaldırılınca odak “Tepki ver”de', motorAdi === 'webkit' || await odakta(ver));
  d.ariza['reactions.react'] = () => ({ durum: 500, govde: {} });
  const kalabalik = p.mesaj('Rafın son hâli').getByRole('button', { name: 'Beğendim tepkisi. Tepki verenler: siz, İsmail Öz' });
  await kalabalik.click();
  adim('tepki: hata yazdı', await gorunur(s.getByText('Tepki kaydedilemedi. Yeniden deneyin.')));
  await p.bitir('tepki');
});

await bolum('yenileme', async () => {
  const p = await ac({ saat: true, hazirla: (d) => { const o = ornekKonusma(d); for (let i = 0; i < 20; i += 1) d.mesaj({ owner: i % 2 ? BEN : 'isil@ornek.test', text: `<p>Mesaj ${i}.</p>` }); return o; } });
  const { s, d } = p;
  await s.locator('.cs-mesajlar').evaluate((l) => { l.scrollTop = 0; });
  await gorunur(s.locator('img.cs-resim'));
  const hedef = p.mesaj('Rafın son hâli');
  await p.dugme('Tepki ver', hedef).click();
  await gorunur(s.getByRole('menu', { name: 'Tepki seçin' }));
  await s.evaluate(() => {
    window.resim = document.querySelector('img.cs-resim');
    window.ilk = document.querySelector('.cs-mesaj');
    window.eklenen = [];
    window.yer = document.querySelector('.cs-mesajlar').scrollTop;
    new MutationObserver((k) => k.forEach((x) => x.addedNodes.forEach((n) => window.eklenen.push(n.textContent)))).observe(document.querySelector('.cs-mesajlar'), { childList: true });
  });
  const indirme = p.say('files.read');
  p.resim.message_reactions = JSON.stringify({ '👀': { count: 1, users: ['ismail@ornek.test'], reaction: '👀', is_custom: 0 } });
  d.mesaj({ text: '<p>Araya giren yeni mesaj</p>', creation: '2027-01-01 10:00:00' });
  await s.clock.runFor(5100);
  adim('yenileme: değişen tepki ekrana yansıdı', await olur(async () => (await hedef.locator('.cs-tepki').innerText()).includes('👀'), 7000));
  const sonuc = await s.evaluate(() => ({ resim: window.resim.isConnected, ilk: window.ilk.isConnected, eklenen: window.eklenen, kayma: document.querySelector('.cs-mesajlar').scrollTop - window.yer, odak: document.activeElement.getAttribute('aria-label') }));
  adim('yenileme: resim ve eski mesajlar yerinde, yalnız yeni mesaj eklendi', sonuc.resim && sonuc.ilk && sonuc.eklenen.length === 1 && sonuc.eklenen[0].includes('Araya giren'), JSON.stringify(sonuc));
  adim('yenileme: kaydırma yeri korundu, resim yeniden inmedi', Math.abs(sonuc.kayma) <= 1 && p.say('files.read') === indirme);
  adim('yenileme: açık menü ve odağı durdu', await s.getByRole('menu', { name: 'Tepki seçin' }).isVisible() && sonuc.odak === 'Beğendim', sonuc.odak);
  d.mesajlar = d.mesajlar.filter((m) => m.name !== p.resim.name);
  await s.clock.runFor(5100);
  adim('yenileme: mesaj silinince menü kapandı, odak kaybolmadı', await olur(() => s.locator('.cs-acilir').evaluate((e) => e.dataset.acik === 'hayir'), 7000) && await s.evaluate(() => document.activeElement !== document.body));
  await p.bitir('yenileme');
});

await bolum('taslak', async () => {
  const p = await ac({ saat: true, en: 1280, boy: 800, hazirla: (d) => { const o = ornekKonusma(d); d.mesaj({ owner: BEN, text: '<p>Dizili</p>', is_thread: 1 }); return o; } });
  const { s, d, kutu } = p;
  const kanal = (ad) => s.locator(`[data-kanal="${ad}"]`).click();
  await p.dugme('Yanıtla', p.mesaj('çizime bakabilir')).click();
  await kutu.fill('yarım yazı');
  await p.dosyaSec(dosya('hazir.txt', 'x'));
  await s.evaluate(() => { window.eskiKutu = document.querySelector('.cs-kutu'); });
  await kanal('destek');
  adim('taslak: açık kanala basınca konuşma yeniden kurulmadı', await s.evaluate(() => window.eskiKutu.isConnected));
  const durdu = async () => (await kutu.inputValue()) === 'yarım yazı' && (await s.locator('.cs-yanit-seridi', { hasText: 'çizime' }).count()) === 1 && (await s.locator('.cs-dosya-satiri', { hasText: 'hazir.txt' }).count()) === 1;
  await kanal('satis');
  adim('taslak: öteki kanalda taslak yok', (await kutu.inputValue()) === '' && (await s.locator('.cs-dosya-satiri, .cs-yanit-seridi').count()) === 0);
  await kanal('destek');
  adim('taslak: kanala dönünce yazı, yanıt ve dosya yerinde', await durdu());
  await p.dugme('Yanıtları göster', p.mesaj('Dizili')).click();
  adim('taslak: konu dizisinin taslağı ayrı', (await kutu.inputValue()) === '' && (await s.locator('.cs-dosya-satiri').count()) === 0);
  await kanal('destek');
  adim('taslak: diziden dönünce taslak yerinde', await durdu());
  await gorunur(p.mesaj('Teşekkürler'));
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  await kutu.press('End');
  await kutu.pressSequentially(' ek');
  await kanal('satis');
  await kanal('destek');
  adim('taslak: yarım düzenleme de yerinde', (await kutu.inputValue()).endsWith('ekliyorum. ek') && (await s.locator('.cs-gonder').innerText()) === 'Kaydet');
  await p.dugme('Düzenlemekten vazgeç').click();
  adim('taslak: düzenlemeden önceki taslak da korundu', await durdu());
  const destek = d.kanallar.shift();
  await s.clock.runFor(16000);
  adim('taslak: erişim kalkınca kanal kapandı, odak arama kutusunda', await olur(async () => (await s.locator('[data-kanal="destek"]').count()) === 0 && await odakta(s.locator('.cs-ara-kutu')), 17000));
  d.kanallar.unshift(destek);
  await s.clock.runFor(16000);
  await s.locator('[data-kanal="destek"]').waitFor({ timeout: 17000 });
  await kanal('destek');
  adim('taslak: erişimi kalkan kanalın taslağı silindi', (await kutu.inputValue()) === '' && (await s.locator('.cs-dosya-satiri, .cs-yanit-seridi').count()) === 0);
  await p.bitir('taslak');
});

await bolum('başka kanaldayken hata', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d } = p;
  let bitir;
  d.ariza.upload_file_with_message = () => new Promise((r) => { bitir = () => r({ durum: 500, govde: { exc_type: 'PdfReadError' } }); });
  await p.dosyaSec(dosya('bozulan.pdf', 'x'));
  await p.gonder();
  await olur(() => Boolean(bitir));
  await s.locator('.cs-geri').click();
  await s.locator('[data-kanal="satis"]').click();
  bitir();
  adim('başka kanal: kişi hatayı bulunduğu konuşmada okuyor', await gorunur(s.locator('.cs-uyari', { hasText: 'destek kanalında dosya gönderilemedi.' }), 2500));
  await s.locator('.cs-geri').click();
  adim('başka kanal: kanalın satırında hata yazıyor', await gorunur(s.locator('[data-kanal="destek"]', { hasText: 'Dosya gönderilemedi' }), 1500));
  await s.locator('[data-kanal="destek"]').click();
  await p.dugme('Çıkar: bozulan.pdf').click();
  await s.locator('.cs-geri').click();
  adim('başka kanal: dosya çıkınca satırdaki hata kalktı', (await s.getByText('Dosya gönderilemedi').count()) === 0);
  await p.bitir('başka kanal');
});

await bolum('gönderme sürerken', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  let birak;
  d.ariza['raven_message.send_message'] = () => new Promise((r) => { birak = () => r(undefined); });
  await kutu.fill('ilk');
  await p.gonder();
  await olur(() => Boolean(birak));
  await kutu.fill('ilk ve ek');
  await p.dugme('Yanıtla', p.mesaj('çizime bakabilir')).click();
  birak();
  adim('sürerken: giden yazı çıktı, sonradan yazılan yazı ve seçilen yanıt durdu', await gorunur(p.mesaj('ilk')) && await olur(() => s.locator('.cs-gonder').isEnabled()) && (await kutu.inputValue()) === ' ve ek' && (await s.locator('.cs-yanit-seridi').count()) === 1);
  delete d.ariza['raven_message.send_message'];
  await p.dugme('Yanıttan vazgeç').click();
  birak = null;
  d.ariza['panel.messages.edit'] = () => new Promise((r) => { birak = () => r(undefined); });
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  adim('düzenleme: kutunun adı ve açıklaması kipi söylüyor', (await kutu.getAttribute('aria-label')) === 'Mesajı düzenleyin' && await s.evaluate(() => document.getElementById(document.querySelector('.cs-kutu').getAttribute('aria-describedby'))?.textContent === 'Mesajı düzenliyorsunuz'));
  await kutu.press('End');
  await kutu.pressSequentially(' A');
  await p.gonder();
  await olur(() => Boolean(birak));
  await kutu.press('End');
  await kutu.pressSequentially('B');
  birak();
  adim('sürerken: kaydetme bitince ek yazı ve kip durdu', await olur(() => p.benim.is_edited === 1) && await olur(() => s.locator('.cs-gonder').isEnabled()) && (await kutu.inputValue()).endsWith(' AB') && (await s.locator('.cs-gonder').innerText()) === 'Kaydet');
  await s.keyboard.press('Escape');
  adim('düzenleme: kip bitince kutunun adı geri geldi', (await kutu.getAttribute('aria-label')) === 'Mesaj' && (await kutu.getAttribute('aria-describedby')) === null);
  await p.bitir('sürerken');
});

/** Kanaldan çıkıp öteki kanala geçer. Dar ekranda önce listeye döner. */
const kanalaGec = async (s, ad) => {
  if (await s.locator('.cs-geri').isVisible()) await s.locator('.cs-geri').click();
  await s.locator(`[data-kanal="${ad}"]`).click();
};
const HATA_500 = { durum: 500, govde: {} };

await bolum('kanal değişince gönderim', async () => {
  for (const en of [320, 1280]) {
    const p = await ac({ en, hazirla: ornekKonusma });
    const { s, d, kutu } = p;
    const tut = (uc) => {
      let birak;
      d.ariza[uc] = () => new Promise((r) => { birak = r; });
      return { geldi: () => olur(() => Boolean(birak)), birak: (yanit) => { delete d.ariza[uc]; birak(yanit); } };
    };
    const destekSatiri = s.locator('[data-kanal="destek"]');
    const gonder = s.locator('.cs-gonder');
    let istek = tut('raven_message.send_message');
    await kutu.fill('tek kez');
    await p.gonder();
    await istek.geldi();
    await kanalaGec(s, 'satis');
    adim(`${en} gönderim: öteki kanalda düğme açık`, await gonder.isEnabled());
    await kanalaGec(s, 'destek');
    const kapali = await gonder.isDisabled();
    await kutu.press('Enter');
    await s.waitForTimeout(150);
    adim(`${en} gönderim: A→B→A sonrası Enter ikinci isteği göndermedi`, kapali && p.say('send_message') === 1, `düğme kapalı: ${kapali}, istek: ${p.say('send_message')}`);
    istek.birak(undefined);
    adim(`${en} gönderim: sonuç gelince düğme açıldı, giden yazı kutudan çıktı`, await gorunur(p.mesaj('tek kez')) && await olur(() => gonder.isEnabled()) && (await kutu.inputValue()) === '');

    istek = tut('raven_message.send_message');
    await kutu.fill('gitmeyen');
    await p.gonder();
    await istek.geldi();
    await kanalaGec(s, 'satis');
    istek.birak(HATA_500);
    adim(`${en} gönderim: hata öteki kanaldayken göründü`, await gorunur(s.locator('.cs-uyari', { hasText: 'destek kanalında mesaj gönderilemedi.' }), 2000));
    if (en < 720) await s.locator('.cs-geri').click();
    adim(`${en} gönderim: kanal satırında hata yazıyor`, await gorunur(destekSatiri.getByText('Mesaj gönderilemedi'), 2000));
    await p.cek(`${en}-gonderilemeyen-satir`);
    await destekSatiri.click();
    adim(`${en} gönderim: kanala dönünce hata ve yazı duruyor`, await gorunur(s.locator('.cs-uyari', { hasText: 'Mesaj gönderilemedi. Yeniden deneyin.' }), 2000) && (await kutu.inputValue()) === 'gitmeyen' && await gonder.isEnabled());

    if (en < 720) {
      istek = tut('raven_message.send_message');
      await p.gonder();
      await istek.geldi();
      await s.locator('.cs-geri').click();
      istek.birak(HATA_500);
      adim(`${en} gönderim: hata listedeyken göründü`, await gorunur(s.locator('.cs-liste').getByRole('status').getByText('destek kanalında mesaj gönderilemedi.'), 2000));
      await destekSatiri.click();
    }
    await kutu.fill('');

    const duzenle = async () => {
      await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
      await s.getByRole('menuitem', { name: 'Düzenle' }).click();
      await kutu.press('End');
      await kutu.pressSequentially(' ek');
    };
    await duzenle();
    istek = tut('panel.messages.edit');
    await p.gonder();
    await istek.geldi();
    await kanalaGec(s, 'satis');
    await kanalaGec(s, 'destek');
    await kutu.press('Enter');
    await s.waitForTimeout(150);
    adim(`${en} düzenleme: A→B→A sonrası Enter ikinci isteği göndermedi`, p.say('messages.edit') === 1 && await gonder.isDisabled(), `istek: ${p.say('messages.edit')}`);
    istek.birak(undefined);
    adim(`${en} düzenleme: sonuç gelince kip kapandı`, await olur(async () => (await gonder.innerText()) === 'Gönder' && await gonder.isEnabled()) && p.benim.is_edited === 1);
    await duzenle();
    istek = tut('panel.messages.edit');
    await p.gonder();
    await istek.geldi();
    await kanalaGec(s, 'satis');
    istek.birak(HATA_500);
    adim(`${en} düzenleme: hata öteki kanaldayken göründü`, await gorunur(s.locator('.cs-uyari', { hasText: 'destek kanalında değişiklik kaydedilemedi.' }), 2000));
    if (en < 720) await s.locator('.cs-geri').click();
    adim(`${en} düzenleme: kanal satırında hata yazıyor`, await gorunur(destekSatiri.getByText('Değişiklik kaydedilemedi'), 2000));
    await destekSatiri.click();
    adim(`${en} düzenleme: kanala dönünce düzenlenen yazı duruyor`, (await kutu.inputValue()).endsWith(' ek ek') && (await gonder.innerText()) === 'Kaydet');
    await p.bitir(`${en} gönderim`);
  }
});

const tutucu = (d) => (uc) => {
  let birak;
  d.ariza[uc] = () => new Promise((r) => { birak = r; });
  return { geldi: () => olur(() => Boolean(birak)), birak: (yanit) => { delete d.ariza[uc]; birak(yanit); } };
};

await bolum('silinen konu dizisi', async () => {
  for (const en of [320, 1280]) {
    const p = await ac({ saat: true, en, hazirla: (d) => ({ kok: d.mesaj({ text: '<p>Dizi kökü</p>', is_thread: 1 }), ...ornekKonusma(d) }) });
    const { s, d, kutu, kok } = p;
    d.mesaj({ channel_id: kok.name, text: '<p>Dizideki yanıt</p>' });
    const yukleme = tutucu(d)('upload_file_with_message');
    await p.dosyaSec(dosya('ust.txt', 'x'));
    await p.gonder();
    await yukleme.geldi();
    await kutu.fill('üst taslak');
    await p.dugme('Yanıtları göster', p.mesaj('Dizi kökü')).click();
    await gorunur(p.mesaj('Dizideki yanıt'));
    await kutu.fill('dizi taslağı');
    d.mesajlar = d.mesajlar.filter((m) => m !== kok && m.channel_id !== kok.name);
    await s.clock.runFor(5100);
    adim(`${en} dizi: kök silinince üst kanal açıldı ve nedeni yazdı`, await gorunur(s.locator('.cs-uyari', { hasText: 'Bu konu dizisi silinmiş.' }), 3000) && (await s.locator('.cs-konusma .cs-baslik').first().innerText()) === 'destek');
    adim(`${en} dizi: üst kanalın taslağı ve süren yüklemesi durdu`, (await kutu.inputValue({ timeout: 1000 }).catch(() => '')) === 'üst taslak' && (await s.locator('.cs-dosya-satiri', { hasText: 'ust.txt' }).count()) === 1);
    adim(`${en} dizi: “size açık değil” yazmadı`, (await s.getByText('size açık değil').count()) === 0 && (await s.locator('[data-kanal="destek"]').count()) === 1);
    yukleme.birak(undefined);
    adim(`${en} dizi: üst kanalın yüklemesi bitti`, await olur(() => d.mesajlar.some((m) => m.content === 'ust.txt')));
    await p.bitir(`${en} dizi`);
  }
  const p = await ac({ saat: true, hazirla: (d) => ({ kok: d.mesaj({ text: '<p>Dizi kökü</p>', is_thread: 1 }) }) });
  p.d.mesaj({ channel_id: p.kok.name, text: '<p>Dizideki yanıt</p>' });
  await p.dugme('Yanıtları göster', p.mesaj('Dizi kökü')).click();
  await gorunur(p.mesaj('Dizideki yanıt'));
  p.d.kanallar.shift();
  await p.s.clock.runFor(5100);
  adim('dizi: kanaldan gerçekten çıkarılınca hemen kapandı', await gorunur(p.s.getByText('Bu kanal artık size açık değil.'), 3000) && (await p.s.getByText('Dizideki yanıt').count()) === 0);
  await p.bitir('dizi');
});

await bolum('düzenlerken eski mesaj', async () => {
  const p = await ac({ saat: true, en: 1280, boy: 800, hazirla: (d) => {
    d.mesaj({ text: '<p>Eski pusula mesajı</p>' });
    for (let i = 0; i < 90; i += 1) d.mesaj({ text: `<p>Dolgu mesajı ${i}</p>` });
    return { benim: d.mesaj({ owner: BEN, text: '<p>Yeni mesajım</p>' }) };
  } });
  const { s, d, kutu, benim } = p;
  await p.dugme('Diğer', p.mesaj('Yeni mesajım')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  await kutu.press('End');
  await kutu.pressSequentially(' ek');
  await s.getByRole('searchbox').fill('pusula');
  await s.locator('.cs-sonuc').first().click();
  await gorunur(p.mesaj('Eski pusula'));
  for (let i = 0; i < 2; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(80); }
  adim('eski mesaj: düzenleme kipi durdu, “silinmiş” yazmadı', (await kutu.inputValue()) === 'Yeni mesajım ek' && (await s.locator('.cs-gonder').innerText()) === 'Kaydet' && (await s.locator('.cs-uyari').innerText()) === '');
  await p.gonder();
  adim('eski mesaj: Kaydet yalnız düzenleme ucunu çağırdı', await olur(() => benim.is_edited === 1) && p.say('send_message') === 0);
  await p.dugme('Son mesajlara dön').click();
  await gorunur(p.mesaj('Yeni mesajım ek'));
  await p.dugme('Diğer', p.mesaj('Yeni mesajım ek')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  await kutu.press('End');
  await kutu.pressSequentially(' iki');
  d.mesajlar = d.mesajlar.filter((m) => m !== benim);
  await s.clock.runFor(5100);
  adim('silinen düzenleme: kişi okudu, yazısı ve kipi durdu', await gorunur(s.locator('.cs-uyari', { hasText: 'Düzenlediğiniz mesaj silinmiş.' })) && (await kutu.inputValue()) === 'Yeni mesajım ek iki' && (await s.locator('.cs-gonder').innerText()) === 'Kaydet');
  await kutu.press('Enter');
  await s.waitForTimeout(100);
  adim('silinen düzenleme: yazı yeni mesaj olarak gitmedi', p.say('send_message') === 0 && p.say('messages.edit') === 1 && await gorunur(s.locator('.cs-uyari', { hasText: 'Değişiklik kaydedilemez.' }), 1000));
  await p.dugme('Düzenlemekten vazgeç').click();
  adim('silinen düzenleme: “Vazgeç” kipi kapattı', (await kutu.inputValue()) === '' && (await s.locator('.cs-gonder').innerText()) === 'Gönder');
  await p.bitir('eski mesaj');
});

await bolum('kanal değişince tepki ve silme', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d } = p;
  const uyari = (yazi) => gorunur(s.locator('.cs-uyari', { hasText: yazi }), 2000);
  let istek = tutucu(d)('reactions.react');
  await p.mesaj('Rafın son hâli').locator('.cs-tepki').first().click();
  await istek.geldi();
  await kanalaGec(s, 'satis');
  istek.birak(HATA_500);
  adim('uzakta: tepki hatası öteki kanalda göründü', await uyari('destek kanalında tepki kaydedilemedi.'));
  await kanalaGec(s, 'destek');
  istek = tutucu(d)('reactions.react');
  await p.mesaj('Rafın son hâli').locator('.cs-tepki').first().click();
  await istek.geldi();
  await kanalaGec(s, 'satis');
  istek.birak({ durum: 503, govde: {} });
  adim('uzakta: belirsiz tepki öteki kanalda göründü', await uyari('destek kanalında tepki kaydedilmiş olabilir.'));
  await kanalaGec(s, 'destek');
  istek = tutucu(d)('delete_messages');
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Sil' }).click();
  await p.dugme('Mesajı sil').click();
  await istek.geldi();
  await s.locator('dialog[open]').evaluate((e) => e.close());
  await kanalaGec(s, 'satis');
  istek.birak(HATA_500);
  adim('uzakta: silme hatası öteki kanalda göründü', await uyari('destek kanalında mesaj silinemedi.'));
  await p.bitir('uzakta');
});

await bolum('arka planda biten dosya', async () => {
  const p = await ac({ saat: true, en: 1280, hazirla: (d) => {
    d.mesaj({ text: '<p>Eski pusula mesajı</p>' });
    for (let i = 0; i < 90; i += 1) d.mesaj({ text: `<p>Dolgu mesajı ${i}</p>` });
  } });
  const { s, d } = p;
  const liste = s.locator('.cs-mesajlar');
  const yukle = async (ad) => {
    const istek = tutucu(d)('upload_file_with_message');
    await p.dosyaSec(dosya(ad, 'x'));
    await p.gonder();
    await istek.geldi();
    return async () => { const once = p.say('get_messages'); istek.birak(undefined); await olur(() => p.say('get_messages') > once); await s.waitForTimeout(150); };
  };
  let bitir = await yukle('bir.txt');
  await liste.evaluate((l) => { l.scrollTop = 300; });
  await s.waitForTimeout(60);
  const once = await liste.evaluate((l) => l.scrollTop);
  await bitir();
  const kayma = Math.abs((await liste.evaluate((l) => l.scrollTop)) - once);
  adim('arka plan: okuyan kişinin yeri korundu', kayma < 200 && await liste.evaluate((l) => l.scrollHeight - l.scrollTop - l.clientHeight > 300), `kayma ${kayma}`);
  bitir = await yukle('iki.txt');
  await s.getByRole('searchbox').fill('pusula');
  await s.locator('.cs-sonuc').first().click();
  await gorunur(p.mesaj('Eski pusula'));
  await bitir();
  adim('arka plan: eski mesaja bakan kişi yerinde kaldı', await gorunur(s.getByText('Eski mesajlara bakıyorsunuz')) && (await p.mesaj('Eski pusula').count()) === 1);
  await p.dugme('Son mesajlara dön').click();
  await gorunur(p.mesaj('iki.txt'));
  bitir = await yukle('uc.txt');
  await bitir();
  adim('arka plan: en alttaki kişi yeni dosyayı gördü', await gorunur(p.mesaj('uc.txt')) && await olur(() => liste.evaluate((l) => l.scrollHeight - l.scrollTop - l.clientHeight < 80)));
  await p.bitir('arka plan');
});

await bolum('geç yanıt ve odak', async () => {
  const p = await ac({ en: 1280, hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Sil' }).click();
  const istek = tutucu(d)('chat_stream.get_messages');
  await p.dugme('Mesajı sil').click();
  await istek.geldi();
  await kutu.click();
  await kutu.pressSequentially('yazıyorum');
  istek.birak(undefined);
  adim('odak: geç biten silme odağı kutudan almadı', await olur(async () => (await s.locator('.cs-konusma > .cs-gizli-yazi').textContent()) === 'Mesaj silindi.') && await odakta(kutu));
  await s.getByRole('searchbox').fill('teklif');
  await gorunur(s.locator('.cs-sonuc').first());
  const gec = tutucu(d)('chat_stream.get_messages');
  await s.locator('.cs-sonuc').last().click();
  await gec.geldi();
  await kutu.click();
  gec.birak(undefined);
  adim('odak: geç açılan eski mesaj odağı kutudan almadı', await gorunur(s.locator('.cs-mesaj[data-aranan]')) && await odakta(kutu));
  await p.bitir('odak');
});

await bolum('kaydetme sürerken vazgeçme', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  const vazgec = p.dugme('Düzenlemekten vazgeç');
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  await kutu.press('End');
  await kutu.pressSequentially(' ek');
  const istek = tutucu(d)('panel.messages.edit');
  await p.gonder();
  await istek.geldi();
  const kapali = await vazgec.isDisabled();
  await kutu.press('Escape');
  await p.dugme('Yanıtla', p.mesaj('çizime bakabilir')).click();
  adim('kaydetme: sürerken Vazgeç, Escape ve Yanıtla kipi kapatmadı', kapali && (await s.locator('.cs-gonder').innerText()) === 'Kaydet' && (await kutu.inputValue()).endsWith(' ek'), `kapalı ${kapali}`);
  const yenileme = tutucu(d)('chat_stream.get_messages');
  istek.birak(undefined);
  await yenileme.geldi();
  adim('kaydetme: düğme yenilemeyi beklemeden açıldı', await olur(async () => await s.locator('.cs-gonder').isEnabled() && (await s.locator('.cs-gonder').innerText()) === 'Gönder', 1500) && (await s.locator('.cs-uyari').innerText()) === '');
  yenileme.birak(undefined);
  await p.dosyaSec(dosya('bozuk.pdf', 'x'), dosya('kalan.txt', 'x'));
  const yukleme = tutucu(d)('upload_file_with_message');
  await p.gonder();
  await yukleme.geldi();
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  yukleme.birak(HATA_500);
  adim('düzenleme kipi: dosya hatası göründü', await gorunur(s.locator('.cs-dosya-satiri', { hasText: 'bozuk.pdf' }).getByText('Dosya gönderilemedi.'), 2000));
  await p.bitir('kaydetme');
});

await bolum('takım isteği başarısız', async () => {
  const p = await ac({ saat: true, hazirla: (d) => { d.takimUcu = 'var'; d.ariza['teams.of_channel'] = () => HATA_500; d.mesaj({ text: '<p><span data-type="teamMention" data-id="devs">@devs</span> bakın</p>' }); } });
  const { s, d } = p;
  await olur(() => p.say('of_channel') === 1);
  for (let i = 0; i < 6; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(30); }
  adim('takım isteği: her yenilemede yeniden sorulmadı', p.say('of_channel') === 1, `${p.say('of_channel')}`);
  delete d.ariza['teams.of_channel'];
  for (let i = 0; i < 8; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(30); }
  adim('takım isteği: sonra yeniden soruldu ve vurgu geldi', p.say('of_channel') === 2 && await gorunur(p.mesaj('bakın').getByText('Takımınıza seslenildi'), 2000), `${p.say('of_channel')}`);
  await p.bitir('takım isteği');
});

await bolum('yenilenen seslenme listesi', async () => {
  const p = await ac({ saat: true, hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  await kutu.click();
  await kutu.pressSequentially('@');
  await gorunur(s.getByRole('option').first());
  await s.clock.runFor(5 * 60 * 1000 + 1000);
  const istek = tutucu(d)('get_channel_members');
  await kutu.pressSequentially('ism');
  await istek.geldi();
  await s.keyboard.press('Enter');
  adim('seslenme: liste yenilenirken Enter eski satırı seçmedi', (await kutu.inputValue()) === '@ism' && p.say('send_message') === 0, await kutu.inputValue());
  istek.birak(undefined);
  await olur(async () => (await s.getByRole('option').count()) === 1);
  await s.keyboard.press('Enter');
  adim('seslenme: yeni liste gelince Enter doğru kişiyi seçti', (await kutu.inputValue()) === '@İsmail Öz ');
  await p.bitir('seslenme yenileme');
});

await bolum('geri düğmesi ve hatalı dosya', async () => {
  const p = await ac({ en: 320, boy: 640, hazirla: (d) => { ornekKonusma(d); d.mesaj({ text: '<p>Dizi kökü</p>', is_thread: 1 }); } });
  const { s } = p;
  adim('geri: kanalda erişilebilir ad', (await s.locator('.cs-geri').getAttribute('aria-label')) === 'Geri, kanallara dön');
  for (const ad of ['virus-belgesi.exe', 'tarayici-belgesi.txt']) {
    const istek = (() => { let birak; p.d.ariza.upload_file_with_message = (g) => (g.file.ad === 'sonraki.png' ? new Promise((r) => { birak = r; }) : undefined); return { geldi: () => olur(() => Boolean(birak)), birak: () => birak(undefined) }; })();
    await p.dosyaSec(dosya(ad, 'x'), dosya('sonraki.png', pngYap(60, 40), 'image/png'));
    await p.gonder();
    await istek.geldi();
    await gorunur(s.locator('.cs-dosya-durum', { hasText: 'denetleniyor' }));
    const satir = s.locator('.cs-dosya-satiri', { hasText: ad });
    const ikisi = async () => [await gorundu(satir.locator('.cs-dosya-ad'), false), await gorundu(p.dugme(`Çıkar: ${ad}`), false)];
    const ilk = await ikisi();
    await satir.evaluate((e) => { e.parentElement.scrollTop = 0; });
    const kayinca = await ikisi();
    adim(`hatalı dosya: 320'de “${ad}” ile “Çıkar” birlikte görünüyor`, ilk[0] === ilk[1] && kayinca.every(Boolean), `${ilk} ${kayinca}`);
    await p.cek(`320x640-hatali-${ad.split('-')[0]}`);
    istek.birak();
    await p.dugme(`Çıkar: ${ad}`).click();
    await olur(async () => (await s.locator('.cs-dosya-satiri').count()) === 0);
  }
  await p.dugme('Yanıtları göster', p.mesaj('Dizi kökü')).click();
  adim('geri: dizide erişilebilir ad', (await s.locator('.cs-geri').getAttribute('aria-label')) === 'Geri, kanala dön');
  await p.bitir('geri');
});

await bolum('yanıtlanan mesaj silinirse', async () => {
  const p = await ac({ saat: true, hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  await p.dugme('Yanıtla', p.mesaj('çizime bakabilir')).click();
  await kutu.fill('yanıt yazım');
  await kanalaGec(s, 'satis');
  d.mesajlar = d.mesajlar.filter((m) => !m.content.includes('çizime'));
  await kanalaGec(s, 'destek');
  adim('yanıt: mesaj silinince şerit kapandı, kişi okudu, yazısı durdu', await gorunur(s.locator('.cs-uyari', { hasText: 'Yanıtladığınız mesaj silinmiş. Yazınız duruyor.' }), 2000) && (await s.locator('.cs-yanit-seridi').count()) === 0 && (await kutu.inputValue()) === 'yanıt yazım');
  await p.bitir('yanıt');
});

await bolum('belirsiz sonuç', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d, kutu } = p;
  for (const [ad, yanit] of [['kopan bağlantı', 'kes'], ['502', { durum: 502, govde: {} }], ['503', { durum: 503, govde: {} }], ['504', { durum: 504, html: '<h1>504</h1>', corsYok: true }]]) {
    d.ariza['raven_message.send_message'] = () => yanit;
    await kutu.fill(`belirsiz ${ad}`);
    await p.gonder();
    adim(`belirsiz ${ad}: mesajın gitmiş olabileceği yazdı`, await gorunur(s.locator('.cs-uyari', { hasText: 'Mesaj gitmiş olabilir. Önce mesajlara bakın.' }), 3000));
    d.ariza.upload_file_with_message = () => yanit;
    await p.dosyaSec(dosya('belirsiz.txt', 'x'));
    await kutu.fill('');
    await p.gonder();
    adim(`belirsiz ${ad}: dosyanın gitmiş olabileceği yazdı`, await gorunur(s.locator('.cs-dosya-durum', { hasText: 'Dosya gitmiş olabilir. Önce mesajlara bakın.' }), 3000));
    await p.dugme('Çıkar: belirsiz.txt').click();
  }
  await p.bitir('belirsiz');
});

await bolum('kalkan erişim ve arama', async () => {
  for (const [en, acik] of [[320, true], [320, false], [1280, true], [1280, false]]) {
    const ad = `${en} ${acik ? 'konuşma açık' : 'konuşma kapalı'}`;
    const p = await ac({ saat: true, en, hazirla: (d) => {
      const o = ornekKonusma(d);
      d.mesaj({ text: '<p>Gizli kalem fiyatı</p>' });
      d.mesaj({ channel_id: 'satis', text: '<p>Satış kalem listesi</p>' });
      return o;
    } });
    const { s, d } = p;
    if (en < 720) await s.locator('.cs-geri').click();
    const girdi = s.getByRole('searchbox');
    const destekSonucu = s.locator('.cs-sonuc', { hasText: 'destek' });
    await girdi.fill('kalem');
    await gorunur(destekSonucu.first());
    const ilkSayi = await s.locator('.cs-sonuc').count();
    if (acik) {
      await destekSonucu.first().click();
      await gorunur(p.mesaj('Gizli kalem'));
    } else if (en >= 720) {
      await girdi.fill('');
      await s.locator('[data-kanal="satis"]').click();
      await girdi.fill('kalem');
      await gorunur(destekSonucu.first());
    }
    d.kanallar.shift();
    await s.clock.runFor(16000);
    adim(`${ad}: çıkarılan kanalın sonuçları kalktı, sayı düzeldi`, ilkSayi > 1 && await olur(async () => (await destekSonucu.count()) === 0) && (await s.locator('.cs-sonuc').count()) === 1 && (await s.locator('.cs-ara-durum').innerText()) === '1 mesaj bulundu.', `${ilkSayi} → ${await s.locator('.cs-ara-durum').textContent()}`);
    adim(`${ad}: gizli yazı sayfada kalmadı`, await s.evaluate(() => !document.querySelector('.cronbi-sohbet').textContent.includes('Gizli')));
    // Yoldaki eski yanıt: sunucu, erişim kalkmadan önce bulduklarını geç gönderir.
    const eski = { messages: [{ name: 'x1', channel_id: 'destek', thread: null, owner: BEN, creation: '2026-12-01 10:00:00', message_type: 'Text', excerpt: 'Gizli geç kalem' }], more: false };
    d.ariza['panel.messages.search'] = () => eski;
    await girdi.fill('geç kalem');
    adim(`${ad}: geç gelen eski yanıt da süzüldü`, await gorunur(s.locator('.cs-ara-durum', { hasText: 'eşleşen mesaj bulunamadı' })) && (await s.locator('.cs-sonuc').count()) === 0);
    await p.bitir(ad);
  }
});

await bolum('aramadan konu dizisi', async () => {
  for (const [bas, son] of [['destek', 'satis'], ['satis', 'destek']]) {
    const p = await ac({ saat: true, en: 1280, kanal: bas, hazirla: (d) => {
      for (const k of ['destek', 'satis']) {
        const kok = d.mesaj({ channel_id: k, text: `<p>${k} kökü</p>`, is_thread: 1 });
        d.mesaj({ channel_id: kok.name, text: `<p>${k} dizisinde pusula</p>` });
      }
    } });
    const { s, d, kutu } = p;
    await kutu.fill(`${bas} taslağı`);
    await s.getByRole('searchbox').fill('pusula');
    await s.locator('.cs-sonuc', { hasText: son }).click();
    await gorunur(p.mesaj(`${son} dizisinde`));
    const kalkan = d.kanallar.find((k) => k.name === son);
    d.kanallar = d.kanallar.filter((k) => k !== kalkan);
    await s.clock.runFor(16000);
    await olur(async () => (await s.locator(`[data-kanal="${son}"]`).count()) === 0);
    await s.getByRole('searchbox').fill('');
    await s.locator(`[data-kanal="${bas}"]`).click();
    adim(`${bas}→${son} dizisi: ${son} kapanınca ${bas} taslağı durdu`, (await kutu.inputValue()) === `${bas} taslağı`);
    d.kanallar.push(kalkan);
    await s.clock.runFor(16000);
    await s.locator(`[data-kanal="${son}"]`).waitFor();
    await s.getByRole('searchbox').fill('pusula');
    await s.locator('.cs-sonuc', { hasText: son }).click();
    await gorunur(p.mesaj(`${son} dizisinde`));
    d.kanallar = d.kanallar.filter((k) => k.name !== bas);
    await s.clock.runFor(16000);
    await olur(async () => (await s.locator(`[data-kanal="${bas}"]`).count()) === 0);
    d.kanallar.push({ name: bas, channel_name: bas, workspace: 'Örnek Şirket' });
    await s.clock.runFor(16000);
    await s.getByRole('searchbox').fill('');
    await s.locator(`[data-kanal="${bas}"]`).click();
    adim(`${bas}→${son} dizisi: ${bas} kapanınca ${bas} taslağı silindi`, (await kutu.inputValue()) === '');
    await p.bitir(`${bas}→${son}`);
  }
});

await bolum('tepki sonucu', async () => {
  const p = await ac({ saat: true, hazirla: ornekKonusma });
  const { s, d } = p;
  const cip = p.mesaj('Rafın son hâli').locator('.cs-tepki').first();
  const duyuru = s.locator('.cs-konusma > .cs-gizli-yazi');
  await s.clock.runFor(1500);
  d.ariza['chat_stream.get_messages'] = () => HATA_500;
  const once = p.say('get_messages');
  await cip.click();
  await olur(() => p.say('react') === 1 && p.say('get_messages') > once);
  await s.waitForTimeout(150);
  adim('tepki sonucu: yenileme olmayınca sonuç duyurulmadı', !/Tepki/.test(await duyuru.textContent()) && (await s.locator('.cs-uyari').innerText()) === '', await duyuru.textContent());
  delete d.ariza['chat_stream.get_messages'];
  d.ariza['reactions.react'] = () => new Promise(() => {});
  await cip.click();
  await olur(() => p.say('react') === 2);
  const oncekiYenileme = p.say('get_messages');
  await s.clock.runFor(12100);
  adim('tepki sonucu: süre aşımında tepkinin kaydedilmiş olabileceği yazdı', await gorunur(s.locator('.cs-uyari', { hasText: 'Tepki kaydedilmiş olabilir.' }), 2000) && p.say('get_messages') > oncekiYenileme);
  await p.bitir('tepki sonucu');
});

await bolum('kişi listesi', async () => {
  const p = await ac({ saat: true, hazirla: (d) => { d.ariza['raven_users.get_list'] = () => HATA_500; return ornekKonusma(d); } });
  const { s, d, kutu } = p;
  adim('kişiler: liste gelmeyince ad bilinmiyor', await gorunur(p.mesaj('Merhaba').getByText('Adı bilinmeyen kişi')));
  for (let i = 0; i < 6; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(40); }
  adim('kişiler: liste dakikada birden sık sorulmadı', p.say('raven_users.get_list') === 1, `${p.say('raven_users.get_list')}`);
  delete d.ariza['raven_users.get_list'];
  for (let i = 0; i < 7; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(40); }
  adim('kişiler: liste yeniden sorulunca adlar geldi', await gorunur(p.mesaj('Merhaba').getByText('Işıl Şahin')) && p.say('raven_users.get_list') === 2, `${p.say('raven_users.get_list')}`);
  await kutu.pressSequentially('@ış');
  adim('kişiler: seslenme listesi de düzeldi', await gorunur(s.getByRole('option', { name: /Işıl/ })));
  await s.keyboard.press('Escape');
  d.mesaj({ owner: 'yeni@ornek.test', text: '<p>Yeni kişiden</p>' });
  for (let i = 0; i < 26; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(20); }
  adim('kişiler: bilinmeyen kişi görülünce en çok dakikada bir soruldu', p.say('raven_users.get_list') >= 4 && p.say('raven_users.get_list') <= 5, `${p.say('raven_users.get_list')}`);
  await p.bitir('kişiler');
});

await bolum('silerken Escape', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s, d } = p;
  const duyuru = s.locator('.cs-konusma > .cs-gizli-yazi');
  const pencere = s.locator('dialog.cs-pencere:not(.cs-buyuk)');
  const sil = async () => {
    let birak;
    d.ariza.delete_messages = () => new Promise((r) => { birak = r; });
    await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
    await s.getByRole('menuitem', { name: 'Sil' }).click();
    await p.dugme('Mesajı sil', pencere).click();
    await olur(() => Boolean(birak));
    await s.keyboard.press('Escape');
    await s.keyboard.press('Escape');
    // Bazı tarayıcılar ikinci Escape'i durdurmaya izin vermez. Test pencereyi her tarayıcıda kapatır.
    await pencere.evaluate((e) => e.close());
    return (yanit) => { delete d.ariza.delete_messages; birak(yanit); };
  };
  (await sil())(HATA_500);
  adim('silerken Escape: hata yine göründü', await gorunur(s.locator('.cs-uyari', { hasText: 'Mesaj silinemedi. Yeniden deneyin.' }), 2000));
  (await sil())(undefined);
  adim('silerken Escape: silindiği yine duyuruldu, odak kaybolmadı', await olur(async () => (await duyuru.textContent()) === 'Mesaj silindi.' && (await p.mesaj('Teşekkürler').count()) === 0) && await s.evaluate(() => document.activeElement !== document.body));
  await p.bitir('silerken Escape');
});

await bolum('ağ', async () => {
  let birak;
  const p = await ac({ saat: true, bekle: false, hazirla: (d) => { d.ariza['chat_stream.get_messages'] = () => new Promise((r) => { birak = () => r(undefined); }); return ornekKonusma(d); } });
  const { s, d, kutu } = p;
  const uyari = s.locator('.cs-uyari');
  adim('ağ: ilk yüklemede “Mesajlar yükleniyor…” yazdı ve liste sessiz', await gorunur(s.getByText('Mesajlar yükleniyor…')) && (await s.locator('.cs-mesajlar').getAttribute('aria-live')) === 'off');
  await olur(() => Boolean(birak));
  delete d.ariza['chat_stream.get_messages'];
  birak();
  adim('ağ: mesajlar gelince yazı kalktı', await gorunur(p.mesaj('Teşekkürler')) && (await s.getByText('Mesajlar yükleniyor…').count()) === 0);
  await s.clock.runFor(1500);
  adim('ağ: ilk dolumdan sonra liste yeni mesajı duyurur', (await s.locator('.cs-mesajlar').getAttribute('aria-live')) === 'polite');
  d.ariza['chat_stream.get_messages'] = () => ({ durum: 500, govde: {} });
  const once = p.say('get_messages');
  await s.clock.runFor(5100);
  await olur(() => p.say('get_messages') > once);
  await s.waitForTimeout(100);
  adim('ağ: tek başarısız yenileme uyarmadı', (await uyari.innerText()) === '');
  await s.clock.runFor(5100);
  adim('ağ: art arda başarısız yenileme uyardı', await gorunur(uyari.getByText('Mesajlar şu anda alınamıyor.'), 2000));
  delete d.ariza['chat_stream.get_messages'];
  await s.clock.runFor(5100);
  adim('ağ: yenileme düzelince uyarı kalktı', await olur(async () => (await uyari.innerText()) === ''));
  d.ariza['raven_message.send_message'] = () => new Promise(() => {});
  await kutu.fill('asılı');
  await p.gonder();
  await olur(() => p.say('send_message') === 1);
  const istek = p.say('get_messages');
  await s.clock.runFor(12100);
  adim('ağ: süre aşımında mesajın gitmiş olabileceği yazdı, yazı durdu', await gorunur(s.getByText('Mesaj gitmiş olabilir. Önce mesajlara bakın.'), 2000) && (await kutu.inputValue()) === 'asılı' && p.say('get_messages') > istek);
  await p.bitir('ağ');
});

await bolum('dar yükseklik', async () => {
  for (const [boy, buyuk] of [[480, false], [640, true], [480, true]]) {
    const ad = `320x${boy}${buyuk ? ' %200' : ''}`;
    const p = await ac({ en: 320, boy, reducedMotion: 'reduce', hazirla: ornekKonusma });
    const { s, d } = p;
    if (buyuk) await s.addStyleTag({ content: 'html { font-size: 200% }' });
    let birak;
    d.ariza.upload_file_with_message = () => new Promise((r) => { birak = () => r(undefined); });
    await p.dosyaSec(dosya('uzun adlı bir teklif dosyası.png', pngYap(60, 40), 'image/png'));
    await p.gonder();
    await gorunur(s.locator('.cs-dosya-durum', { hasText: 'denetleniyor' }));
    const iptal = s.getByRole('button', { name: /^İptal/ });
    const yer = await s.evaluate(() => { const b = document.querySelector('.cs-konusma'), i = [...b.querySelectorAll('.cs-dosya-dugmeler button')].at(-1).getBoundingClientRect(), r = b.querySelector('.cs-dosya-satiri').getBoundingClientRect(); return { kaydi: b.scrollTop, boy: b.scrollHeight, gorunen: b.clientHeight, iptal: [i.top, i.bottom], satir: [r.top, r.bottom], bolum: [...b.children].map((e) => `${e.className}:${e.offsetHeight}`).join(' ') }; });
    adim(`${ad}: “İptal” kaydırmadan görünüyor`, await gorundu(iptal, false), JSON.stringify(yer));
    d.ariza['reactions.react'] = () => ({ durum: 500, govde: {} });
    await s.locator('.cs-tepki').first().click();
    await gorunur(s.getByText('Tepki kaydedilemedi.'));
    await p.dugme('Yanıtla', p.mesaj('çizime bakabilir')).click();
    const o = await s.evaluate(() => {
      const b = document.querySelector('.cs-konusma'), l = document.querySelector('.cs-mesajlar'), u = b.querySelector('.cs-ust');
      const cocuk = [...b.children].filter((e) => getComputedStyle(e).position !== 'absolute' && e.getClientRects().length).map((e) => e.getBoundingClientRect());
      return { liste: l.clientHeight, baslikKesik: u.scrollHeight > u.clientHeight + 1, ustuste: cocuk.some((k, i) => i && k.top < cocuk[i - 1].bottom - 1), gizli: b.scrollHeight - b.clientHeight, kayar: getComputedStyle(b).overflowY, sayfa: document.documentElement.scrollHeight - innerHeight };
    });
    adim(`${ad}: dosya, yanıt ve uyarı birlikteyken mesajlara yer kaldı, parçalar üst üste binmedi`, o.liste >= 120 && !o.baslikKesik && !o.ustuste && (o.gizli <= 0 || o.kayar === 'auto') && o.sayfa <= 0, JSON.stringify(o));
    // WebKit odaklanan kutuyu bir kare sonra bir kez ekrana getirir. Kişinin sonraki kaydırması yerinde kalır.
    await s.waitForTimeout(150);
    const ulasilan = [];
    for (const yer of [s.locator('.cs-konusma .cs-baslik').first(), iptal, s.locator('.cs-gonder'), p.dugme('Yanıttan vazgeç')]) ulasilan.push(await gorundu(yer, true));
    adim(`${ad}: başlık, “İptal”, “Gönder” ve “Vazgeç” erişilebilir`, ulasilan.every(Boolean), ulasilan.join());
    await p.cek(`${ad.replace(' %', '-yazi')}-hepsi`);
    birak?.();
    if (await s.locator('.cs-geri').count()) await s.locator('.cs-geri').click();
    if (buyuk) {
      await s.getByRole('searchbox').fill('kalem');
      await gorunur(s.locator('.cs-sonuc').first());
      const en = await s.locator('.cs-ara-kutu').evaluate((e) => e.getBoundingClientRect().width);
      adim(`${ad}: arama kutusu geniş`, en >= 240, `${en}px`);
    }
    await p.bitir(ad);
  }
});

await bolum('işaretler', async () => {
  const p = await ac({ hazirla: ornekKonusma, forcedColors: motorAdi === 'chromium' ? 'active' : 'none' });
  const { s } = p;
  const yer = p.mesaj('Rafın son hâli');
  await p.kutu.click();
  await s.keyboard.press(SEKME);
  await p.dugme('Tepki ver', yer).focus();
  await s.keyboard.press('Enter');
  const secili = s.getByRole('menuitemcheckbox', { name: 'Beğendim', exact: true });
  await gorunur(secili);
  adim('işaret: seçili tepkide onay işareti var, öteki tepkide yok', await secili.evaluate((e) => getComputedStyle(e, '::before').content.includes('✓') && getComputedStyle(e.nextElementSibling, '::before').content === 'none'));
  adim('işaret: seçili tepki doğru bildirildi', (await secili.getAttribute('aria-checked')) === 'true');
  await p.cek('tepki-menusu-klavye-zorunlu-renk');
  await s.keyboard.press('Enter');
  const duyuru = s.locator('.cs-konusma > .cs-gizli-yazi');
  adim('işaret: “Tepki kaldırıldı.” duyuruldu', await olur(async () => (await duyuru.textContent()) === 'Tepki kaldırıldı.'));
  await yer.locator('.cs-tepki').first().click();
  adim('işaret: “Tepki eklendi.” duyuruldu', await olur(async () => (await duyuru.textContent()) === 'Tepki eklendi.'));
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Sil' }).click();
  const okunan = await s.evaluate(() => document.querySelector('dialog[open]').getAttribute('aria-describedby').split(' ').map((k) => document.getElementById(k)?.textContent).join(' '));
  adim('işaret: silme penceresi mesajın özetini de okutuyor', okunan.includes('Teşekkürler') && okunan.includes('Geri alınamaz.'), okunan);
  await p.bitir('işaret');
});
await bolum('klavyeyle tepki', async () => {
  for (const tema of ['acik', 'koyu']) {
    const p = await ac({ en: 320, boy: 640, tema, reducedMotion: 'reduce', hazirla: ornekKonusma });
    await p.kutu.click();
    await p.s.keyboard.press(SEKME);
    await p.dugme('Tepki ver', p.mesaj('Teşekkürler')).focus();
    await p.s.keyboard.press('Enter');
    await p.s.keyboard.press('ArrowRight');
    const cizgi = await p.s.evaluate(() => { const e = document.activeElement, c = getComputedStyle(e); return c.textDecorationLine === 'underline' && c.textDecorationThickness === '3px' && c.outlineStyle === 'none' && getComputedStyle(e, '::after').content === 'none'; });
    adim(`klavyeyle tepki ${tema}: emojinin altında tek düz çizgi var`, cizgi);
    await p.cek(`320x640-${tema}-tepki-menusu-klavye`);
    await p.bitir(`klavyeyle tepki ${tema}`);
  }
});

await bolum('eski sunucu', async () => {
  for (const kod of [417, 404]) {
    const p = await ac({ saat: true, hazirla: (d) => { d.eskiSunucu = kod; const o = ornekKonusma(d); d.mesaj({ text: '<p><span data-type="teamMention" data-id="devs">@devs</span> bakın</p>' }); d.dosyaMesaji('ikinci.png', pngYap(60, 40)); return o; } });
    const { s, d, kutu } = p;
    const ad = `eski sunucu ${kod}`;
    const HAZIR_DEGIL = 'Bu özellik henüz hazır değil.';
    const yeniUcSayisi = () => d.istekler.filter((i) => /^cronbi_chat\.(panel|teams)\./.test(i.yontem)).length;
    adim(`${ad}: resmin yerinde sakin cümle var, “Yeniden dene” yok`, await gorunur(s.locator('.cs-resim-bekle', { hasText: HAZIR_DEGIL }).first()) && (await s.getByRole('button', { name: /Yeniden dene/ }).count()) === 0);
    await p.dugme('İndir: Aralık ayı fiyat teklifi uzun adlı belge.pdf').click();
    adim(`${ad}: dosya açılmayınca sakin cümle çıktı`, await gorunur(s.locator('.cs-dosya-durum', { hasText: HAZIR_DEGIL })));
    const once = yeniUcSayisi();
    const mesajIstegi = p.say('get_messages');
    for (let i = 0; i < 4; i += 1) { await s.clock.runFor(5100); await s.waitForTimeout(80); }
    adim(`${ad}: yenileme sürdü, olmayan uçlar yeniden sorulmadı`, p.say('get_messages') > mesajIstegi && yeniUcSayisi() === once && d.istekler.filter((i) => i.yontem.endsWith('files.read')).length <= 2, `${once} → ${yeniUcSayisi()}`);
    await kutu.fill('eski sunucuya yazı');
    await p.dugme('Yanıtla', p.mesaj('çizime bakabilir')).click();
    await p.gonder();
    adim(`${ad}: yazma ve yanıt çalıştı`, await gorunur(p.mesaj('eski sunucuya yazı')) && p.son('send_message')?.is_reply === true);
    await p.mesaj('Rafın son hâli').locator('.cs-tepki').first().click();
    adim(`${ad}: tepki çalıştı`, await olur(() => !JSON.parse(p.resim.message_reactions)['👍'].users.includes(BEN)));
    await kutu.pressSequentially('/kal');
    adim(`${ad}: ürün seçimi çalıştı`, await gorunur(s.getByRole('option', { name: /Kırmızı Kalem/ })));
    await s.keyboard.press('Escape');
    await kutu.fill('');
    await kutu.pressSequentially('@ış');
    adim(`${ad}: kişiye seslenme listesi açıldı`, await gorunur(s.getByRole('option', { name: /Işıl/ })));
    await s.keyboard.press('Escape');
    await kutu.fill('');
    await p.dosyaSec(dosya('yeni.txt', 'x'));
    await p.gonder();
    adim(`${ad}: dosya gitti`, await olur(() => d.yuklemeler.length === 1 || p.say('upload_file_with_message') === 1) && await gorunur(p.mesaj('yeni.txt')));
    await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
    await s.getByRole('menuitem', { name: 'Düzenle' }).click();
    await kutu.press('End');
    await kutu.pressSequentially(' ek');
    await p.gonder();
    adim(`${ad}: düzenleme sakin cümle yazdı, yazı kutuda durdu`, await gorunur(s.locator('.cs-uyari', { hasText: HAZIR_DEGIL })) && (await kutu.inputValue()).endsWith('ekliyorum. ek'));
    await p.dugme('Düzenlemekten vazgeç').click();
    await p.dugme('Diğer', p.mesaj('eski sunucuya yazı')).click();
    await s.getByRole('menuitem', { name: 'Sil' }).click();
    await p.dugme('Mesajı sil').click();
    adim(`${ad}: silme çalıştı`, await olur(async () => (await p.mesaj('eski sunucuya yazı').count()) === 0));
    await s.locator('.cs-geri').click();
    await s.getByRole('searchbox').fill('kalem');
    adim(`${ad}: arama sakin cümle yazdı`, await gorunur(s.locator('.cs-ara-durum', { hasText: HAZIR_DEGIL })) && !(await s.locator('.cs-ara-yeniden').isVisible()));
    await s.getByRole('searchbox').fill('');
    adim(`${ad}: kanal listesi duruyor, yeni kod istenmedi`, await s.locator('[data-kanal="satis"]').isVisible() && d.kodSayisi <= 1, `kod ${d.kodSayisi}`);
    await p.bitir(ad);
  }
});

// --- Ölçümler: yazı, dokunma alanı, karşıtlık, taşma ve odak -----------------------
const OLC = () => {
  const kok = document.querySelector('.cronbi-sohbet');
  const gorunen = (e) => { const s = getComputedStyle(e); return e.getClientRects().length > 0 && s.visibility !== 'hidden' && s.opacity !== '0' && !e.closest('.cs-gizli-yazi, .us-duyuru, [inert]'); };
  const hepsi = [...kok.querySelectorAll('*')].filter(gorunen);
  const yazili = hepsi.filter((e) => [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()));
  const tuval = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const renk = (r) => { tuval.clearRect(0, 0, 1, 1); tuval.fillStyle = r; tuval.fillRect(0, 0, 1, 1); return [...tuval.getImageData(0, 0, 1, 1).data]; };
  const isik = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const zemin = (e) => { for (let x = e; x; x = x.parentElement) { const p = renk(getComputedStyle(x).backgroundColor); if (p[3] > 250) return p; } return [255, 255, 255]; };
  let karsitlik = [99, ''], yazi = [99, ''], hedef = [999, ''];
  for (const e of yazili) {
    const s = getComputedStyle(e), a = isik(renk(s.color)), b = isik(zemin(e));
    const oran = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const ad = `${e.className}:${e.textContent.trim().slice(0, 20)}`;
    if (oran < karsitlik[0] && !e.closest(':disabled')) karsitlik = [Math.round(oran * 100) / 100, ad];
    if (parseFloat(s.fontSize) < yazi[0]) yazi = [parseFloat(s.fontSize), ad];
  }
  for (const e of hepsi.filter((x) => x.matches('button, a, input, textarea, [role=option]'))) {
    const k = e.getBoundingClientRect(), enKucuk = Math.min(k.width, k.height);
    if (enKucuk < hedef[0]) hedef = [Math.round(enKucuk * 10) / 10, `${e.className}:${e.textContent.trim().slice(0, 20)}`];
  }
  const kesik = [...kok.querySelectorAll('.cs-ust')].some((e) => gorunen(e) && e.scrollHeight > e.clientHeight + 1);
  const gonder = kok.querySelector('.cs-gonder');
  // Büyük yazıda bölme kendi içinde kayar. “Gönder” o kaydırmayla ekrana gelmelidir.
  const bolme = kok.querySelector('.cs-konusma'), kaydi = bolme?.scrollTop;
  if (bolme && gonder && gonder.getBoundingClientRect().bottom > innerHeight) bolme.scrollTop = bolme.scrollHeight;
  const disarida = Boolean(gonder) && gorunen(gonder) && gonder.getBoundingClientRect().bottom > innerHeight + 0.5;
  if (bolme) bolme.scrollTop = kaydi;
  const tasan = hepsi.find((e) => { const k = e.getBoundingClientRect(); return k.width > 1 && (k.right > innerWidth + 1 || k.left < -1); });
  return {
    kesik, disarida, karsitlik, yazi, hedef, tasma: document.documentElement.scrollWidth - innerWidth, tasan: tasan ? `${tasan.className}:${tasan.textContent.trim().slice(0, 20)}` : '',
    icTasma: [...kok.querySelectorAll('.cs-konusma, .cs-mesajlar, .cs-dosyalar, .cs-ara-yeri, .us-liste, .cs-pencere')].filter((e) => gorunen(e) && e.scrollWidth > e.clientWidth + 1).map((e) => e.className).join(),
  };
};
async function olc(p, ad) {
  const o = await p.s.evaluate(OLC);
  const iyi = o.yazi[0] >= 14 && o.hedef[0] >= 43.9 && o.karsitlik[0] >= 4.5 && o.tasma <= 0 && !o.tasan && !o.icTasma && !o.kesik && !o.disarida;
  adim(`ölçüm ${ad}: yazı ≥14, hedef ≥44, karşıtlık ≥4,5, taşma ve kesilme yok`, iyi, `yazı ${o.yazi[0]}, hedef ${o.hedef.join(' ')}, karşıtlık ${o.karsitlik.join(' ')}${iyi ? '' : ' ' + JSON.stringify(o)}`);
}
/** Ekranları sırayla gezer: konuşma, liste, onay, düzenleme, dosyalar ve arama. */
async function gez(p, ad, { cekim = false } = {}) {
  const { s, d } = p;
  const cek = (ek) => (cekim ? p.cek(`${ad}-${ek}`) : null);
  await s.locator('.cs-mesajlar').evaluate((l) => { l.scrollTop = 200; });
  await gorunur(s.locator('img.cs-resim'));
  await olc(p, `${ad} konuşma`);
  await cek('konusma-1');
  await s.locator('.cs-mesajlar').evaluate((l) => { l.scrollTop = l.scrollHeight; });
  await cek('konusma-2');
  await p.dugme('Tepki ver', p.mesaj('Teşekkürler')).click();
  await olc(p, `${ad} tepki menüsü`);
  await cek('tepki-menusu');
  await s.keyboard.press('Escape');
  await p.kutu.click();
  await p.kutu.pressSequentially('@');
  await gorunur(s.getByRole('option').first());
  await olc(p, `${ad} seslenme listesi`);
  await cek('seslenme');
  await s.keyboard.press('Escape');
  await p.kutu.fill('');
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Sil' }).click();
  await olc(p, `${ad} silme onayı`);
  await cek('silme');
  await s.keyboard.press('Escape');
  await p.dugme('Diğer', p.mesaj('Teşekkürler')).click();
  await s.getByRole('menuitem', { name: 'Düzenle' }).click();
  await olc(p, `${ad} düzenleme`);
  await cek('duzenleme');
  await s.keyboard.press('Escape');
  await p.dosyaSec(dosya('virus uzun adlı deneme dosyası.pdf', 'x'), dosya('rapor.png', pngYap(60, 40), 'image/png'));
  let birak;
  d.ariza.upload_file_with_message = (g) => (g.file.ad === 'rapor.png' ? new Promise((r) => { birak = () => r(undefined); }) : undefined);
  await p.gonder();
  await gorunur(s.locator('.cs-dosya-durum', { hasText: 'denetleniyor' }));
  await olc(p, `${ad} dosya hatası ve yükleme`);
  await cek('dosyalar');
  birak?.();
  if (await s.locator('.cs-geri').isVisible()) await s.locator('.cs-geri').click();
  await s.getByRole('searchbox').click();
  await s.getByRole('searchbox').fill('kalem');
  await gorunur(s.locator('.cs-sonuc').first());
  await olc(p, `${ad} arama`);
  await cek('arama');
}
for (const [en, boy, tema, buyuk] of [[320, 640, 'acik'], [320, 640, 'koyu'], [320, 640, 'acik', true], [360, 740, 'koyu'], [375, 667, 'acik'], [390, 844, 'koyu'], [844, 390, 'acik'], [768, 1024, 'koyu'], [1280, 800, 'acik'], [1280, 800, 'koyu']]) {
  const ad = `${en}x${boy}-${tema}${buyuk ? '-yazi200' : ''}`;
  await bolum(`ölçüm ${ad}`, async () => {
    // Hareket kapalıdır: ölçüm açılış hareketinin ortasına denk gelmez.
    const p = await ac({ en, boy, tema, reducedMotion: 'reduce', hazirla: (d) => { d.takimUcu = 'var'; return ornekKonusma(d); } });
    if (buyuk) await p.s.addStyleTag({ content: 'html { font-size: 200% }' });
    await gez(p, ad, { cekim: en === 320 || en === 1280 });
    await p.bitir(`ölçüm ${ad}`);
  });
}

await bolum('kısa ekran', async () => {
  const p = await ac({ en: 320, boy: 480, hazirla: ornekKonusma });
  const oran = () => p.s.evaluate(() => document.querySelector('.cs-mesajlar').getBoundingClientRect().height / innerHeight);
  const bos = await oran();
  adim('320x480: mesaj alanı ekranın en az yarısı', bos >= 0.5, bos.toFixed(2));
  await p.dosyaSec(...[1, 2, 3, 4].map((i) => dosya(`dosya ${i}.txt`, 'x')));
  const dolu = await oran();
  adim('320x480: dört dosya eklenince de mesajlar görünüyor', dolu >= 0.4, dolu.toFixed(2));
  adim('320x480: dosya eklenince son mesaj görünür kaldı', await olur(() => p.s.evaluate(() => { const l = document.querySelector('.cs-mesajlar'); return l.scrollHeight - l.scrollTop - l.clientHeight < 2; })));
  await p.cek('320x480-dort-dosya');
  await p.bitir('320x480');
});

await bolum('klavye odağı', async () => {
  const p = await ac({ hazirla: ornekKonusma });
  const { s } = p;
  await gorunur(p.mesaj('Teşekkürler'));
  await p.kutu.click();
  await s.keyboard.press(SEKME);
  adim('odak: kutudan sonra “Gönder” gelir', await odakta(s.locator('.cs-gonder')));
  await s.keyboard.press(`Shift+${SEKME}`);
  await s.keyboard.press(`Shift+${SEKME}`);
  adim('odak: kutudan önce “Dosya ekle” gelir', await odakta(p.dugme('Dosya ekle')));
  const gezilen = [];
  for (let i = 0; i < 16; i += 1) {
    gezilen.push(await s.evaluate(() => {
      const e = document.activeElement, st = getComputedStyle(e), sonra = getComputedStyle(e, '::after');
      const halka = (st.outlineStyle !== 'none' && parseFloat(st.outlineWidth) > 0) || (st.boxShadow !== 'none' && !e.matches('dialog'));
      const altCizgi = st.textDecorationLine.includes('underline') && parseFloat(st.textDecorationThickness) >= 3;
      const seridi = sonra.content !== 'none' && parseFloat(sonra.height) === 3 && sonra.position === 'absolute';
      const kenar = parseFloat(st.borderBottomWidth) >= 3 || parseFloat(st.borderTopWidth) >= 3;
      const ic = [...e.querySelectorAll('.cs-geri-yazi, .cs-satir-ad')].some((x) => getComputedStyle(x).textDecorationLine.includes('underline'));
      return { ad: e.getAttribute('aria-label') || e.textContent.slice(0, 20), halka, isaret: altCizgi || seridi || kenar || ic };
    }));
    await s.keyboard.press(`Shift+${SEKME}`);
  }
  adim('odak: hiçbir öğede çevreleyen halka yok', gezilen.every((g) => !g.halka), JSON.stringify(gezilen.filter((g) => g.halka)));
  adim('odak: her öğede görünür işaret var', gezilen.every((g) => g.isaret), JSON.stringify(gezilen.filter((g) => !g.isaret)));
  await p.bitir('odak');
});

await bolum('hareket', async () => {
  for (const az of [false, true]) {
    const p = await ac({ hazirla: ornekKonusma, reducedMotion: az ? 'reduce' : 'no-preference' });
    await p.dugme('Tepki ver', p.mesaj('Teşekkürler')).click();
    const sure = await p.s.evaluate(() => ['.cs-acilir[data-acik="evet"]', '.cs-seslenme-secimi .us-yuzey', '.cs-pencere', '.cs-birak', '.cs-mesaj', '.cs-ekle'].flatMap((x) => {
      const st = getComputedStyle(document.querySelector(x));
      return st.transitionDuration.split(',').map((t) => [x, parseFloat(t), st.transitionTimingFunction.includes('cubic-bezier(0.65, 0, 0.35, 1)')]);
    }));
    adim(az ? 'hareket: az hareket tercihinde geçiş yok' : 'hareket: süre pozitif, eğri ortak', sure.every(([, t, egri]) => (az ? t === 0 : t > 0 && egri)), JSON.stringify(sure.filter(([, t, e]) => (az ? t !== 0 : !(t > 0 && e)))));
    await p.bitir(`hareket ${az ? 'az' : 'normal'}`);
  }
});

await tarayici.close();
site.kapat();
console.log(`TOPLAM ${gecen + kalan} adım, ${gecen} geçti, ${kalan} kaldı, ${Math.round(performance.now() / 1000)} sn`);
process.exitCode = kalan ? 1 : 0;
