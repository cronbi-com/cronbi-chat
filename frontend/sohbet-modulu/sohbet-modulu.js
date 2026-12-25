/**
 * Gömülebilir sohbet modülü.
 *
 * Bu modül bir panelin içine yerleşir ve sohbet sitesinin HTTP uçlarıyla konuşur.
 * Bağımlılığı yoktur. Telefon ekranına göre tasarlanmıştır. Geniş ekran düzeni ayrı bir
 * katmandır ve yalnız geniş ekranda indirilir.
 *
 * Kullanım:
 *   const baglanti = sohbetModulunuBagla(oge, {
 *     sohbetAdresi: 'https://sohbet.ornek.com',
 *     modulAdresi: '/sohbet-modul/',      // bu dosyanın durduğu klasör
 *     kodAl: async () => '...' ya da null, // panelin backend'inden tek kullanımlık kod
 *     gizle: () => {},                     // sohbet açılamazsa panel sohbeti gizler
 *     tema: 'sistem',                      // 'sistem', 'acik' ya da 'koyu'
 *   });
 *   baglanti.temaAyarla('koyu');
 *   baglanti.kaldir();
 *
 * Oturum belirteci yalnız bellekte durur. Adrese, çereze ve tarayıcı deposuna yazılmaz.
 * Sohbet açılamazsa modül hata ekranı göstermez, `gizle` işlevini çağırır.
 */

import { baglantilariKaydir, baglantiliParagraf, urunEtiketi, urunKaynagiKur, urunSecimiKur } from './urun-secimi.js';

const GENIS_EKRAN = 720;
const MESAJ_YENILEME_MS = 5000;
const LISTE_YENILEME_MS = 15000;
const ISTEK_SURESI_MS = 12000;
const IZINLI_ETIKETLER = new Set([
  'P', 'BR', 'STRONG', 'B', 'EM', 'I', 'U', 'S', 'A', 'UL', 'OL', 'LI', 'CODE', 'PRE', 'BLOCKQUOTE', 'SPAN',
]);

/** Mesajın HTML'ini güvenli bir parçaya çevirir. Yalnız izinli etiketler ve http bağlantıları kalır. */
export function guvenliIcerik(html) {
  const kaynak = new DOMParser().parseFromString(`<body>${html || ''}</body>`, 'text/html').body;
  const hedef = document.createDocumentFragment();
  const kopyala = (dugum, ebeveyn) => {
    for (const cocuk of dugum.childNodes) {
      if (cocuk.nodeType === Node.TEXT_NODE) {
        ebeveyn.append(cocuk.textContent);
      } else if (cocuk.nodeType === Node.ELEMENT_NODE) {
        if (['SCRIPT', 'STYLE', 'IFRAME', 'OBJECT', 'IMG', 'SVG', 'VIDEO', 'AUDIO'].includes(cocuk.tagName.toUpperCase())) continue;
        if (!IZINLI_ETIKETLER.has(cocuk.tagName)) {
          kopyala(cocuk, ebeveyn);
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

/** Saati kısa biçimde yazar. Örnek: 14:05 */
export function saatYaz(tarih) {
  const d = new Date(String(tarih).replace(' ', 'T'));
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
}

function oge(etiket, ozellikler = {}, ...cocuklar) {
  const e = document.createElement(etiket);
  for (const [ad, deger] of Object.entries(ozellikler)) {
    if (ad === 'class') e.className = deger;
    else if (ad.startsWith('on')) e.addEventListener(ad.slice(2), deger);
    else if (deger !== false && deger != null) e.setAttribute(ad, deger === true ? '' : deger);
  }
  e.append(...cocuklar.filter((c) => c != null));
  return e;
}

export function sohbetModulunuBagla(kap, secenekler) {
  const taban = String(secenekler.sohbetAdresi || '').replace(/\/+$/, '');
  const modulAdresi = secenekler.modulAdresi || new URL('.', import.meta.url).href;
  const durum = { belirtec: null, kanallar: [], kisiler: new Map(), okunmamis: new Map(), yigin: [], bildirim: '', kapandi: false, gizli: false };
  const zamanlayicilar = new Set();
  const temizlikler = [];

  const TEMALAR = ['sistem', 'acik', 'koyu'];
  const temaSec = (tema) => (TEMALAR.includes(tema) ? tema : 'sistem');
  const kok = oge('section', {
    class: 'cronbi-sohbet', 'aria-label': 'Sohbet', 'data-duzen': 'dar', 'data-tema': temaSec(secenekler.tema),
  });
  for (const dosya of ['sohbet-modulu.css', 'urun-secimi.css']) {
    const stil = oge('link', { rel: 'stylesheet', href: new URL(dosya, new URL(modulAdresi, location.href)).href });
    document.head.append(stil);
    temizlikler.push(() => stil.remove());
  }

  const listeBolmesi = oge('div', { class: 'cs-bolme cs-liste' });
  const mesajBolmesi = oge('div', { class: 'cs-bolme cs-konusma', hidden: true });
  kok.append(listeBolmesi, mesajBolmesi);

  // Klavye odağı: yalnız Tab ve Shift+Tab görünür odağı açar. İşaretçi kapatır.
  const tusla = (olay) => { if (olay.key === 'Tab') kok.dataset.klavye = 'acik'; };
  const isaretle = () => { delete kok.dataset.klavye; };
  document.addEventListener('keydown', tusla, true);
  document.addEventListener('pointerdown', isaretle, true);
  temizlikler.push(() => {
    document.removeEventListener('keydown', tusla, true);
    document.removeEventListener('pointerdown', isaretle, true);
  });

  const gizle = () => {
    if (durum.kapandi || durum.gizli) return;
    durum.gizli = true;
    durum.belirtec = null;
    durum.yigin = [];
    zamanlayicilar.forEach(clearInterval);
    kok.hidden = true;
    kok.replaceChildren();
    secenekler.gizle?.();
  };

  /** Aynı anda biten iki istek tek kod ister. Panelin backend'i kod sayısını sınırlar. */
  let acilanOturum = null;
  function oturumAc() {
    acilanOturum ??= oturumIste().finally(() => { acilanOturum = null; });
    return acilanOturum;
  }

  async function oturumIste() {
    let kod = null;
    try { kod = await secenekler.kodAl(); } catch { kod = null; }
    if (!kod) return false;
    try {
      const yanit = await sureliIstek(`${taban}/api/method/cronbi_chat.sso.exchange.redeem_code`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: kod }),
      });
      if (!yanit.ok) return false;
      durum.belirtec = (await yanit.json()).message?.access_token || null;
      return Boolean(durum.belirtec);
    } catch {
      return false;
    }
  }

  function sureliIstek(adres, { isaret, ...ayar }) {
    const denetleyici = new AbortController();
    isaret?.addEventListener('abort', () => denetleyici.abort(), { once: true });
    const sayac = setTimeout(() => denetleyici.abort(), ISTEK_SURESI_MS);
    return fetch(adres, { ...ayar, signal: denetleyici.signal, credentials: 'omit', cache: 'no-store' })
      .finally(() => clearTimeout(sayac));
  }

  const erisimYok = (hata) => [401, 403, 404].includes(hata?.durum);

  /**
   * Sohbet ucunu çağırır. Oturum bittiyse bir kez yeniden açar. Oturum açılamıyorsa kişinin izni kalmamıştır:
   * ekrandaki mesajlar silinir ve panele haber verilir. Ağ kesilirse ekran olduğu gibi kalır.
   */
  async function cagir(yontem, govde, yeniden = true, isaret = undefined) {
    if (durum.gizli) throw new Error('sohbet kapalı');
    const belirtec = durum.belirtec;
    const ayar = { isaret, headers: { Authorization: `Bearer ${belirtec}` } };
    let adres = `${taban}/api/method/${yontem}`;
    if (govde && govde.__get) {
      adres += '?' + new URLSearchParams(govde.__get);
    } else if (govde) {
      ayar.method = 'POST';
      ayar.headers['Content-Type'] = 'application/json';
      ayar.body = JSON.stringify(govde);
    }
    const yanit = await sureliIstek(adres, ayar);
    if ((yanit.status === 401 || yanit.status === 403) && yeniden) {
      // Bu sırada başka istek oturumu yenilemiş olabilir. O zaman yeni kod istenmez.
      if (durum.belirtec !== belirtec || (await oturumAc())) return cagir(yontem, govde, false, isaret);
      gizle();
    }
    if (!yanit.ok) throw Object.assign(new Error(`istek ${yanit.status}`), { durum: yanit.status });
    return (await yanit.json()).message;
  }

  const ozet = (metin) => {
    const duz = String(metin || '').replace(/\s+/g, ' ').trim();
    return duz.length > 140 ? `${duz.slice(0, 140)}…` : duz;
  };
  const kisiAdi = (m) => (m.is_bot_message ? m.bot : durum.kisiler.get(m.owner) || m.owner) || '';

  // Mesaj yazarken “/” ile ürün arama. Kanalın bağlı olduğu sitede ürün yoksa liste açılmaz.
  const urunKaynagi = urunKaynagiKur((govde, isaret) => cagir('cronbi_chat.products.search.search', govde, true, isaret));
  let urunSecimi = null;
  temizlikler.push(() => urunSecimi?.kaldir());
  // İmleç yazmadan da oynar. Liste imlecin yeni yerine göre açılır ya da kapanır.
  const imlecOynadi = () => { if (document.activeElement?.classList.contains('cs-kutu')) urunSecimi?.guncelle(); };
  document.addEventListener('selectionchange', imlecOynadi);
  temizlikler.push(() => document.removeEventListener('selectionchange', imlecOynadi));

  // --- Kanal listesi ---------------------------------------------------------
  const kanalSatiri = (kimlik) => listeBolmesi.querySelector(`[data-kanal="${CSS.escape(kimlik || '')}"]`);
  let cizilen = '';

  function listeyiCiz() {
    const satirlar = durum.kanallar.map((kanal) => {
      const sayi = durum.okunmamis.get(kanal.name) || 0;
      return oge('li', {},
        oge('button', {
          type: 'button', class: 'cs-satir', 'data-kanal': kanal.name,
          'aria-current': durum.yigin[0]?.kimlik === kanal.name ? 'true' : false,
          onclick: () => konusmayiAc({ kimlik: kanal.name, baslik: kanal.channel_name, ust: kanal.workspace }),
        },
        oge('span', { class: 'cs-satir-metin' },
          oge('span', { class: 'cs-satir-ad' }, kanal.channel_name),
          oge('span', { class: 'cs-satir-alt' }, kanal.workspace || '')),
        sayi ? oge('span', { class: 'cs-rozet', 'aria-label': `${sayi} okunmamış mesaj` }, String(sayi)) : null));
    });
    // Liste yenilenince klavye odağı aynı kanalda kalır.
    const odak = listeBolmesi.contains(document.activeElement) ? document.activeElement.dataset.kanal : null;
    listeBolmesi.replaceChildren(...[
      oge('header', { class: 'cs-ust' }, oge('h2', { class: 'cs-baslik' }, 'Sohbet')),
      durum.bildirim ? oge('p', { class: 'cs-bos', role: 'status' }, durum.bildirim) : null,
      durum.kanallar.length
        ? oge('ul', { class: 'cs-kanallar' }, ...satirlar)
        : oge('p', { class: 'cs-bos' }, 'Üyesi olduğunuz bir kanal yok.'),
    ].filter(Boolean));
    if (odak) kanalSatiri(odak)?.focus({ preventScroll: true });
  }

  async function listeyiYenile() {
    const [kanallar, sayilar] = await Promise.all([
      cagir('raven.api.raven_channel.get_all_channels', { __get: { hide_archived: 'true' } }),
      cagir('raven.api.raven_message.get_unread_count_for_channels').catch(() => []),
    ]);
    durum.kanallar = (kanallar?.channels || []).slice().sort((a, b) => a.channel_name.localeCompare(b.channel_name, 'tr'));
    durum.okunmamis = new Map((sayilar || []).map((s) => [s.name, s.unread_count]));
    const imza = JSON.stringify([durum.kanallar.map((k) => [k.name, k.channel_name]), [...durum.okunmamis]]);
    if (imza !== cizilen) listeyiCiz();
    cizilen = imza;
    const acik = durum.yigin[0]?.kimlik;
    if (acik && !durum.kanallar.some((k) => k.name === acik)) erisimiKapat();
  }

  /** Kişi açık kanaldan çıkarıldı. Kanalın mesajları ekrandan kalkar ve kişi nedenini okur. */
  function erisimiKapat() {
    durum.bildirim = 'Bu kanal artık size açık değil.';
    konusmayiKapat();
  }

  // --- Konuşma ----------------------------------------------------------------
  let mesajListesi = null;
  let gorulenler = '';
  /** Açık konuşmanın yanıt şeridini açar. Konuşma açılınca atanır. */
  let yanitiBaslat = null;

  /** Yanıtlanan mesajın özeti. Düz metindir, HTML olarak işlenmez. */
  function alintiyiCiz(m) {
    if (!m.is_reply || !m.replied_message_details) return null;
    let ust = m.replied_message_details;
    try { if (typeof ust === 'string') ust = JSON.parse(ust); } catch { return null; }
    if (!ust || typeof ust !== 'object') return null;
    return oge('blockquote', { class: 'cs-alinti' },
      oge('span', { class: 'cs-alinti-kim' }, `Yanıtlanan: ${kisiAdi(ust)}`),
      oge('span', { class: 'cs-alinti-metin' }, ozet(ust.content)));
  }

  function mesajiCiz(m) {
    const govde = oge('div', { class: 'cs-mesaj-govde' });
    govde.append(guvenliIcerik(m.text || ''));
    return oge('li', { class: 'cs-mesaj', 'data-bot': m.is_bot_message ? 'evet' : false },
      oge('div', { class: 'cs-mesaj-ust' },
        oge('span', { class: 'cs-mesaj-kim' }, kisiAdi(m)),
        oge('time', { class: 'cs-mesaj-saat' }, saatYaz(m.creation))),
      alintiyiCiz(m),
      govde,
      oge('button', {
        type: 'button', class: 'cs-yanitla',
        onclick: () => yanitiBaslat?.({ kimlik: m.name, kim: kisiAdi(m), metin: ozet(m.content) }),
      }, 'Yanıtla'),
      m.is_thread
        ? oge('button', {
          type: 'button', class: 'cs-dizi',
          onclick: () => konusmayiAc({ kimlik: m.name, baslik: 'Konu dizisi', ust: durum.yigin[0]?.baslik || '' }, true),
        }, 'Yanıtları göster')
        : null);
  }

  async function mesajlariYenile(asagiKaydir = false) {
    const acik = durum.yigin[durum.yigin.length - 1];
    if (!acik || !mesajListesi) return;
    const iste = () => cagir('raven.api.chat_stream.get_messages', {
      __get: { channel_id: acik.kimlik, limit: '40', update_last_visit: 'false' },
    }, false);
    let yanit;
    try {
      yanit = await iste();
    } catch (hata) {
      if (!erisimYok(hata)) throw hata;
      // Ya oturum bitti ya da kişi bu kanaldan çıkarıldı. Liste ikisini ayırır ve oturumu gerekirse yeniler.
      await listeyiYenile();
      if (acik !== durum.yigin[durum.yigin.length - 1]) return;
      try {
        yanit = await iste();
      } catch (ikinci) {
        if (erisimYok(ikinci) && acik === durum.yigin[durum.yigin.length - 1]) erisimiKapat();
        throw ikinci;
      }
    }
    if (acik !== durum.yigin[durum.yigin.length - 1]) return;
    const mesajlar = (yanit?.messages || []).filter((m) => m.message_type !== 'System').reverse();
    const imza = mesajlar.map((m) => m.name + (m.is_thread ? 't' : '') + (m.is_edited ? 'd' : '')).join(',');
    if (imza === gorulenler) return;
    const altta = mesajListesi.scrollHeight - mesajListesi.scrollTop - mesajListesi.clientHeight < 80;
    gorulenler = imza;
    mesajListesi.replaceChildren(
      ...(mesajlar.length ? mesajlar.map(mesajiCiz) : [oge('li', { class: 'cs-bos' }, 'Bu kanalda henüz mesaj yok.')]),
    );
    if (asagiKaydir || altta) mesajListesi.scrollTop = mesajListesi.scrollHeight;
  }

  function konusmayiAc(hedef, ustune = false) {
    durum.yigin = ustune ? [...durum.yigin, hedef] : [hedef];
    durum.bildirim = '';
    gorulenler = '';
    mesajListesi = oge('ol', { class: 'cs-mesajlar', 'aria-live': 'polite', tabindex: '0', 'aria-label': 'Mesajlar' });
    const kutu = oge('textarea', { class: 'cs-kutu', rows: '1', 'aria-label': 'Mesaj', placeholder: 'Mesaj yazın', maxlength: '4000' });
    const gonderDugmesi = oge('button', { type: 'submit', class: 'cs-gonder' }, 'Gönder');
    const uyari = oge('p', { class: 'cs-uyari', role: 'status' });
    const seritYeri = oge('div', { class: 'cs-yanit-yeri' });
    // Mesaja eklenen ürünlerin metindeki yeri ve bağlantısı. Adı silinen ürünün bağlantısı gönderilmez.
    let urunBaglantilari = [];
    let izlenenMetin = '';
    const baglantilariIzle = () => {
      urunBaglantilari = baglantilariKaydir(urunBaglantilari, izlenenMetin, kutu.value, kutu.selectionStart);
      izlenenMetin = kutu.value;
    };
    let yanitlanan = null;
    const yanitiKapat = () => {
      yanitlanan = null;
      seritYeri.replaceChildren();
    };
    yanitiBaslat = (hedefMesaj) => {
      yanitlanan = hedefMesaj;
      seritYeri.replaceChildren(
        oge('div', { class: 'cs-yanit-seridi' },
          oge('span', { class: 'cs-yanit-metin' },
            oge('span', { class: 'cs-alinti-kim' }, `Yanıtlanan: ${hedefMesaj.kim}`),
            oge('span', { class: 'cs-alinti-metin' }, hedefMesaj.metin)),
          oge('button', { type: 'button', class: 'cs-vazgec', 'aria-label': 'Yanıttan vazgeç', onclick: () => { yanitiKapat(); kutu.focus(); } }, 'Vazgeç')));
      kutu.focus();
    };
    const form = oge('form', {
      class: 'cs-yaz',
      onsubmit: async (olay) => {
        olay.preventDefault();
        if (!kutu.value.trim() || gonderDugmesi.disabled) return;
        gonderDugmesi.disabled = true;
        uyari.textContent = '';
        try {
          const govde = { channel_id: hedef.kimlik, text: baglantiliParagraf(kutu.value, urunBaglantilari).outerHTML };
          if (yanitlanan) Object.assign(govde, { is_reply: true, linked_message: yanitlanan.kimlik });
          await cagir('raven.api.raven_message.send_message', govde);
          kutu.value = '';
          baglantilariIzle();
          urunSecimi?.guncelle();
          yanitiKapat();
          await mesajlariYenile(true);
        } catch {
          uyari.textContent = 'Mesaj gönderilemedi. Yeniden deneyin.';
        } finally {
          gonderDugmesi.disabled = false;
          kutu.focus();
        }
      },
    }, kutu, gonderDugmesi);
    // iPhone'da odak kutudan çıkarsa klavye kapanır, düğme yer değiştirir ve dokunuş boşa gider.
    gonderDugmesi.addEventListener('mousedown', (olay) => olay.preventDefault());
    kutu.addEventListener('keydown', (olay) => {
      if (olay.key === 'Enter' && !olay.shiftKey && !olay.isComposing && olay.keyCode !== 229) {
        olay.preventDefault();
        form.requestSubmit();
      }
    });
    const metniDegistir = (bas, metin) => {
      kutu.setRangeText(metin, bas, kutu.selectionStart, 'end');
      baglantilariIzle();
    };
    urunSecimi?.kaldir();
    urunSecimi = urunSecimiKur({
      alan: kutu,
      yer: form,
      kanal: () => hedef.kimlik,
      kaynak: urunKaynagi,
      oku: () => (kutu.selectionStart === kutu.selectionEnd ? kutu.value.slice(0, kutu.selectionStart) : ''),
      yaz: (bas, urun) => {
        const etiket = urunEtiketi(urun);
        metniDegistir(bas, `${etiket} `);
        urunBaglantilari.push({ bas, son: bas + etiket.length, link: urun.link });
      },
      komutYaz: metniDegistir,
    });
    kutu.addEventListener('input', baglantilariIzle);
    kutu.addEventListener('input', urunSecimi.guncelle);
    const geri = oge('button', {
      type: 'button', class: 'cs-geri', 'aria-label': 'Kanallara dön',
      onclick: () => {
        // En çok iki kat vardır: kanal ve konu dizisi.
        if (durum.yigin.length > 1) konusmayiAc(durum.yigin[durum.yigin.length - 2]);
        else konusmayiKapat();
      },
    }, oge('span', { 'aria-hidden': 'true' }, '‹'), oge('span', { class: 'cs-geri-yazi' }, 'Geri'));
    if (durum.yigin.length > 1) geri.setAttribute('aria-label', 'Kanala dön');
    mesajBolmesi.replaceChildren(
      oge('header', { class: 'cs-ust' }, geri,
        oge('div', { class: 'cs-ust-metin' },
          oge('h2', { class: 'cs-baslik' }, hedef.baslik),
          hedef.ust ? oge('p', { class: 'cs-alt-baslik' }, hedef.ust) : null)),
      mesajListesi, uyari, seritYeri, form);
    mesajBolmesi.hidden = false;
    kok.dataset.gorunum = 'konusma';
    listeyiCiz();
    mesajlariYenile(true)
      .then(() => cagir('raven.api.raven_channel_member.track_visit', { channel_id: hedef.kimlik }).catch(() => {}))
      .then(() => { durum.okunmamis.delete(hedef.kimlik); })
      .catch(() => { uyari.textContent = 'Mesajlar şu anda alınamıyor.'; });
    if (kok.dataset.duzen === 'dar') geri.focus({ preventScroll: true });
  }

  function konusmayiKapat() {
    const kapanan = durum.yigin[0]?.kimlik;
    durum.yigin = [];
    mesajListesi = null;
    yanitiBaslat = null;
    urunSecimi?.kaldir();
    urunSecimi = null;
    mesajBolmesi.hidden = true;
    mesajBolmesi.replaceChildren();
    delete kok.dataset.gorunum;
    listeyiCiz();
    kanalSatiri(kapanan)?.focus({ preventScroll: true });
  }

  // --- Geniş ekran katmanı: yalnız gerektiğinde iner -----------------------------
  let genisKatman = null;
  const gozlemci = new ResizeObserver(([kayit]) => {
    const genis = kayit.contentRect.width >= GENIS_EKRAN;
    if (genis && !genisKatman) {
      genisKatman = import(new URL('masaustu.js', new URL(modulAdresi, location.href)).href)
        .then((katman) => katman.genisDuzeniKur(kok, modulAdresi))
        .catch(() => null);
    }
    Promise.resolve(genisKatman).then((katman) => { if (katman) katman.ayarla(genis); });
  });

  const hazir = (async () => {
    if (!(await oturumAc())) return gizle();
    try {
      const [kisiler] = await Promise.all([cagir('raven.api.raven_users.get_list').catch(() => []), listeyiYenile()]);
      durum.kisiler = new Map((kisiler || []).map((k) => [k.name, k.full_name || k.first_name || k.name]));
    } catch {
      return gizle();
    }
    if (durum.kapandi || durum.gizli) return;
    kap.replaceChildren(kok);
    listeyiCiz();
    gozlemci.observe(kok);
    // Canlı bağlantı başka adresten her sunucuda açılmaz. Bu yüzden yeni mesaj kısa aralıkla sorulur.
    const dongu = (is, ms) => {
      const kimlik = setInterval(() => { if (!document.hidden) is().catch(() => {}); }, ms);
      zamanlayicilar.add(kimlik);
    };
    dongu(() => mesajlariYenile(), MESAJ_YENILEME_MS);
    dongu(() => listeyiYenile(), LISTE_YENILEME_MS);
  })();

  return {
    hazir,
    /** Panel temasını değiştirince modül de değişir. */
    temaAyarla(tema) {
      kok.dataset.tema = temaSec(tema);
    },
    kaldir() {
      durum.kapandi = true;
      durum.belirtec = null;
      zamanlayicilar.forEach(clearInterval);
      gozlemci.disconnect();
      Promise.resolve(genisKatman).then((katman) => katman?.kaldir());
      temizlikler.forEach((is) => is());
      kok.remove();
    },
  };
}
