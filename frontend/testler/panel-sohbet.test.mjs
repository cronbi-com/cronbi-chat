// Panel sohbetinin tarayıcı istemeyen kuralları: seslenme, dosya adı, boyut, tepki ve arama vurgusu.
// Çalıştırma: node --test frontend/testler/panel-sohbet.test.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { eslesmeleriAyir } from '../sohbet-modulu/arama.js';
import { ayniDosyaAdi, dosyaAdi } from '../sohbet-modulu/dosya-goster.js';
import { EN_BUYUK_DOSYA, belirsizMi, yuklemeHatasi } from '../sohbet-modulu/dosya.js';
import { silinmisMi } from '../sohbet-modulu/mesaj-listesi.js';
import { tepkileriOku } from '../sohbet-modulu/mesaj-eylemleri.js';
import { boyutYaz, katla, zamanYaz } from '../sohbet-modulu/ortak.js';
import { gonderileniCikar } from '../sohbet-modulu/taslak.js';
import { kendiTakimlari, seslenilecekleriSuz, seslenmeyiCoz } from '../sohbet-modulu/seslenme.js';

const KISILER = ['Işıl Şahin', 'İsmail Öz', 'Ayşe Nur Yılmaz', 'Çağrı Işık'].map((ad, i) => ({ kimlik: `k${i}@ornek.test`, ad }));
const TAKIMLAR = [{ name: 'devs', aliases: ['yazilim'], people: ['Işıl Şahin'] }];
const adlar = (metin) => seslenilecekleriSuz(metin, { kisiler: KISILER, takimlar: TAKIMLAR }).map((s) => s.ad);

test('“@” satır başında, boşluktan ve parantezden sonra seslenmedir', () => {
  assert.deepEqual(seslenmeyiCoz('@'), { bas: 0, metin: '' });
  assert.deepEqual(seslenmeyiCoz('merhaba @ay'), { bas: 8, metin: 'ay' });
  assert.deepEqual(seslenmeyiCoz('bir\n(@ay'), { bas: 5, metin: 'ay' });
  assert.deepEqual(seslenmeyiCoz('＠ışıl'), { bas: 0, metin: 'ışıl' });
  assert.deepEqual(seslenmeyiCoz('@ayşe nur y'), { bas: 0, metin: 'ayşe nur y' });
});

test('e-posta, biten sözcük, öteki satır ve adres seslenme değildir', () => {
  for (const metin of ['', 'a@b', 'ali@ornek.test', '@ayşe ', '@ ', '@ay\nyeni', 'x @a/b', '@/ürün', '@' + 'a'.repeat(60)]) {
    assert.equal(seslenmeyiCoz(metin), null, metin);
  }
});

test('Türkçe harfle de düz harfle de kişi bulunur', () => {
  for (const metin of ['ışıl', 'isil', 'IŞIL', 'Isil']) assert.ok(adlar(metin).includes('Işıl Şahin'), metin);
  assert.deepEqual(adlar('sah'), ['Işıl Şahin']);
  assert.deepEqual(adlar('ayse yil'), ['Ayşe Nur Yılmaz']);
  assert.deepEqual(adlar('ılmaz'), []);
  assert.deepEqual(adlar('is').sort(), ['Işıl Şahin', 'Çağrı Işık', 'İsmail Öz'].sort());
  assert.equal(adlar('is').at(-1), 'Çağrı Işık', 'adı eşleşen, soyadı eşleşenden önce gelir');
});

test('takım adıyla ve öteki adıyla bulunur', () => {
  assert.deepEqual(adlar('dev'), ['devs']);
  assert.deepEqual(adlar('yaz'), ['devs']);
  assert.equal(adlar('').length, 5);
});

test('katlama harf sayısını değiştirmez', () => {
  for (const metin of ['İSTANBUL Iğdır', 'ÇĞÖŞÜ', '👍 İyi']) assert.equal(katla(metin).length, metin.length);
  assert.equal(katla('İSTANBUL Iğdır'), 'istanbul igdir');
});

test('dosya adı adresten okunur', () => {
  assert.equal(dosyaAdi('/private/files/Teklif%20%C3%A7izim.pdf?fid=abc'), 'Teklif çizim.pdf');
  assert.equal(dosyaAdi('/private/files/yuzde%.pdf'), 'yuzde%.pdf');
  assert.equal(dosyaAdi(''), 'Dosya');
});

test('sunucunun ek koyduğu ad aynı dosyadır', () => {
  assert.ok(ayniDosyaAdi('teklif.pdf', 'teklif.pdf'));
  assert.ok(ayniDosyaAdi('teklif.pdf', 'teklif3fa21c.pdf'));
  assert.ok(!ayniDosyaAdi('teklif', 'teklif.pdf'));
  assert.ok(!ayniDosyaAdi('Fiyatı düzelttim', 'teklif.pdf'));
  assert.ok(!ayniDosyaAdi('', 'teklif.pdf'));
});

test('boyut Türkçe yazılır', () => {
  assert.equal(boyutYaz(500), '500 bayt');
  assert.equal(boyutYaz(1536), '2 KB');
  assert.equal(boyutYaz(1.25 * 1024 * 1024), '1,3 MB');
  assert.equal(boyutYaz(undefined), '');
});

test('saat bugün için kısa, eski gün için günlüdür', () => {
  const simdi = new Date('2026-12-28T15:00:00');
  assert.equal(zamanYaz('2026-12-28 09:05:00', simdi), '09:05');
  assert.equal(zamanYaz('2026-12-01 09:05:00', simdi), '1 Aralık 09:05');
  assert.equal(zamanYaz('2025-12-01 09:05:00', simdi), '1 Aralık 2025 09:05');
  assert.equal(zamanYaz('bozuk', simdi), '');
});

test('yükleme hatası nedenini söyler', () => {
  assert.equal(yuklemeHatasi({ durum: 417, tur: 'VirusFoundError' }), 'Bu dosyada virüs bulundu. Dosya gönderilmedi.');
  assert.equal(yuklemeHatasi({ durum: 503, tur: 'ScannerUnavailableError' }), 'Virüs taraması şu anda yapılamıyor. Dosya gönderilmedi. Biraz sonra yeniden deneyin.');
  assert.equal(yuklemeHatasi({ durum: 413 }), 'Dosya çok büyük. Dosya gönderilmedi.');
  assert.equal(yuklemeHatasi({ durum: 417, tur: 'MaxFileSizeReachedError' }), 'Dosya çok büyük. Dosya gönderilmedi.');
  assert.equal(yuklemeHatasi({ durum: 0 }), 'Dosya gönderilemedi. İnternet bağlantınızı ve dosyanın boyutunu denetleyin.');
  for (const bilinmeyen of [{ durum: 500, tur: 'PdfReadError' }, { durum: 502 }]) assert.match(yuklemeHatasi(bilinmeyen), /^Dosya gönderilemedi\. Sunucu bu dosyayı kabul etmedi\./);
  assert.ok(EN_BUYUK_DOSYA <= 25 * 1024 * 1024 && EN_BUYUK_DOSYA > 24 * 1024 * 1024);
});

test('tepkiler okunur, bozuk veri boş sayılır', () => {
  const metin = JSON.stringify({ '👍': { count: 2, users: ['a', 'b'], reaction: '👍', is_custom: 0 }, logo: { count: 1, users: ['a'], reaction: '/files/l.png', is_custom: 1 } });
  assert.deepEqual(tepkileriOku(metin), [
    { anahtar: '👍', tepki: '👍', sayi: 2, kisiler: ['a', 'b'], ozel: false },
    { anahtar: 'logo', tepki: '/files/l.png', sayi: 1, kisiler: ['a'], ozel: true },
  ]);
  for (const bozuk of [null, '', '{', '[]', '"x"', '{"a":null}', '{"a":{"count":0,"users":[]}}']) assert.deepEqual(tepkileriOku(bozuk), []);
});

test('arama sonucu eşleşen yerleri ayırır', () => {
  assert.deepEqual(eslesmeleriAyir('KIRMIZI kalem, kırmızı', 'kırmızı'), [['KIRMIZI', true], [' kalem, ', false], ['kırmızı', true]]);
  assert.deepEqual(eslesmeleriAyir('<b>x</b>', 'yok'), [['<b>x</b>', false]]);
});

test('listeden düşen eski mesaj silinmiş sayılmaz', () => {
  const kalan = [{ name: 'b', creation: '2026-12-02' }, { name: 'c', creation: '2026-12-03' }];
  assert.equal(silinmisMi({ name: 'a', creation: '2026-12-01' }, kalan), false);
  assert.equal(silinmisMi({ name: 'x', creation: '2026-12-02 10' }, kalan), true);
  assert.equal(silinmisMi({ name: 'b', creation: '2026-12-02' }, kalan), false);
  assert.equal(silinmisMi({ name: 'a', creation: '2026-12-01' }, []), true);
});

test('gönderilen yazı taslaktan çıkar, sonradan yazılan kalır', () => {
  const yanit = { kimlik: 'y1' };
  const taslak = (metin, yanitlanan = null, duzenlenen = null) => ({ metin, isaretler: [], yanitlanan, duzenlenen });
  const an = { metin: 'selam', yanitlanan: yanit, duzenlenen: null };
  assert.deepEqual(gonderileniCikar(taslak('selam', yanit), an), taslak(''));
  assert.deepEqual(gonderileniCikar(taslak('selam ek', yanit), an), taslak(' ek'));
  assert.deepEqual(gonderileniCikar(taslak('ek selam', yanit), an), taslak('ek selam'));
  const isaretli = { ...taslak('selam @Işıl ve @Can', yanit), isaretler: [{ bas: 0, son: 5, kisi: 'a' }, { bas: 6, son: 11, kisi: 'b' }, { bas: 15, son: 19, kisi: 'c' }] };
  assert.deepEqual(gonderileniCikar(isaretli, an), { ...taslak(' @Işıl ve @Can'), isaretler: [{ bas: 1, son: 6, kisi: 'b' }, { bas: 10, son: 14, kisi: 'c' }] });
  const yeniYanit = { kimlik: 'y2' };
  assert.deepEqual(gonderileniCikar(taslak('selam', yeniYanit), an), taslak('', yeniYanit));
  // Kişi bu arada düzenlemeye geçti: gönderilen yazı alttaki yarım mesajdan çıkar.
  const kip = { kimlik: 'm1', ilkMetin: 'eski', taslak: taslak('selam', yanit) };
  assert.deepEqual(gonderileniCikar(taslak('eski+', null, kip), an), taslak('eski+', null, { ...kip, taslak: taslak('') }));
});

test('kaydedilen düzenleme kapanır, sonradan yazılan düzenleme sürer', () => {
  const alt = { metin: 'yarım', isaretler: [], yanitlanan: null, duzenlenen: null };
  const kip = { kimlik: 'm1', ilkMetin: 'eski', taslak: alt };
  const an = { metin: 'yeni', yanitlanan: null, duzenlenen: 'm1' };
  assert.deepEqual(gonderileniCikar({ metin: 'yeni', isaretler: [], yanitlanan: null, duzenlenen: kip }, an), alt);
  assert.deepEqual(gonderileniCikar({ metin: 'yeni ek', isaretler: [], yanitlanan: null, duzenlenen: kip }, an), { metin: 'yeni ek', isaretler: [], yanitlanan: null, duzenlenen: { ...kip, ilkMetin: 'yeni' } });
  const baska = { metin: 'yeni', isaretler: [], yanitlanan: null, duzenlenen: { ...kip, kimlik: 'm2' } };
  assert.deepEqual(gonderileniCikar(baska, an), baska);
});

test('takımın kişiye ulaştığını `me` söyler, `me` yoksa `mine` listesine bakılır', () => {
  const takim = (name, me) => ({ name, aliases: [], people: [], ...(me === undefined ? {} : { me }) });
  assert.deepEqual(kendiTakimlari([takim('devs', true), takim('satis', false)], ['satis']), ['devs']);
  assert.deepEqual(kendiTakimlari([takim('devs'), takim('satis')], ['satis']), ['satis']);
  assert.deepEqual(kendiTakimlari([], ['devs']), ['devs']);
});

test('baytlar gittikten sonra kopan yükleme belirsizdir, bilinen hata kesindir', () => {
  for (const durum of [0, 502, 503, 504]) assert.equal(belirsizMi({ durum }, true), true);
  assert.equal(belirsizMi({ durum: 0 }, false), false);
  assert.equal(belirsizMi({ durum: 500 }, true), false);
  assert.equal(belirsizMi({ durum: 503, tur: 'ScannerUnavailableError' }, true), false);
});

test('eski mesajlara bakarken pencereden yeni mesaj silinmiş sayılmaz', () => {
  const pencere = [{ name: 'a', creation: '2026-12-01' }, { name: 'c', creation: '2026-12-03' }];
  assert.equal(silinmisMi({ name: 'z', creation: '2026-12-09' }, pencere, true), false);
  assert.equal(silinmisMi({ name: 'b', creation: '2026-12-02' }, pencere, true), true);
  assert.equal(silinmisMi({ name: 'z', creation: '2026-12-09' }, pencere), true);
});
