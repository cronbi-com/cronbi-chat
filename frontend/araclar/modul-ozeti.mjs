// Sohbet modülünün özet dosyasını yazar ve modülün kopyalarını yeniler.
//
//   node frontend/araclar/modul-ozeti.mjs                    özeti ve bu depodaki kopyayı yeniler
//   node frontend/araclar/modul-ozeti.mjs --hedef <klasör>   ayrıca bütün modülü verilen klasöre kopyalar
//   node frontend/araclar/modul-ozeti.mjs --denetle          yazmaz, fark varsa 1 koduyla biter
//
// Özet dosyası `ozet.json` modülle birlikte taşınır. Kopyayı taşıyan depo dosyalarını bu özetle denetler.
import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const yol = (goreli) => fileURLToPath(new URL(goreli, import.meta.url));
const MODUL = yol('../sohbet-modulu/');
const RAVEN = yol('../../cronbi_chat/public/urun-secimi/');
const OZET = 'ozet.json';
// Raven sayfası yalnız ürün seçimini kullanır.
const RAVEN_DOSYALARI = ['urun-secimi.js', 'urun-secimi.css'];

/** Klasördeki dosyaların özeti. Anahtar dosya adı, değer SHA-256 özetidir. */
export function ozetCikar(klasor) {
  const adlar = readdirSync(klasor).filter((ad) => ad !== OZET && !ad.startsWith('.')).sort();
  return Object.fromEntries(adlar.map((ad) => [ad, createHash('sha256').update(readFileSync(join(klasor, ad))).digest('hex')]));
}

/** Özete uymayan dosyaların adları. Eksik ve fazla dosya da farktır. */
export function farklar(klasor, beklenen, yalniz = null) {
  const bulunan = ozetCikar(klasor);
  const adlar = yalniz ?? [...new Set([...Object.keys(beklenen), ...Object.keys(bulunan)])];
  return adlar.filter((ad) => beklenen[ad] !== bulunan[ad]).sort();
}

export function denetle(modul = MODUL, raven = RAVEN) {
  const dosya = join(modul, OZET);
  const beklenen = existsSync(dosya) ? JSON.parse(readFileSync(dosya, 'utf8')) : {};
  return [
    ...farklar(modul, beklenen).map((ad) => `frontend/sohbet-modulu/${ad}`),
    ...farklar(raven, beklenen, RAVEN_DOSYALARI).map((ad) => `cronbi_chat/public/urun-secimi/${ad}`),
  ];
}

function yenile(hedef) {
  const ozet = ozetCikar(MODUL);
  writeFileSync(join(MODUL, OZET), `${JSON.stringify(ozet, null, 2)}\n`);
  for (const ad of RAVEN_DOSYALARI) copyFileSync(join(MODUL, ad), join(RAVEN, ad));
  if (!hedef) return;
  for (const ad of [...Object.keys(ozet), OZET]) copyFileSync(join(MODUL, ad), join(hedef, ad));
  const fazla = farklar(hedef, ozet);
  if (fazla.length) throw new Error(`Hedef klasörde modülde olmayan dosya var: ${fazla.join(', ')}`);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv.includes('--denetle')) {
    const fark = denetle();
    if (fark.length) console.error(`Özete uymayan dosyalar: ${fark.join(', ')}\nKomut: node frontend/araclar/modul-ozeti.mjs`);
    process.exit(fark.length ? 1 : 0);
  }
  const sira = process.argv.indexOf('--hedef');
  if (sira !== -1 && !process.argv[sira + 1]) throw new Error('--hedef bir klasör ister.');
  yenile(sira === -1 ? null : process.argv[sira + 1]);
}
