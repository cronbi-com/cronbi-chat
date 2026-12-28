/**
 * Mesajın eylemleri: tepkiler, açılan küçük menü ve silme onayı.
 */
import { oge } from './ortak.js';

export const TEPKILER = [
  ['👍', 'Beğendim'], ['❤️', 'Kalp'], ['😂', 'Komik'], ['🎉', 'Kutlama'],
  ['👀', 'Bakıyorum'], ['✅', 'Tamam'], ['🙏', 'Teşekkür'], ['👎', 'Beğenmedim'],
];
const TEPKI_ADLARI = new Map(TEPKILER);
const ADI_YAZILAN = 8;

/** Mesajın tepkilerini okur. Bozuk veri boş liste sayılır. */
export function tepkileriOku(ham) {
  let veri = ham;
  try { if (typeof veri === 'string') veri = JSON.parse(veri); } catch { return []; }
  if (!veri || typeof veri !== 'object' || Array.isArray(veri)) return [];
  return Object.entries(veri).flatMap(([anahtar, t]) => {
    const kisiler = Array.isArray(t?.users) ? t.users : [];
    const sayi = Number(t?.count) || kisiler.length;
    return sayi > 0 ? [{ anahtar, tepki: t.reaction || anahtar, sayi, kisiler, ozel: Boolean(Number(t.is_custom)) }] : [];
  });
}

/** Mesajın altındaki tepki düğmeleri. Basınca kişinin kendi tepkisi eklenir ya da kalkar. */
export function tepkileriCiz(tepkiler, { ben, adBul, tepkiVer }) {
  if (!tepkiler.length) return null;
  return oge('div', { class: 'cs-tepkiler', role: 'group', 'aria-label': 'Tepkiler', 'aria-live': 'off' }, ...tepkiler.map((t) => {
    const benim = Boolean(ben) && t.kisiler.includes(ben);
    const isaret = t.ozel ? `:${t.anahtar}:` : t.anahtar;
    const baskalari = t.sayi - (benim ? 1 : 0);
    const adlar = t.kisiler.filter((k) => k !== ben).slice(0, ADI_YAZILAN).map(adBul);
    const kalan = baskalari - adlar.length;
    const kimler = [...(benim ? ['siz'] : []), ...adlar, ...(kalan > 0 ? [`${kalan} kişi daha`] : [])].join(', ');
    return oge('button', {
      type: 'button', class: 'cs-tepki', 'aria-pressed': String(benim), 'data-odak': `tepki:${t.anahtar}`,
      'aria-label': `${TEPKI_ADLARI.get(t.anahtar) || isaret} tepkisi. Tepki verenler: ${kimler}`,
      onclick: () => tepkiVer(t),
    }, oge('span', { class: 'cs-tepki-isaret' }, isaret),
    oge('span', { class: 'cs-tepki-sayi' }, benim ? (baskalari ? `Siz +${baskalari}` : 'Siz') : String(t.sayi)));
  }));
}

/**
 * Düğmenin yanında açılan küçük menü. Aynı anda tek menü açıktır.
 *
 * Düğme her seferinde `dugme()` ile yeniden bulunur. Böylece mesaj yenilense de menü yerinde kalır.
 */
export function acilirKur(yer, kaydirilan) {
  const yuzey = oge('div', { class: 'cs-acilir', role: 'menu', 'data-acik': 'hayir' });
  yuzey.inert = true;
  yer.append(yuzey);
  let acik = null;

  const ogeler = () => [...yuzey.children];

  function yerlestir() {
    const dugme = acik?.dugme();
    if (!dugme) return kapat(false);
    const d = dugme.getBoundingClientRect(), y = yer.getBoundingClientRect(), l = kaydirilan.getBoundingClientRect();
    // Kişi düğmeyi ekrandan kaydırdıysa menü boşlukta kalmaz.
    if (d.bottom <= l.top || d.top >= l.bottom) return kapat(yuzey.contains(document.activeElement));
    const pay = 8, en = yuzey.offsetWidth, boy = yuzey.offsetHeight;
    const altta = d.bottom - y.top + 4; // Bölmenin görünen kısmına göre
    const ust = altta + boy <= y.height - pay ? altta : d.top - y.top - boy - 4;
    yuzey.style.setProperty('--cs-x', `${Math.max(pay, Math.min(d.left - y.left, y.width - en - pay))}px`);
    yuzey.style.setProperty('--cs-y', `${Math.max(pay, ust) + yer.scrollTop}px`);
  }

  function kapat(odak = true) {
    if (!acik) return;
    const { dugme } = acik;
    acik = null;
    yuzey.dataset.acik = 'hayir';
    yuzey.inert = true;
    dugme()?.setAttribute('aria-expanded', 'false');
    if (odak) (dugme() || kaydirilan).focus({ preventScroll: true });
  }

  function ac({ ad, mesaj, dugme, sinif = '', satirlar }) {
    const ayni = acik?.mesaj === mesaj && acik.ad === ad;
    kapat(ayni);
    if (ayni) return;
    acik = { ad, mesaj, dugme };
    yuzey.className = `cs-acilir ${sinif}`.trim();
    yuzey.setAttribute('aria-label', ad);
    yuzey.replaceChildren(...satirlar.map((s) => oge('button', {
      type: 'button', class: 'cs-acilir-satir', tabindex: '-1',
      role: s.secili === undefined ? 'menuitem' : 'menuitemcheckbox',
      'aria-checked': s.secili === undefined ? null : String(s.secili), 'aria-label': s.ad || null,
      onclick: () => { kapat(); s.is(); },
    }, s.yazi)));
    yuzey.dataset.acik = 'evet';
    yuzey.inert = false;
    dugme()?.setAttribute('aria-expanded', 'true');
    yerlestir();
    ogeler()[0]?.focus({ preventScroll: true });
  }

  yuzey.addEventListener('keydown', (olay) => {
    const hepsi = ogeler(), i = hepsi.indexOf(document.activeElement);
    const hedef = {
      ArrowDown: i + 1, ArrowRight: i + 1, ArrowUp: i - 1, ArrowLeft: i - 1, Home: 0, End: hepsi.length - 1,
    }[olay.key];
    if (hedef !== undefined) hepsi[(hedef + hepsi.length) % hepsi.length].focus();
    else if (olay.key === 'Escape' || olay.key === 'Tab') kapat();
    else return;
    olay.preventDefault();
    olay.stopPropagation();
  });
  const disari = (olay) => { if (acik && !yuzey.contains(olay.target) && !acik.dugme()?.contains(olay.target)) kapat(false); };
  document.addEventListener('pointerdown', disari, true);
  kaydirilan.addEventListener('scroll', yerlestir);
  window.addEventListener('resize', yerlestir);

  return {
    ac,
    kapat,
    /** Liste yenilendi. Mesaj kalktıysa menü kapanır, durduysa yerini korur. */
    yenilendi() {
      if (!acik) return;
      const odakta = yuzey.contains(document.activeElement);
      if (!acik.dugme()) return kapat(odakta);
      acik.dugme().setAttribute('aria-expanded', 'true');
      yerlestir();
    },
    kaldir() {
      kapat(false);
      document.removeEventListener('pointerdown', disari, true);
      window.removeEventListener('resize', yerlestir);
      yuzey.remove();
    },
  };
}

/**
 * Silme onayı. `sil(kimlik)` mesajı siler. `kapandi(kimlik, silindi)` odağı uygun yere götürür.
 * `gecSonuc(kimlik, silindi)` pencere silme bitmeden kapandıysa sonucu söyler.
 */
export function silmeOnayiKur({ kok, sil, kapandi, gecSonuc }) {
  const mesajOzeti = oge('p', { class: 'cs-pencere-ozet', id: 'cs-sil-ozet' });
  const aciklama = oge('p', { class: 'cs-pencere-yazi', id: 'cs-sil-aciklama' });
  const hata = oge('p', { class: 'cs-pencere-hata', role: 'alert' });
  const vazgec = oge('button', { type: 'button', class: 'cs-yazi-dugmesi', onclick: () => pencere.close() }, 'Vazgeç');
  const onay = oge('button', { type: 'button', class: 'cs-sil-dugmesi', onclick: () => silmeyeBasla() }, 'Mesajı sil');
  const pencere = oge('dialog', { class: 'cs-pencere', 'aria-labelledby': 'cs-sil-baslik', 'aria-describedby': 'cs-sil-ozet cs-sil-aciklama' },
    oge('div', { class: 'cs-pencere-ic' },
      oge('h2', { class: 'cs-baslik', id: 'cs-sil-baslik' }, 'Mesaj silinsin mi?'),
      mesajOzeti, aciklama, hata,
      oge('div', { class: 'cs-pencere-dugmeler' }, vazgec, onay)));
  let mesaj = null;
  let suruyor = false;
  let silindi = false;

  function bekle(evet) {
    suruyor = evet;
    vazgec.disabled = evet;
    onay.setAttribute('aria-disabled', String(evet));
    onay.textContent = evet ? 'Siliniyor…' : 'Mesajı sil';
  }

  async function silmeyeBasla() {
    if (suruyor || !mesaj) return;
    const benim = mesaj;
    hata.textContent = '';
    bekle(true);
    const oldu = await sil(benim.kimlik).then(() => true, () => false);
    // Tarayıcı ikinci Escape'te pencereyi kapatabilir. Sonuç o zaman konuşmada yazar.
    if (benim !== mesaj) return gecSonuc(benim.kimlik, oldu);
    silindi = oldu;
    if (!oldu) hata.textContent = 'Mesaj silinemedi. Yeniden deneyin.';
    bekle(false);
    if (silindi) pencere.close();
  }

  pencere.addEventListener('cancel', (olay) => { if (suruyor) olay.preventDefault(); });
  pencere.addEventListener('keydown', (olay) => { if (olay.key === 'Escape') olay.stopPropagation(); });
  pencere.addEventListener('close', () => {
    const benim = mesaj;
    mesaj = null;
    bekle(false);
    if (benim) kapandi(benim.kimlik, silindi);
  });
  kok.append(pencere);

  return {
    acikMesaj: () => mesaj?.kimlik ?? null,
    suruyorMu: () => suruyor,
    ac({ kimlik, metin, yanitVar }) {
      mesaj = { kimlik };
      silindi = false;
      hata.textContent = '';
      mesajOzeti.textContent = metin;
      mesajOzeti.hidden = !metin;
      aciklama.textContent = `${yanitVar ? 'Bu mesajın altındaki yanıtlar da silinir. ' : ''}Mesaj kalıcı olarak silinir. Geri alınamaz.`;
      pencere.showModal();
      vazgec.focus();
    },
    kapat() { if (pencere.open) pencere.close(); },
    kaldir() {
      mesaj = null;
      if (pencere.open) pencere.close();
      pencere.remove();
    },
  };
}
