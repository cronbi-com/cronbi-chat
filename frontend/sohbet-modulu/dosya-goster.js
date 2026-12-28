/**
 * Mesajdaki dosya ve resim: önizleme, büyük görünüm ve indirme.
 *
 * Güvenlik: `blob:` adresi panelin kendi kökeninde çalışır. Bu yüzden yalnız sunucunun resim dediği dört tür
 * çizilir. Kalan her dosya türsüz blob olarak iner, hiçbir zaman sayfada ya da yeni sekmede açılmaz.
 */
import { HAZIR_DEGIL, boyutYaz, oge, veriAdresi } from './ortak.js';

const RESIM_TURLERI = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
const KENDILIGINDEN_SINIR = 5 * 1024 * 1024;
const ADRES_OMRU_MS = 60 * 1000;

/** Dosyanın görünen adı. Adresin son parçasıdır. */
export function dosyaAdi(adres) {
  const son = String(adres || '').split('?')[0].split('/').pop();
  if (!son) return 'Dosya';
  try { return decodeURIComponent(son); } catch { return son; }
}

/** Yazı dosyanın adından mı ibaret? Sunucu aynı adlı dosyaların adına kısa bir ek koyar. */
export function ayniDosyaAdi(yazi, ad) {
  const duz = String(yazi || '').trim();
  if (!duz) return false;
  if (duz === ad) return true;
  const nokta = duz.lastIndexOf('.');
  if (nokta < 1) return false;
  const govde = duz.slice(0, nokta), uzanti = duz.slice(nokta);
  return ad.startsWith(govde) && ad.endsWith(uzanti) && /^[0-9a-f]{0,10}$/.test(ad.slice(govde.length, ad.length - uzanti.length));
}

/**
 * `oku(mesaj, isaret)` dosyanın içeriğini blob olarak getirir.
 * `kok` büyük görünüm penceresinin ekleneceği öğe, `kaydirilan` mesaj listesidir.
 * `odakla(mesaj)` pencere kapanınca odağı resme döndürür.
 */
export function dosyaGostericiKur({ oku, kok, kaydirilan, odakla, uyar }) {
  const denetleyici = new AbortController();
  const adresler = new Map();
  const gorunurOlunca = new WeakMap();
  const gozlemci = new IntersectionObserver((kayitlar) => {
    for (const { isIntersecting, target } of kayitlar) {
      if (!isIntersecting) continue;
      gozlemci.unobserve(target);
      gorunurOlunca.get(target)?.();
    }
  }, { root: kaydirilan, rootMargin: '200px 0px' });

  const geriVer = (adres) => {
    clearTimeout(adresler.get(adres));
    adresler.delete(adres);
    URL.revokeObjectURL(adres);
  };

  function indir(blob, ad) {
    const adres = URL.createObjectURL(new Blob([blob], { type: 'application/octet-stream' }));
    adresler.set(adres, setTimeout(() => geriVer(adres), ADRES_OMRU_MS));
    const a = oge('a', { href: adres, download: ad, hidden: true });
    kok.append(a);
    a.click();
    a.remove();
  }

  const hataYazisi = (hata) => (hata?.ucYok ? HAZIR_DEGIL : [403, 404].includes(hata?.durum) ? 'Bu dosya artık açılamıyor.' : 'Dosya indirilemedi. Yeniden deneyin.');

  function kartKur(m) {
    const ad = m.file ? dosyaAdi(m.file) : String(m.content || 'Dosya');
    const boyut = boyutYaz(m.file_size);
    const bilgi = oge('span', { class: 'cs-dosya-durum', role: 'status' }, m.file ? boyut : 'Dosya henüz hazır değil.');
    const kart = oge('div', { class: 'cs-dosya' },
      oge('span', { class: 'cs-dosya-metin' }, oge('span', { class: 'cs-dosya-ad' }, ad), bilgi));
    if (!m.file) return kart;
    if (/^https?:\/\//i.test(m.file)) {
      kart.append(oge('a', { class: 'cs-yazi-dugmesi', href: m.file, target: '_blank', rel: 'noopener noreferrer' }, 'Sitesinde aç'));
      return kart;
    }
    let suruyor = false;
    const dugme = oge('button', {
      type: 'button', class: 'cs-yazi-dugmesi', 'data-odak': 'indir', 'aria-label': `İndir: ${ad}`,
      onclick: async () => {
        if (suruyor) return;
        suruyor = true;
        dugme.setAttribute('aria-disabled', 'true');
        bilgi.textContent = 'İndiriliyor…';
        try {
          indir(await oku(m.name, denetleyici.signal), ad);
          bilgi.textContent = boyut;
        } catch (hata) {
          bilgi.textContent = hataYazisi(hata);
        } finally {
          suruyor = false;
          dugme.removeAttribute('aria-disabled');
        }
      },
    }, 'İndir');
    kart.append(dugme);
    return kart;
  }

  function resimKur(m) {
    const ad = dosyaAdi(m.file);
    const yer = oge('div', { class: 'cs-resim-yeri' });
    // Yer önceden ayrılır. Resim inince mesajlar kaymaz.
    const en = Number(m.thumbnail_width) || 240, boy = Number(m.thumbnail_height) || 180;
    yer.style.setProperty('--cs-resim-en', `${en}px`);
    yer.style.setProperty('--cs-resim-oran', `${en} / ${boy}`);

    const dugmeKoy = (yazi, is, acan) => yer.replaceChildren(oge('button', { type: 'button', class: 'cs-resim-dugmesi', 'data-odak': 'resim', 'aria-label': `${yazi}: ${ad}`, onclick: is }, acan ?? yazi));
    const odakVarMi = () => yer.contains(document.activeElement);

    async function getir() {
      const odakta = odakVarMi();
      yer.replaceChildren(oge('span', { class: 'cs-resim-bekle' }, 'Resim yükleniyor…'));
      if (odakta) odakla(m.name);
      try {
        const blob = await oku(m.name, denetleyici.signal);
        if (!RESIM_TURLERI.includes(blob.type)) return yer.replaceWith(kartKur(m));
        const resim = oge('img', { class: 'cs-resim', alt: '', src: await veriAdresi(blob) });
        resim.addEventListener('error', () => yer.replaceWith(kartKur(m)));
        dugmeKoy('Resmi büyüt', () => pencereyiAc(m.name, ad, resim.src, blob), resim);
      } catch (hata) {
        if (denetleyici.signal.aborted) return;
        if (hata?.ucYok) yer.replaceChildren(oge('span', { class: 'cs-resim-bekle' }, HAZIR_DEGIL));
        else if ([403, 404].includes(hata?.durum)) yer.replaceChildren(oge('span', { class: 'cs-resim-bekle' }, 'Bu resim artık açılamıyor.'));
        else dugmeKoy('Resim açılamadı. Yeniden dene', getir);
      }
    }
    if (Number(m.file_size) > KENDILIGINDEN_SINIR) dugmeKoy(`Resmi göster (${boyutYaz(m.file_size)})`, getir);
    else {
      yer.append(oge('span', { class: 'cs-resim-bekle' }, 'Resim yükleniyor…'));
      gorunurOlunca.set(yer, getir);
      gozlemci.observe(yer);
    }
    return yer;
  }

  // Büyük görünüm: tek pencere, içeriği her açılışta yenilenir.
  const baslik = oge('h2', { class: 'cs-baslik cs-dosya-ad', id: 'cs-resim-adi' });
  const buyukYer = oge('div', { class: 'cs-buyuk-yer' });
  const kapatDugmesi = oge('button', { type: 'button', class: 'cs-yazi-dugmesi', onclick: () => pencere.close() }, 'Kapat');
  const indirDugmesi = oge('button', { type: 'button', class: 'cs-yazi-dugmesi' }, 'İndir');
  const pencere = oge('dialog', { class: 'cs-pencere cs-buyuk', 'aria-labelledby': 'cs-resim-adi' },
    oge('div', { class: 'cs-buyuk-ic' }, baslik, buyukYer, oge('div', { class: 'cs-pencere-dugmeler' }, indirDugmesi, kapatDugmesi)));
  let acikMesaj = null;
  pencere.addEventListener('close', () => {
    const mesaj = acikMesaj;
    acikMesaj = null;
    if (mesaj) odakla(mesaj);
  });
  // Escape ev sahibi sayfanın kendi penceresini kapatmasın.
  pencere.addEventListener('keydown', (olay) => { if (olay.key === 'Escape') olay.stopPropagation(); });
  pencere.addEventListener('click', (olay) => { if (olay.target === pencere) pencere.close(); });
  kok.append(pencere);

  function pencereyiAc(mesaj, ad, adres, blob) {
    acikMesaj = mesaj;
    baslik.textContent = ad;
    buyukYer.replaceChildren(oge('img', { class: 'cs-buyuk-resim', alt: `Resim: ${ad}`, src: adres }));
    indirDugmesi.onclick = () => indir(blob, ad);
    pencere.showModal();
    kapatDugmesi.focus();
  }

  return {
    /** Dosya iletisinin gövdesi. Dosya iletisi değilse `null` döner. */
    ciz(m) {
      if (!m.file && !['File', 'Image'].includes(m.message_type)) return null;
      const resimMi = m.message_type === 'Image' && m.file && !/^https?:\/\//i.test(m.file);
      return oge('div', { class: 'cs-dosya-yeri' }, resimMi ? resimKur(m) : kartKur(m));
    },
    /** Açık resmin mesajı silindiyse pencere kapanır. */
    denetle(silindiMi) {
      if (!acikMesaj || !silindiMi(acikMesaj)) return;
      pencere.close();
      uyar('Baktığınız resim silindi.');
    },
    kapat() {
      denetleyici.abort();
      gozlemci.disconnect();
      [...adresler.keys()].forEach(geriVer);
      acikMesaj = null;
      if (pencere.open) pencere.close();
      pencere.remove();
    },
  };
}
