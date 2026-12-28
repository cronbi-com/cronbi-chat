/**
 * Mesaj yazarken “@” ile kişiye ve takıma seslenme.
 *
 * Liste, ürün listesiyle aynı görünümü ve aynı klavye düzenini kullanır (urun-secimi.css).
 * İki liste aynı anda açılmaz: bu liste açılırken `acilinca` ötekini kapatır.
 */
import { katla, oge } from './ortak.js';

const EN_UZUN = 40;

/**
 * İmleçten önceki metinde seslenme arar. `bas`, “@” işaretinin yeridir. Yoksa `null` döner.
 * “a@b” gibi e-posta adresi seslenme değildir. Boşlukla biten yazı bitmiş sayılır.
 */
export function seslenmeyiCoz(oncesi) {
  const bas = Math.max(oncesi.lastIndexOf('@'), oncesi.lastIndexOf('＠'));
  if (bas === -1 || (bas > 0 && !/[\s([{"'“‘]/u.test(oncesi[bas - 1]))) return null;
  const metin = oncesi.slice(bas + 1);
  if (metin.length > EN_UZUN || !/^(?:[\p{L}\p{M}\p{N}][\p{L}\p{M}\p{N}.'’_-]*(?: [\p{L}\p{M}\p{N}.'’_-]+)*)?$/u.test(metin)) return null;
  return { bas, metin };
}

/** Kişiye ulaşan takımlar. Sunucu bunu takımın `me` alanıyla söyler. Alan yoksa `mine` listesi geçerlidir. */
export function kendiTakimlari(takimlar, mine) {
  const degil = takimlar.filter((t) => t.me === false).map((t) => t.name);
  const evet = takimlar.filter((t) => t.me === true).map((t) => t.name);
  return [...new Set([...evet, ...mine.filter((ad) => !degil.includes(ad))])];
}

/** Yazılan sözcükler adın sözcüklerinin başıyla, aynı sırayla eşleşir. Adın başı eşleşen kişi önce gelir. */
export function seslenilecekleriSuz(metin, { kisiler = [], takimlar = [] }) {
  const aranan = katla(metin.normalize('NFC')).split(' ').filter(Boolean);
  const uyar = (ad) => {
    const sozcukler = katla(ad.normalize('NFC')).split(/[\s-]+/);
    let yer = 0;
    return aranan.every((parca) => {
      while (yer < sozcukler.length && !sozcukler[yer].startsWith(parca)) yer += 1;
      yer += 1;
      return yer <= sozcukler.length;
    });
  };
  const bastan = (ad) => katla(ad).startsWith(aranan.join(' '));
  const bulunan = kisiler.filter((k) => uyar(k.ad))
    .sort((a, b) => bastan(b.ad) - bastan(a.ad) || a.ad.localeCompare(b.ad, 'tr'));
  const takim = takimlar.filter((t) => [t.name, ...(t.aliases || [])].some(uyar))
    .map((t) => ({ takim: true, ad: t.name, kisiler: t.people || [] }));
  return [...bulunan, ...takim];
}

let sonNo = 0;

/**
 * Listeyi yazma kutusuna bağlar.
 *
 * `kaynak()`        kanalın kişilerini ve takımlarını getirir: `{ kisiler, takimlar }`
 * `oku()`           imleçten önceki metin. Metin seçiliyse boş döner.
 * `gecerli(bas)`    bu “@” işareti seçilmiş bir kişinin parçası değilse doğrudur
 * `yaz(bas, secilen)` “@” işaretinden imlece kadar olan yeri değiştirir
 * `acilinca()`      liste açılmadan hemen önce çağrılır
 */
export function seslenmeKur({ alan, yer, kaynak, oku, gecerli, yaz, acilinca }) {
  const no = (sonNo += 1);
  const liste = oge('ul', { class: 'us-liste', role: 'listbox', id: `seslenme-listesi-${no}`, tabindex: '-1', 'aria-label': 'Kişiler ve takımlar' });
  const durumYazisi = oge('p', { class: 'us-durum', 'aria-hidden': 'true' });
  const yuzey = oge('div', { class: 'us-yuzey' }, durumYazisi, liste);
  const duyuru = oge('p', { class: 'us-duyuru', role: 'status' });
  const kok = oge('div', { class: 'urun-secimi cs-seslenme-secimi', 'data-acik': 'hayir' }, yuzey, duyuru);
  yuzey.inert = true;
  yer.append(kok);

  const nitelikler = {
    role: 'combobox', 'aria-expanded': 'true', 'aria-haspopup': 'listbox', 'aria-autocomplete': 'list', 'aria-controls': liste.id,
  };
  let acik = false;
  let satirlar = [];
  let etkin = -1;
  let komut = null;
  let kapatilan = -1;
  let sira = 0;
  /** Yeni liste beklenirken eski satır seçilmez. */
  let bekliyor = false;
  const bekle = (evet) => {
    bekliyor = evet;
    liste.setAttribute('aria-busy', String(evet));
  };

  const simdiki = () => {
    const bulunan = seslenmeyiCoz(oku());
    return bulunan && gecerli(bulunan.bas) ? bulunan : null;
  };

  function ac() {
    if (acik) return;
    acilinca();
    acik = true;
    kok.dataset.acik = 'evet';
    yuzey.inert = false;
    for (const [ad, deger] of Object.entries(nitelikler)) alan.setAttribute(ad, deger);
    const ustSinir = Math.max(window.visualViewport?.offsetTop || 0, yer.parentElement.getBoundingClientRect().top, 0);
    kok.style.setProperty('--us-yer', `${Math.max(0, Math.round(yer.getBoundingClientRect().top - ustSinir))}px`);
  }

  function kapat() {
    sira += 1;
    bekle(false);
    if (!acik) return;
    acik = false;
    kok.dataset.acik = 'hayir';
    yuzey.inert = true;
    duyuru.textContent = '';
    for (const ad of [...Object.keys(nitelikler), 'aria-activedescendant']) alan.removeAttribute(ad);
    satirlar = [];
    etkin = -1;
  }

  function vurgula(i, kaydir = true) {
    etkin = i;
    [...liste.children].forEach((satir, n) => satir.setAttribute('aria-selected', String(n === i)));
    const satir = liste.children[i];
    if (!satir) return alan.removeAttribute('aria-activedescendant');
    alan.setAttribute('aria-activedescendant', satir.id);
    if (kaydir) satir.scrollIntoView({ block: 'nearest' });
  }

  function goster(yeni, yazi = '') {
    satirlar = yeni;
    bekle(false);
    liste.replaceChildren(...yeni.map((s, i) => oge('li', { class: 'us-satir', role: 'option', id: `${liste.id}-${i}`, 'aria-selected': 'false' },
      oge('span', { class: 'us-metin' },
        oge('span', { class: 'us-ad' }, s.takim ? `@${s.ad}` : s.ad),
        s.takim ? oge('span', { class: 'us-bilgiler' }, s.kisiler.length ? `Takım: ${s.kisiler.join(', ')}` : 'Takım') : null))));
    liste.hidden = !yeni.length;
    durumYazisi.textContent = yazi;
    durumYazisi.hidden = !yazi;
    ac();
    duyuru.textContent = yazi || `${yeni.length} öneri var.`;
    liste.scrollTop = 0;
    vurgula(yeni.length ? 0 : -1, false);
  }

  async function guncelle() {
    const yeni = simdiki();
    if (!yeni) {
      kapatilan = -1;
      return kapat();
    }
    if (yeni.bas === kapatilan) return;
    kapatilan = -1;
    if (acik && komut?.bas === yeni.bas && komut.metin === yeni.metin) return;
    komut = yeni;
    const benimSiram = (sira += 1);
    bekle(true);
    // Kişiler geç gelirse kişi boş bir ekrana bakmaz.
    const sayac = setTimeout(() => { if (benimSiram === sira && !satirlar.length) goster([], 'Kişiler getiriliyor…'); }, 200);
    try {
      const bulunan = seslenilecekleriSuz(yeni.metin, await kaynak());
      if (benimSiram !== sira) return;
      if (bulunan.length) goster(bulunan);
      else kapat();
    } catch {
      if (benimSiram === sira) goster([], 'Kişiler şu anda gösterilemiyor.');
    } finally {
      clearTimeout(sayac);
    }
  }

  function sec(i) {
    const secilen = satirlar[i];
    if (!secilen || bekliyor) return;
    const yeni = simdiki();
    // İmleç bu arada oynadıysa kişinin yazısı silinmez.
    if (!yeni || yeni.bas !== komut.bas || yeni.metin !== komut.metin) {
      guncelle();
      return;
    }
    kapat();
    yaz(yeni.bas, secilen);
  }

  function tus(olay) {
    if (!acik || olay.isComposing || olay.keyCode === 229 || olay.target !== alan) return;
    const ekTus = olay.ctrlKey || olay.metaKey;
    if (olay.key !== 'Enter' && (ekTus || olay.altKey)) return;
    const adim = { ArrowDown: 1, ArrowUp: -1 }[olay.key];
    const secer = (olay.key === 'Enter' || olay.key === 'Tab') && (!olay.shiftKey || ekTus);
    // Listede kişi yoksa yalnız Escape bu listenindir. Enter mesajı gönderir.
    if (olay.key !== 'Escape' && !(satirlar.length && (adim || secer))) return;
    olay.preventDefault();
    olay.stopImmediatePropagation();
    if (adim) vurgula((etkin + adim + satirlar.length) % satirlar.length);
    else if (secer) sec(etkin);
    else {
      kapatilan = komut.bas;
      kapat();
    }
  }

  const satirNo = (olay) => [...liste.children].indexOf(olay.target.closest('.us-satir'));
  yuzey.addEventListener('mousedown', (olay) => olay.preventDefault());
  liste.addEventListener('click', (olay) => sec(satirNo(olay)));
  liste.addEventListener('pointermove', (olay) => { const i = satirNo(olay); if (i !== -1 && i !== etkin) vurgula(i, false); });
  alan.addEventListener('focusout', kapat);
  window.addEventListener('keydown', tus, true);

  return {
    guncelle,
    kapat,
    acikMi: () => acik,
    kaldir() {
      kapat();
      window.removeEventListener('keydown', tus, true);
      alan.removeEventListener('focusout', kapat);
      kok.remove();
    },
  };
}
