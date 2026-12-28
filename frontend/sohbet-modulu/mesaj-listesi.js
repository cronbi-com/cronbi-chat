/**
 * Mesaj listesi. Liste 5 saniyede bir yenilenir, bu yüzden değişmeyen mesajın öğesine dokunulmaz.
 * Klavye odağı, kaydırma yeri ve inmiş resimler yerinde kalır. Ekran okuyucu eski mesajları yeniden okumaz.
 */
import { ayniDosyaAdi, dosyaAdi } from './dosya-goster.js';
import { guvenliIcerik } from './icerik.js';
import { oge, ozet, zamanYaz } from './ortak.js';

const PARCALAR = ['ust', 'alinti', 'dosya', 'govde', 'tepki', 'eylem'];
const ALTTA_PAYI = 80;

/**
 * Mesaj listede yoksa silinmiş midir? Listenin en eski mesajından da eskiyse yalnız listeden düşmüştür.
 * Listede eski mesajlar varsa (`eski`) listenin en yenisinden sonra yazılan mesaj da listede bulunmaz.
 */
export function silinmisMi(mesaj, mesajlar, eski = false) {
  if (mesajlar.some((m) => m.name === mesaj.name)) return false;
  if (eski && mesajlar.length && String(mesaj.creation) >= String(mesajlar.at(-1).creation)) return false;
  return !mesajlar.length || String(mesaj.creation) >= String(mesajlar[0].creation);
}

/** Yazısı olmayan iletinin kısa adı. */
export function iletiOzeti(m) {
  return ozet(m.content) || { Image: 'Resim', File: 'Dosya' }[m.message_type] || '';
}

/**
 * `kisiAdi(m)`     yazanın adı
 * `kendi()`        `{ kimlik, takimlar, adlar }`. `adlar`, kişi listesi yenilenince değişen sayıdır.
 * `dosyaCiz(m)`    dosya iletisinin gövdesi
 * `tepkiCiz(m)`    tepki düğmeleri
 * `eylemCiz(m)`    mesajın altındaki düğmeler
 * `eylemImzasi(m)` düğmelerin yeniden çizilmesi gerekince değişen değer
 */
export function mesajListesiKur({ kisiAdi, kendi, dosyaCiz, tepkiCiz, eylemCiz, eylemImzasi }) {
  const liste = oge('ol', { class: 'cs-mesajlar', 'aria-live': 'off', 'aria-busy': 'true', tabindex: '0', 'aria-label': 'Mesajlar' });
  const bos = oge('li', { class: 'cs-bos' }, 'Mesajlar yükleniyor…');
  liste.append(bos);
  const kartlar = new Map();
  let altta = true;
  let sesSayaci = 0;
  let cizilenAdlar = kendi().adlar;
  /** Liste topluca dolunca ekran okuyucu bütün mesajları okumaz. Sonra gelen tek mesajı okur. */
  const sessizDoldur = () => {
    liste.setAttribute('aria-live', 'off');
    clearTimeout(sesSayaci);
    sesSayaci = setTimeout(() => liste.setAttribute('aria-live', 'polite'), 1000);
  };

  const altaYakin = () => liste.scrollHeight - liste.scrollTop - liste.clientHeight < ALTTA_PAYI;
  const altaIn = () => { liste.scrollTop = liste.scrollHeight; altta = true; };
  liste.addEventListener('scroll', () => { altta = altaYakin(); });
  // Dosya eklenince ya da ekran klavyesi açılınca liste kısalır. Son mesaj yine görünür.
  const boyGozlemcisi = new ResizeObserver(() => { if (altta) altaIn(); });
  boyGozlemcisi.observe(liste);

  function alintiyiCiz(m) {
    if (!m.is_reply || !m.replied_message_details) return null;
    let ust = m.replied_message_details;
    try { if (typeof ust === 'string') ust = JSON.parse(ust); } catch { return null; }
    if (!ust || typeof ust !== 'object') return null;
    return oge('blockquote', { class: 'cs-alinti' },
      oge('span', { class: 'cs-alinti-kim' }, `Yanıtlanan: ${kisiAdi(ust)}`),
      oge('span', { class: 'cs-alinti-metin' }, iletiOzeti(ust)));
  }

  function kartKur() {
    const li = oge('li', { class: 'cs-mesaj', tabindex: '-1' });
    const parcalar = {}, imzalar = {};
    const koy = (ad, imza, kur) => {
      const yeniImza = JSON.stringify(imza);
      if (imzalar[ad] === yeniImza) return;
      imzalar[ad] = yeniImza;
      parcalar[ad]?.remove();
      parcalar[ad] = kur();
      if (!parcalar[ad]) return;
      const sonraki = PARCALAR.slice(PARCALAR.indexOf(ad) + 1).map((x) => parcalar[x]).find((x) => x?.isConnected || x?.parentNode === li);
      li.insertBefore(parcalar[ad], sonraki || null);
    };
    return {
      li,
      guncelle(m) {
        const ben = kendi();
        const govde = oge('div', { class: 'cs-mesaj-govde' });
        const govdeImzasi = [m.text, ben.kimlik, ben.takimlar, m.file];
        let bana = null;
        if (imzalar.govde !== JSON.stringify(govdeImzasi)) {
          govde.append(guvenliIcerik(m.text || '', ben));
          bana = govde.querySelector('.cs-seslenme[data-bana]')?.dataset.tur || '';
          li.dataset.bana = bana;
        }
        if (m.is_bot_message) li.dataset.bot = 'evet';
        const kim = kisiAdi(m);
        koy('ust', [kim, m.creation, m.is_edited, li.dataset.bana], () => oge('div', { class: 'cs-mesaj-ust' },
          oge('span', { class: 'cs-mesaj-kim' }, kim),
          oge('time', { class: 'cs-mesaj-saat', datetime: String(m.creation).replace(' ', 'T').slice(0, 19) }, zamanYaz(m.creation)),
          Number(m.is_edited) ? oge('span', { class: 'cs-mesaj-saat cs-duzenlendi' }, 'düzenlendi') : null,
          li.dataset.bana ? oge('span', { class: 'cs-bana' }, li.dataset.bana === 'takim' ? 'Takımınıza seslenildi' : 'Size seslenildi') : null));
        koy('alinti', [m.is_reply, m.replied_message_details, ben.adlar], () => alintiyiCiz(m));
        koy('dosya', [m.message_type, m.file, m.file_size, m.thumbnail_width], () => dosyaCiz(m));
        koy('govde', govdeImzasi, () => {
          const yazi = govde.textContent.trim();
          // Açıklaması olmayan dosyada ad bir kez yazılır.
          return yazi && !(m.file && ayniDosyaAdi(yazi, dosyaAdi(m.file))) ? govde : null;
        });
        koy('tepki', [m.message_reactions, ben.kimlik, ben.adlar], () => tepkiCiz(m));
        koy('eylem', eylemImzasi(m), () => eylemCiz(m));
      },
    };
  }

  const dugmeBul = (kimlik, odak) => {
    const li = kartlar.get(kimlik)?.li;
    return li && [...li.querySelectorAll('[data-odak]')].find((e) => e.dataset.odak === odak);
  };
  const odakla = (kimlik, odak) => {
    const hedef = dugmeBul(kimlik, odak) || kartlar.get(kimlik)?.li || liste;
    hedef.focus({ preventScroll: true });
  };

  return {
    liste,
    altaIn,
    alttaMi: altaYakin,
    dugmeBul,
    odakla,
    var: (kimlik) => kartlar.has(kimlik),
    odakBurada: (kimlik) => Boolean(kartlar.get(kimlik)?.li.contains(document.activeElement)),
    /** Mesajları eskiden yeniye çizer. Kişi en alttaysa yeni mesaj görünür, değilse baktığı yer kaymaz. */
    ciz(mesajlar, asagi = false) {
      const inilecek = asagi || altaYakin();
      const ustKenar = liste.getBoundingClientRect().top;
      const cipa = inilecek ? null : [...liste.children].find((li) => li.getBoundingClientRect().bottom > ustKenar);
      const cipaYeri = cipa?.getBoundingClientRect().top;
      const odakli = liste.contains(document.activeElement) && document.activeElement !== liste ? document.activeElement : null;
      const odakAdi = odakli?.dataset.odak;
      const odakMesaji = odakli && [...kartlar].find(([, k]) => k.li.contains(odakli))?.[0];

      const kalan = new Set(mesajlar.map((m) => m.name));
      if (![...kartlar.keys()].some((ad) => kalan.has(ad)) || kendi().adlar !== cizilenAdlar) sessizDoldur();
      cizilenAdlar = kendi().adlar;
      for (const [ad, kart] of kartlar) {
        if (kalan.has(ad)) continue;
        kart.li.remove();
        kartlar.delete(ad);
      }
      bos.remove();
      bos.textContent = 'Bu kanalda henüz mesaj yok.';
      liste.removeAttribute('aria-busy');
      let yer = liste.firstElementChild;
      for (const m of mesajlar) {
        let kart = kartlar.get(m.name);
        if (!kart) kartlar.set(m.name, (kart = kartKur()));
        kart.guncelle(m);
        if (kart.li === yer) yer = yer.nextElementSibling;
        else liste.insertBefore(kart.li, yer);
      }
      if (!mesajlar.length) liste.append(bos);

      if (inilecek) altaIn();
      else if (cipa?.isConnected) liste.scrollTop += cipa.getBoundingClientRect().top - cipaYeri;
      if (odakMesaji && !odakli.isConnected) odakla(odakMesaji, odakAdi?.startsWith('tepki:') && !dugmeBul(odakMesaji, odakAdi) ? 'tepki-ver' : odakAdi);
    },
    /** Mesajı listenin ortasına getirir. Ev sahibi sayfa kaymaz. */
    ortala(kimlik, odakAl = true) {
      const li = kartlar.get(kimlik)?.li;
      if (!li) return false;
      const l = liste.getBoundingClientRect(), k = li.getBoundingClientRect();
      liste.scrollTop += k.top - l.top - Math.max(0, (l.height - k.height) / 2);
      altta = altaYakin();
      li.dataset.aranan = 'evet';
      setTimeout(() => { delete li.dataset.aranan; }, 4000);
      if (odakAl) li.focus({ preventScroll: true });
      return true;
    },
    /** Silinen mesajın yerine en yakın mesajın ilk düğmesi odaklanır. */
    komsu(kimlik) {
      const li = kartlar.get(kimlik)?.li;
      const komsu = li?.nextElementSibling || li?.previousElementSibling;
      return [...kartlar].find(([, k]) => k.li === komsu)?.[0] || null;
    },
    /** İlk yükleme olmadı. “Yükleniyor” yazısı kalkar, nedenini uyarı söyler. */
    yuklenemedi() {
      if (liste.hasAttribute('aria-busy')) bos.remove();
    },
    kaldir() {
      clearTimeout(sesSayaci);
      boyGozlemcisi.disconnect();
    },
  };
}
