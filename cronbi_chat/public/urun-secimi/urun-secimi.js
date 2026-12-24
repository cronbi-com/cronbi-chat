/**
 * Mesaj yazarken “/” ile ürün seçimi.
 *
 * Bu dosya iki yerde çalışır: gömülü sohbet modülünde ve Raven'in kendi sayfasında.
 * Metin alanını bilmez. Alanla ilgili işleri ev sahibinin verdiği işlevler yapar.
 * Dosyanın ikinci kopyası `cronbi_chat/public/urun-secimi/` klasöründedir. İki kopya aynıdır.
 */

const BEKLEME_MS = 250;
const EN_AZ_HARF = 2;
const EN_UZUN_ARAMA = 100;
const VAR_SURESI_MS = 5 * 60 * 1000;
const YOK_SURESI_MS = 60 * 1000;
const KOMUTLAR = ['ürün', 'urun'];

const YAZILAR = {
  araniyor: 'Aranıyor…',
  bulunamadi: 'Ürün bulunamadı.',
  aranamiyor: 'Ürünler şu anda aranamıyor.',
};
const TUR_ADLARI = { listing: 'Vitrin ürünü', item: 'Stok ürünü' };

/**
 * İmleçten önceki metinde komut arar. Komut yoksa `null` döner.
 *
 * “/” yalnız satır başında ya da boşluktan sonra komuttur. Adres ve “a/b” komut değildir.
 * `bas`, “/” işaretinin metindeki yeridir. `acik`, kişinin “/ürün” yazdığını söyler.
 */
export function komutuCoz(oncesi) {
  const satirBasi = oncesi.lastIndexOf('\n') + 1;
  const satir = oncesi.slice(satirBasi);
  const uzun = /(^|\s)\/(\S+)(?:\s+(.*))?$/u;
  for (let i = satir.indexOf('/'); i !== -1; i = satir.indexOf('/', i + 1)) {
    if (i > 0 && !/\s/u.test(satir[i - 1])) continue;
    const bas = satirBasi + i;
    const kalan = satir.slice(i);
    if (kalan === '/') return { tur: 'komut', bas };
    const [, , sozcuk, ek] = uzun.exec(kalan) || [];
    const kucuk = sozcuk?.toLocaleLowerCase('tr');
    if (KOMUTLAR.includes(kucuk)) {
      const metin = (ek || '').trim();
      return metin.length > EN_UZUN_ARAMA ? null : { tur: 'ara', bas, metin, acik: true };
    }
    if (!sozcuk || /\s/u.test(kalan) || sozcuk.includes('/')) continue;
    if (KOMUTLAR.some((ad) => ad.startsWith(kucuk))) return { tur: 'komut', bas };
    if (/^[\p{L}\p{N}]/u.test(sozcuk) && sozcuk.length >= EN_AZ_HARF && sozcuk.length <= EN_UZUN_ARAMA) {
      return { tur: 'ara', bas, metin: sozcuk, acik: false };
    }
  }
  return null;
}

/** Mesaja yazılan ad. Örnek: Kırmızı Kalem (KLM-1) */
export function urunEtiketi(urun) {
  return urun.code && urun.code !== urun.title ? `${urun.title} (${urun.code})` : urun.title;
}

/**
 * Düz metin kutusuna eklenen ürünlerin yerini düzenlemeden sonra yeniden hesaplar.
 *
 * Her kayıt `bas`, `son` ve `link` taşır. Adının içi değişen ürünün kaydı düşer.
 * `imlec`, düzenlemeden sonraki imleçtir. Böylece aynı adlı iki üründen hangisinin silindiği bilinir.
 */
export function baglantilariKaydir(baglantilar, eski, yeni, imlec) {
  const enCok = Math.min(eski.length, yeni.length);
  let sonAyni = yeni.length - imlec;
  if (sonAyni > enCok || !eski.endsWith(yeni.slice(imlec))) {
    sonAyni = 0;
    while (sonAyni < enCok && eski.at(-1 - sonAyni) === yeni.at(-1 - sonAyni)) sonAyni += 1;
  }
  let basAyni = 0;
  while (basAyni < enCok - sonAyni && eski[basAyni] === yeni[basAyni]) basAyni += 1;
  const fark = yeni.length - eski.length;
  return baglantilar.flatMap((b) => {
    if (b.son <= basAyni) return [b];
    return b.bas >= eski.length - sonAyni ? [{ ...b, bas: b.bas + fark, son: b.son + fark }] : [];
  });
}

/** Mesajın HTML'i. Ürün adları bağlantı olur. Yazı düz metin olarak eklenir, HTML olarak işlenmez. */
export function baglantiliParagraf(metin, baglantilar) {
  const paragraf = document.createElement('p');
  let yer = metin.length - metin.trimStart().length;
  for (const { bas, son, link } of [...baglantilar].sort((a, b) => a.bas - b.bas)) {
    const a = document.createElement('a');
    a.href = link;
    a.textContent = metin.slice(bas, son);
    paragraf.append(metin.slice(yer, bas), a);
    yer = son;
  }
  paragraf.append(metin.slice(yer).trimEnd());
  return paragraf;
}

/**
 * Sohbet sitesinin ürün ucunu sarar. Kanalda ürün olup olmadığını kısa süre aklında tutar.
 * `cagir(govde, isaret)` ucun yanıtını döner.
 */
export function urunKaynagiKur(cagir) {
  const bilinen = new Map();
  return {
    async varMi(kanal) {
      const kayit = bilinen.get(kanal);
      if (kayit && kayit.son > Date.now()) return kayit.sonuc;
      const sonuc = cagir({ channel: kanal }).then((yanit) => yanit?.available === true, () => false);
      bilinen.set(kanal, { sonuc, son: Date.now() + VAR_SURESI_MS });
      if (!(await sonuc)) bilinen.set(kanal, { sonuc, son: Date.now() + YOK_SURESI_MS });
      return sonuc;
    },
    async ara(kanal, metin, isaret) {
      const yanit = await cagir({ channel: kanal, text: metin }, isaret);
      if (yanit?.error || !Array.isArray(yanit?.products)) throw new Error('ürün aranamadı');
      return yanit.products;
    },
  };
}

let sonNo = 0;

function oge(etiket, ozellikler = {}, ...cocuklar) {
  const e = document.createElement(etiket);
  for (const [ad, deger] of Object.entries(ozellikler)) e.setAttribute(ad, deger);
  e.append(...cocuklar.filter(Boolean));
  return e;
}

function urunSatiri(urun) {
  let resim = null;
  if (/^https?:\/\//i.test(urun.image || '')) {
    resim = oge('img', { class: 'us-resim', src: urun.image, alt: '', loading: 'lazy', decoding: 'async', referrerpolicy: 'no-referrer' });
    resim.addEventListener('error', () => resim.remove());
  }
  const bilgiler = [urun.code, urun.price, urun.stock, TUR_ADLARI[urun.kind], urun.site].filter(Boolean);
  return [
    oge('span', { class: 'us-resim-yeri', 'aria-hidden': 'true' }, resim),
    oge('span', { class: 'us-metin' },
      oge('span', { class: 'us-ad' }, urun.title),
      oge('span', { class: 'us-bilgiler' }, ...bilgiler.map((bilgi) => oge('span', {}, bilgi)))),
  ];
}

/**
 * Listeyi bir metin alanına bağlar.
 *
 * `alan`      odağı taşıyan öğe
 * `yer`       listenin ekleneceği öğe. Liste bu öğenin hemen üstünde açılır.
 * `kanal()`   açık kanalın kimliği
 * `kaynak`    `urunKaynagiKur` sonucu
 * `oku()`     imleçten önceki metin. Metin seçiliyse boş döner.
 * `yaz(bas, urun)`     “/” işaretinden imlece kadar olan yeri ürünle değiştirir
 * `komutYaz(bas, metin)` aynı yere komut metnini yazar
 */
export function urunSecimiKur({ alan, yer, kanal, kaynak, oku, yaz, komutYaz, sinif = '' }) {
  const no = (sonNo += 1);
  const liste = oge('ul', { class: 'us-liste', role: 'listbox', id: `urun-listesi-${no}`, tabindex: '-1' });
  const durumYazisi = oge('p', { class: 'us-durum', 'aria-hidden': 'true' });
  const yuzey = oge('div', { class: 'us-yuzey' }, durumYazisi, liste);
  const duyuru = oge('p', { class: 'us-duyuru', role: 'status' });
  const kok = oge('div', { class: `urun-secimi ${sinif}`.trim(), 'data-acik': 'hayir' }, yuzey, duyuru);
  yuzey.inert = true;
  yer.append(kok);

  let acik = false;
  let bekliyor = false;
  let satirlar = [];
  let etkin = -1;
  let kapatilan = -1;
  let komut = null;
  let sira = 0;
  let sayac = 0;
  let istek = null;
  let oncekiNitelikler = null;

  const nitelikler = () => ({
    role: 'combobox', 'aria-expanded': 'true', 'aria-haspopup': 'listbox', 'aria-autocomplete': 'list', 'aria-controls': liste.id,
  });

  function durdur() {
    clearTimeout(sayac);
    sayac = 0;
    istek?.abort();
    istek = null;
    sira += 1;
  }

  function ac() {
    if (acik) return;
    acik = true;
    kok.dataset.acik = 'evet';
    yuzey.inert = false;
    oncekiNitelikler = Object.fromEntries(Object.keys(nitelikler()).map((ad) => [ad, alan.getAttribute(ad)]));
    for (const [ad, deger] of Object.entries(nitelikler())) alan.setAttribute(ad, deger);
    // Liste, üstünde kalan boşluktan uzun olmaz. Ekran klavyesi açıkken de böyledir.
    const ustSinir = Math.max(window.visualViewport?.offsetTop || 0, tasanUst(yer));
    kok.style.setProperty('--us-yer', `${Math.max(0, Math.round(yer.getBoundingClientRect().top - ustSinir))}px`);
  }

  function kapat() {
    durdur();
    bekliyor = false;
    if (!acik) return;
    acik = false;
    // Durum hemen değişir. Yalnız görüntü yumuşak kapanır.
    kok.dataset.acik = 'hayir';
    yuzey.inert = true;
    duyuru.textContent = '';
    for (const [ad, deger] of Object.entries(oncekiNitelikler)) {
      if (deger === null) alan.removeAttribute(ad);
      else alan.setAttribute(ad, deger);
    }
    alan.removeAttribute('aria-activedescendant');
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

  function durumYaz(metin) {
    durumYazisi.textContent = metin;
    durumYazisi.hidden = !metin;
    duyuru.textContent = metin;
  }

  function bekle(evet) {
    bekliyor = evet;
    liste.setAttribute('aria-busy', String(evet));
  }

  function goster(ad, yeni, ciz) {
    satirlar = yeni;
    liste.setAttribute('aria-label', ad);
    liste.replaceChildren(...yeni.map((satir, i) => oge('li', { class: 'us-satir', role: 'option', id: `${liste.id}-${i}`, 'aria-selected': 'false' }, ...ciz(satir))));
    liste.hidden = !yeni.length;
    bekle(false);
    durumYaz('');
    ac();
    liste.scrollTop = 0;
    vurgula(yeni.length && !kisaYol() ? 0 : -1, false);
  }

  /** Kişi “/ürün” yazmadı. “100 TL /adet” gibi bir yazı olabilir. Satırı yalnız kişi seçer. */
  const kisaYol = () => komut.acik === false;

  const ayniKomut = (yeni) => Boolean(yeni) && ['tur', 'bas', 'metin', 'acik'].every((ad) => komut?.[ad] === yeni[ad]);

  function sec(i) {
    const secilen = satirlar[i];
    if (!secilen || bekliyor) return;
    const { bas } = komut;
    // İmleç bu arada oynadıysa kişinin yazısı silinmez.
    if (!ayniKomut(komutuCoz(oku()))) {
      guncelle();
      return;
    }
    kapat();
    if (secilen.komut) {
      komutYaz(bas, `/${KOMUTLAR[0]} `);
      guncelle();
    } else {
      yaz(bas, secilen);
    }
  }

  async function ara(aranan) {
    const benimSiram = sira;
    istek = new AbortController();
    try {
      const urunler = await kaynak.ara(kanal(), aranan.metin, istek.signal);
      if (benimSiram !== sira) return;
      if (urunler.length) {
        goster('Ürünler', urunler, urunSatiri);
        duyuru.textContent = `${urunler.length} ürün bulundu.`;
      } else if (aranan.acik) {
        goster('Ürünler', [], urunSatiri);
        durumYaz(YAZILAR.bulunamadi);
      } else {
        // Kişi “/ürün” yazmadı. Belki komut değil düz yazı yazıyor.
        kapat();
      }
    } catch {
      if (benimSiram !== sira) return;
      if (!aranan.acik) return kapat();
      goster('Ürünler', [], urunSatiri);
      durumYaz(YAZILAR.aranamiyor);
    }
  }

  async function guncelle() {
    const yeni = komutuCoz(oku());
    if (!yeni) {
      kapatilan = -1;
      return kapat();
    }
    if (yeni.bas === kapatilan) return;
    kapatilan = -1;
    // İmleç aynı yerdeyse ve metin değişmediyse liste olduğu gibi kalır.
    if ((acik || sayac) && ayniKomut(yeni)) return;
    durdur();
    komut = yeni;
    const benimSiram = sira;
    // Eski aramanın satırı bu andan sonra seçilmez.
    if (acik) bekle(true);
    if (!(await kaynak.varMi(kanal()))) return benimSiram === sira ? kapat() : undefined;
    if (benimSiram !== sira) return;
    if (yeni.tur === 'komut') {
      goster('Komutlar', [{ komut: true }], () => [
        oge('span', { class: 'us-metin' },
          oge('span', { class: 'us-ad' }, `/${KOMUTLAR[0]}`),
          oge('span', { class: 'us-bilgiler' }, 'Mesaja ürün ekleyin.')),
      ]);
      return;
    }
    const eskiUrunler = acik && satirlar.length > 0 && !satirlar[0].komut;
    // Kısa yolda sonuç gelene kadar kutu açılmaz. Açık olan eski ürün listesi yerinde bekler.
    if (kisaYol() && !eskiUrunler) kapat();
    if (acik || !kisaYol()) {
      bekle(true);
      if (!eskiUrunler) {
        satirlar = [];
        liste.replaceChildren();
        liste.hidden = true;
      }
      if (!eskiUrunler || kisaYol()) vurgula(-1);
      if (!kisaYol()) durumYaz(YAZILAR.araniyor);
      ac();
    }
    sayac = setTimeout(() => { sayac = 0; ara(yeni); }, BEKLEME_MS);
  }

  function tus(olay) {
    if (!acik || olay.isComposing || olay.keyCode === 229 || !alan.contains(olay.target)) return;
    const ekTus = olay.ctrlKey || olay.metaKey;
    // Ctrl ya da Cmd ile Enter da mesaj gönderir, Shift eklenince de. Liste açıkken bu tuşlar da ürün seçer.
    if (olay.key !== 'Enter' && (ekTus || olay.altKey)) return;
    const adim = { ArrowDown: 1, ArrowUp: -1 }[olay.key];
    const secer = (olay.key === 'Enter' || olay.key === 'Tab') && (!olay.shiftKey || ekTus);
    if (!adim && !secer && olay.key !== 'Escape') return;
    // Kısa yolda kişi oklarla satır seçmediyse tuş ev sahibinindir. Mesaj düz yazı olarak gider.
    if (secer && kisaYol() && etkin === -1) return;
    olay.preventDefault();
    // Ev sahibi bu tuşu görmez. Böylece Enter mesajı göndermez, Escape paneli kapatmaz.
    olay.stopImmediatePropagation();
    if (adim) {
      const ilk = adim > 0 ? -1 : satirlar.length;
      if (satirlar.length) vurgula(((etkin === -1 ? ilk : etkin) + adim + satirlar.length) % satirlar.length);
    } else if (secer && (satirlar.length || bekliyor)) {
      sec(etkin);
    } else {
      kapatilan = komut.bas;
      kapat();
    }
  }

  const satirNo = (olay) => [...liste.children].indexOf(olay.target.closest('.us-satir'));
  const tikla = (olay) => sec(satirNo(olay));
  const gez = (olay) => { const i = satirNo(olay); if (i !== -1 && i !== etkin && !kisaYol()) vurgula(i, false); };
  const odagiKoru = (olay) => olay.preventDefault();
  yuzey.addEventListener('mousedown', odagiKoru);
  liste.addEventListener('click', tikla);
  liste.addEventListener('pointermove', gez);
  alan.addEventListener('focusout', kapat);
  window.addEventListener('keydown', tus, true);

  return {
    guncelle,
    kapat,
    kaldir() {
      kapat();
      window.removeEventListener('keydown', tus, true);
      alan.removeEventListener('focusout', kapat);
      kok.remove();
    },
  };
}

/** Listeyi kesen en yakın kapsayıcının üst kenarı. */
function tasanUst(e) {
  for (let ust = e.parentElement; ust; ust = ust.parentElement) {
    if (getComputedStyle(ust).overflowY !== 'visible') return Math.max(0, ust.getBoundingClientRect().top);
  }
  return 0;
}
