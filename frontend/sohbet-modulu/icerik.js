/**
 * Mesajın HTML'i: güvenli gösterim, gönderilecek metin ve düzenlenecek metin.
 */
import { oge } from './ortak.js';

const IZINLI_ETIKETLER = new Set([
  'P', 'BR', 'STRONG', 'B', 'EM', 'I', 'U', 'S', 'A', 'UL', 'OL', 'LI', 'CODE', 'PRE', 'BLOCKQUOTE', 'SPAN',
]);
const ATILANLAR = ['SCRIPT', 'STYLE', 'IFRAME', 'OBJECT', 'IMG', 'SVG', 'VIDEO', 'AUDIO'];

/**
 * Mesajın HTML'ini güvenli bir parçaya çevirir. Yalnız izinli etiketler ve http bağlantıları kalır.
 * `kendi.kimlik` kişinin kimliği, `kendi.takimlar` kişinin takımlarıdır. Kişiye yapılan seslenme ayrı işaretlenir.
 */
export function guvenliIcerik(html, kendi = {}) {
  const kaynak = new DOMParser().parseFromString(`<body>${html || ''}</body>`, 'text/html').body;
  const hedef = document.createDocumentFragment();
  const kopyala = (dugum, ebeveyn) => {
    for (const cocuk of dugum.childNodes) {
      if (cocuk.nodeType === Node.TEXT_NODE) {
        ebeveyn.append(cocuk.textContent);
      } else if (cocuk.nodeType === Node.ELEMENT_NODE) {
        if (ATILANLAR.includes(cocuk.tagName.toUpperCase())) continue;
        if (!IZINLI_ETIKETLER.has(cocuk.tagName)) {
          kopyala(cocuk, ebeveyn);
          continue;
        }
        const seslenme = seslenmeTuru(cocuk);
        if (seslenme) {
          const kimlik = cocuk.getAttribute('data-id');
          const bana = seslenme === 'kisi' ? Boolean(kimlik) && kimlik === kendi.kimlik : Boolean(kendi.takimlar?.includes(kimlik));
          ebeveyn.append(oge('span', { class: 'cs-seslenme', 'data-tur': seslenme, 'data-bana': bana && 'evet' }, cocuk.textContent));
          continue;
        }
        const yeni = document.createElement(cocuk.tagName);
        if (cocuk.tagName === 'A') {
          const adres = cocuk.getAttribute('href') || '';
          if (!/^https?:\/\//i.test(adres)) {
            kopyala(cocuk, ebeveyn);
            continue;
          }
          yeni.href = adres;
          yeni.target = '_blank';
          yeni.rel = 'noopener noreferrer';
        }
        kopyala(cocuk, yeni);
        ebeveyn.append(yeni);
      }
    }
  };
  kopyala(kaynak, hedef);
  return hedef;
}

function seslenmeTuru(e) {
  if (e.tagName !== 'SPAN') return null;
  return { userMention: 'kisi', teamMention: 'takim' }[e.getAttribute('data-type')] || null;
}

/**
 * Gönderilecek paragraf. `isaretler` metindeki bağlantıların ve kişilerin yeridir.
 * Bağlantı `link`, kişi `kisi` ve `ad` taşır. Kalan yazı düz metin olarak eklenir.
 */
export function govdeyiKur(metin, isaretler) {
  const paragraf = document.createElement('p');
  const yaz = (parca) => parca.split('\n').forEach((satir, i) => {
    if (i) paragraf.append(document.createElement('br'));
    if (satir) paragraf.append(satir);
  });
  let yer = metin.length - metin.trimStart().length;
  for (const { bas, son, link, kisi, ad } of [...isaretler].sort((a, b) => a.bas - b.bas)) {
    yaz(metin.slice(yer, bas));
    const yazi = metin.slice(bas, son);
    paragraf.append(kisi
      ? oge('span', { class: 'mention', 'data-type': 'userMention', 'data-id': kisi, 'data-label': ad }, yazi)
      : oge('a', { href: link }, yazi));
    yer = son;
  }
  yaz(metin.slice(yer).trimEnd());
  return paragraf;
}

/**
 * Mesajın HTML'ini yazma kutusunun metnine çevirir: `{ metin, isaretler }`.
 * Kutu kalın yazı, liste ya da kod taşıyamaz. Mesajda böyle bir biçim varsa `null` döner.
 */
export function duzenlemeMetni(html) {
  const kaynak = new DOMParser().parseFromString(`<body>${html || ''}</body>`, 'text/html').body;
  const isaretler = [];
  let metin = '';
  let paragraf = 0;
  const yuru = (dugum) => [...dugum.childNodes].every((cocuk) => {
    if (cocuk.nodeType === Node.TEXT_NODE) {
      if (dugum !== kaynak || cocuk.textContent.trim()) metin += cocuk.textContent.replace(/\u00a0/g, ' ');
      return true;
    }
    if (cocuk.nodeType !== Node.ELEMENT_NODE) return true;
    const bas = metin.length;
    if (cocuk.tagName === 'BR') {
      metin += '\n';
      return true;
    }
    if (cocuk.tagName === 'P' || cocuk.tagName === 'DIV') {
      if (paragraf || metin) metin += '\n';
      paragraf += 1;
      return yuru(cocuk);
    }
    if (cocuk.tagName === 'A') {
      const link = cocuk.getAttribute('href') || '';
      if (cocuk.children.length || !/^(https?:|mailto:|tel:)/i.test(link)) return false;
      metin += cocuk.textContent;
      if (metin.length > bas) isaretler.push({ bas, son: metin.length, link });
      return true;
    }
    if (cocuk.tagName !== 'SPAN') return false;
    const tur = seslenmeTuru(cocuk);
    if (tur) {
      metin += cocuk.textContent;
      const kisi = cocuk.getAttribute('data-id');
      // Takım adı düz yazı olarak döner. Etiketi sunucu yeniden koyar.
      if (tur === 'kisi' && kisi && metin.length > bas) {
        isaretler.push({ bas, son: metin.length, kisi, ad: cocuk.getAttribute('data-label') || cocuk.textContent.replace(/^@/, '') });
      }
      return true;
    }
    if (cocuk.hasAttribute('data-type') || cocuk.hasAttribute('style')) return false;
    return yuru(cocuk);
  });
  return yuru(kaynak) ? { metin, isaretler } : null;
}
