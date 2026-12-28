/**
 * Mesajlarda arama. Bu dosya ve arama.css, kişi arama kutusuna girince indirilir.
 * Yalnız kişinin üyesi olduğu kanallar aranır. Bunu sunucu sağlar.
 */
import { HAZIR_DEGIL, katla, oge, zamanYaz } from './ortak.js';

const BEKLEME_MS = 250;
const EN_AZ_HARF = 2;
const YAZILAR = {
  kisa: 'En az iki harf yazın.',
  araniyor: 'Aranıyor…',
  bos: 'Bu yazıyla eşleşen mesaj bulunamadı.',
  cokSik: 'Çok sık arama yaptınız. Bir dakika sonra yeniden deneyin.',
  hata: 'Arama şu anda çalışmıyor. Yeniden deneyin.',
  dahaVar: 'Yalnız en yeni sonuçlar görünüyor. Aradığınız mesaj burada yoksa daha ayrıntılı yazın.',
};

/** Yazıyı `[parça, eşleşti mi]` çiftlerine ayırır. Büyük, küçük ve Türkçe harf farkı aranmaz. */
export function eslesmeleriAyir(yazi, aranan) {
  const duz = katla(yazi);
  const parca = katla(aranan.normalize('NFC')).replace(/\s+/g, ' ').trim();
  const sonuc = [];
  let yer = 0;
  for (let i = parca ? duz.indexOf(parca) : -1; i !== -1; i = duz.indexOf(parca, yer)) {
    if (i > yer) sonuc.push([yazi.slice(yer, i), false]);
    yer = i + parca.length;
    sonuc.push([yazi.slice(i, yer), true]);
  }
  if (yer < yazi.length) sonuc.push([yazi.slice(yer), false]);
  return sonuc;
}

/**
 * `ara(metin, isaret)` sunucuya sorar. `ac(sonuc)` bulunan mesajı açar.
 * `izinli(kanal)` kişinin kanalı hâlâ gördüğünü söyler. Göremediği kanalın sonucu yazılmaz.
 * `gorunum(acik)` arama açılınca kanal listesini gizler, kapanınca gösterir.
 */
export function aramayiKur({ girdi, temizle, yer, ara, ac, izinli, gorunum, kisiAdi, kanalAdi, modulAdresi }) {
  const stil = oge('link', { rel: 'stylesheet', href: new URL('arama.css', new URL(modulAdresi, location.href)).href });
  document.head.append(stil);
  const yazi = oge('p', { class: 'cs-bos cs-ara-durum', role: 'status' });
  const yeniden = oge('button', { type: 'button', class: 'cs-yazi-dugmesi cs-ara-yeniden', onclick: () => { girdi.focus(); basla(0); } }, 'Yeniden dene');
  const liste = oge('ul', { class: 'cs-sonuclar', 'aria-label': 'Bulunan mesajlar' });
  const not = oge('p', { class: 'cs-bos' }, YAZILAR.dahaVar);
  yer.replaceChildren(yazi, yeniden, liste, not);

  let sayac = 0;
  let istek = null;
  let sonMetin = null;

  const durdur = () => {
    clearTimeout(sayac);
    istek?.abort();
    istek = null;
  };
  const goster = (metin, { satirlar = [], dahaVar = false, hata = false } = {}) => {
    yazi.textContent = metin;
    yeniden.hidden = !hata;
    not.hidden = !dahaVar;
    liste.inert = false;
    liste.removeAttribute('aria-busy');
    liste.replaceChildren(...satirlar);
  };

  const sayiYaz = (sayi) => (sayi ? `${sayi} mesaj bulundu.` : YAZILAR.bos);

  function satir(sonuc, aranan) {
    const kanal = kanalAdi(sonuc.channel_id);
    return oge('li', { 'data-sonuc-kanali': sonuc.channel_id },
      oge('button', { type: 'button', class: 'cs-satir cs-sonuc', onclick: (olay) => {
        liste.querySelector('[data-son]')?.removeAttribute('data-son');
        olay.currentTarget.dataset.son = 'evet';
        ac(sonuc);
      } },
        oge('span', { class: 'cs-satir-metin' },
          oge('span', { class: 'cs-satir-ad' }, sonuc.thread ? `${kanal}, konu dizisi` : kanal),
          oge('span', { class: 'cs-satir-alt' }, `${kisiAdi(sonuc)}, ${zamanYaz(sonuc.creation)}`),
          oge('span', { class: 'cs-sonuc-ozet' },
            ...eslesmeleriAyir(String(sonuc.excerpt || ''), aranan).map(([parca, esler]) => (esler ? oge('mark', {}, parca) : parca))))));
  }

  async function sor(metin) {
    const benim = (istek = new AbortController());
    try {
      const yanit = await ara(metin, benim.signal);
      if (benim !== istek) return;
      const bulunan = (Array.isArray(yanit?.messages) ? yanit.messages : []).filter((s) => izinli(s.channel_id));
      goster(sayiYaz(bulunan.length),
        { satirlar: bulunan.map((s) => satir(s, metin)), dahaVar: yanit?.more === true });
    } catch (hata) {
      if (benim !== istek) return;
      sonMetin = null;
      if (hata?.durum === 429) goster(YAZILAR.cokSik);
      else if (hata?.ucYok) goster(HAZIR_DEGIL);
      else goster(YAZILAR.hata, { hata: true });
    }
  }

  function basla(bekleme = BEKLEME_MS) {
    const metin = girdi.value.replace(/\s+/g, ' ').trim();
    temizle.hidden = !girdi.value;
    gorunum(Boolean(metin));
    if (metin === sonMetin) return;
    sonMetin = metin;
    durdur();
    if (!metin) return goster('');
    if (metin.length < EN_AZ_HARF) return goster(YAZILAR.kisa);
    // Yeni sonuç gelene kadar eski satırlar soluk durur ve açılmaz.
    yazi.textContent = YAZILAR.araniyor;
    yeniden.hidden = true;
    not.hidden = true;
    liste.inert = true;
    liste.setAttribute('aria-busy', 'true');
    sayac = setTimeout(() => sor(metin), bekleme);
  }

  const bosalt = () => {
    girdi.value = '';
    basla();
    girdi.focus();
  };
  const tus = (olay) => {
    if (olay.isComposing || olay.keyCode === 229) return;
    if (olay.key === 'Escape' && girdi.value) {
      olay.preventDefault();
      olay.stopPropagation();
      bosalt();
    } else if (olay.key === 'Enter') {
      olay.preventDefault();
      basla();
    }
  };
  const yazildi = () => basla();
  girdi.addEventListener('input', yazildi);
  girdi.addEventListener('keydown', tus);
  temizle.addEventListener('click', bosalt);
  basla();

  return {
    /** Kişinin artık göremediği kanalların sonuçları kalkar. */
    suz(gorulen = izinli) {
      const kalkan = [...liste.children].filter((li) => !gorulen(li.dataset.sonucKanali));
      if (!kalkan.length) return;
      const odakGider = kalkan.some((li) => li.contains(document.activeElement));
      kalkan.forEach((li) => li.remove());
      if (!liste.children.length) not.hidden = true;
      // Yeni arama sürüyorsa “Aranıyor…” yazısı durur.
      if (!liste.inert) yazi.textContent = sayiYaz(liste.children.length);
      if (odakGider) girdi.focus({ preventScroll: true });
    },
    kaldir() {
      durdur();
      stil.remove();
    },
  };
}
