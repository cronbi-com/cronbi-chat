// “/” komutunun okunma kuralları. Tarayıcı istemez.
// Çalıştırma: node --test frontend/testler/urun-komutu.test.mjs
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { baglantilariKaydir, komutuCoz, urunEtiketi, urunKaynagiKur } from '../sohbet-modulu/urun-secimi.js';

const komut = (bas) => ({ tur: 'komut', bas });
const ara = (bas, metin, acik) => ({ tur: 'ara', bas, metin, acik });

test('“/” ve komutun ilk harfleri komut satırını açar', () => {
  assert.deepEqual(komutuCoz('/'), komut(0));
  assert.deepEqual(komutuCoz('merhaba /'), komut(8));
  assert.deepEqual(komutuCoz('ilk satır\n/'), komut(10));
  for (const metin of ['/ü', '/ür', '/ÜRÜ', '/u', '/uru']) assert.deepEqual(komutuCoz(metin), komut(0), metin);
});

test('“/ürün” yazılınca arama yapılır', () => {
  assert.deepEqual(komutuCoz('/ürün'), ara(0, '', true));
  assert.deepEqual(komutuCoz('/ürün '), ara(0, '', true));
  assert.deepEqual(komutuCoz('/urun kalem'), ara(0, 'kalem', true));
  assert.deepEqual(komutuCoz('/ÜRÜN  Işıklı Kalem '), ara(0, 'Işıklı Kalem', true));
  assert.deepEqual(komutuCoz('Bakın /ürün kalem 1/2 inç'), ara(6, 'kalem 1/2 inç', true));
  assert.deepEqual(komutuCoz('Bakın\u00a0/ürün\u00a0kalem'), ara(6, 'kalem', true));
});

test('“/” ile yazılan tek sözcük de aranır', () => {
  assert.deepEqual(komutuCoz('/kalem'), ara(0, 'kalem', false));
  assert.deepEqual(komutuCoz('/KLM-1'), ara(0, 'KLM-1', false));
  assert.deepEqual(komutuCoz('/şeker'), ara(0, 'şeker', false));
});

test('düz yazı, adres ve yol komut değildir', () => {
  const duzYazilar = [
    '', 'merhaba', 'a/b', 've/veya', 'https://ornek.test/urun/kalem', 'http://', '//', '/usr/bin', '/ kalem', '5 / 3',
    '/k', '/kalem ', '/kalem al', '/-', '/ürünler/x', '/\nkalem', 'x\ufffc/kalem', `/ürün ${'a'.repeat(101)}`, `/${'a'.repeat(101)}`,
  ];
  for (const metin of duzYazilar) assert.equal(komutuCoz(metin), null, JSON.stringify(metin));
});

test('ad ve kod mesaja birlikte yazılır', () => {
  assert.equal(urunEtiketi({ title: 'Kalem', code: 'KLM-1' }), 'Kalem (KLM-1)');
  assert.equal(urunEtiketi({ title: 'KLM-1', code: 'KLM-1' }), 'KLM-1');
  assert.equal(urunEtiketi({ title: 'Kalem', code: '' }), 'Kalem');
});

test('ölçü ve birim yazısı kısa yol sayılır ama açık komut sayılmaz', () => {
  assert.deepEqual(komutuCoz('100 TL /adet'), ara(7, 'adet', false));
  assert.deepEqual(komutuCoz('5 TL /kg'), ara(5, 'kg', false));
});

/** Kutudaki bir düzenlemeyi taklit eder. `bas` ile `son` arası `metin` olur, imleç metnin sonuna gelir. */
function duzenle(kutu, bas, son, metin) {
  const yazi = kutu.yazi.slice(0, bas) + metin + kutu.yazi.slice(son);
  return { yazi, baglantilar: baglantilariKaydir(kutu.baglantilar, kutu.yazi, yazi, bas + metin.length) };
}
const yerler = (kutu) => kutu.baglantilar.map((b) => [kutu.yazi.slice(b.bas, b.son), b.link]);

test('aynı adlı iki ürün kendi bağlantısını korur', () => {
  const kutu = { yazi: 'Kalem Kalem ', baglantilar: [{ bas: 0, son: 5, link: 'a' }, { bas: 6, son: 11, link: 'b' }] };
  assert.deepEqual(yerler(duzenle(kutu, 0, 6, '')), [['Kalem', 'b']]);
  assert.deepEqual(yerler(duzenle(kutu, 6, 12, '')), [['Kalem', 'a']]);
  assert.deepEqual(yerler(duzenle(kutu, 0, 0, 'Bakın ')), [['Kalem', 'a'], ['Kalem', 'b']]);
  assert.deepEqual(yerler(duzenle(kutu, 6, 6, 've ')), [['Kalem', 'a'], ['Kalem', 'b']]);
  assert.deepEqual(yerler(duzenle(kutu, 0, 12, '')), []);
});

test('adının içi değişen ürünün bağlantısı düşer, ek alan ürünün bağlantısı kalır', () => {
  const kutu = { yazi: 'Kalem ve', baglantilar: [{ bas: 0, son: 5, link: 'a' }] };
  assert.deepEqual(yerler(duzenle(kutu, 5, 5, 'i')), [['Kalem', 'a']]);
  assert.deepEqual(yerler(duzenle(kutu, 2, 3, '')), []);
  assert.deepEqual(yerler(duzenle(kutu, 5, 5, ', ')), [['Kalem', 'a']]);
  // İmleç yazının sonunda değilse de sonuç yanlış yere kaymaz.
  assert.deepEqual(baglantilariKaydir(kutu.baglantilar, 'Kalem ve', 'x Kalem ve', 0), [{ bas: 2, son: 7, link: 'a' }]);
});

test('kanalın durumu bir kez sorulur', async () => {
  let sayi = 0;
  const kaynak = urunKaynagiKur(async () => { sayi += 1; return { available: true }; });
  assert.deepEqual(await Promise.all([kaynak.varMi('a'), kaynak.varMi('a')]), [true, true]);
  assert.equal(sayi, 1);
  await kaynak.varMi('b');
  assert.equal(sayi, 2);
});

test('uç hata verirse kanalda ürün yok sayılır, arama hatası bildirilir', async () => {
  const bozuk = urunKaynagiKur(async () => { throw new Error('403'); });
  assert.equal(await bozuk.varMi('a'), false);
  await assert.rejects(bozuk.ara('a', 'x'));
  await assert.rejects(urunKaynagiKur(async () => ({ products: [], error: 'unavailable' })).ara('a', 'x'));
});
