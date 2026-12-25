/*
 * Canlı destek kulakçığı. Bağımlılığı yoktur.
 *
 * Betik etiketi:
 *   <script async src="/canli-destek/kulakcik.js" data-site="istoc" data-sohbet="https://sohbet.ornek.com"></script>
 *   İsteğe bağlı: data-tema="acik|koyu|sistem", data-dil="tr|en|ar|ru", data-kulakcik="yok"
 * Betikle: window.CronbiDestek.baslat({ site, sohbet, tema, dil, kulakcik, klasor })
 *
 * Panel dosyaları ilk açılışta, bu dosyanın klasöründen iner. Sıkı CSP ile çalışır:
 * satır içi stil, satır içi olay ve HTML metni kullanılmaz.
 * Destek kapalıysa ya da sohbet sitesine ulaşılamazsa hiçbir şey görünmez.
 */
(() => {
  'use strict';
  if (window.CronbiDestek) return;

  // Bu klasördeki bir dosya değişince artırın. Yoksa tarayıcı eski dosyayı kullanabilir.
  const SURUM = '1.1.0';
  const OLAY = 'cronbi-destek:durum';
  const ACIK_ARALIK = 4000;
  const KAPALI_ARALIK = 20000;
  const EN_UZUN_ARALIK = 60000;
  const ISTEK_SURESI = 12000;
  const DOSYA_SURESI = 120000;
  const AYAR_OMRU = 5 * 60 * 1000;
  const GORUSME_OMRU = 24 * 60 * 60 * 1000;
  const SAGDAN_SOLA = ['ar', 'fa', 'he', 'ur'];
  const METIN = {
    tr: { ad: 'Canlı destek', yeni: (n) => `${n} yeni mesaj`, geldi: 'Canlı destekten yeni mesaj geldi.', acilmadi: 'Canlı destek açılmadı. Yeniden deneyin.' },
    en: { ad: 'Live support', yeni: (n) => (n === 1 ? '1 new message' : `${n} new messages`), geldi: 'You have a new message from live support.', acilmadi: 'Live support did not open. Try again.' },
  };

  // type="module" ile yüklenince currentScript boştur. O zaman etiket adresinden bulunur.
  const etiket = document.currentScript || document.querySelector('script[src*="kulakcik.js"]');
  let etkin = null;

  /** Tarayıcı deposu kapalı olabilir. O zaman görüşme yalnız bu sayfada sürer. */
  const depo = (tur) => {
    const yedek = new Map();
    const dene = (is, yoksa) => { try { return is(window[tur]); } catch { return yoksa(); } };
    return {
      oku: (ad) => dene((d) => JSON.parse(d.getItem(ad)), () => yedek.get(ad) ?? null),
      yaz: (ad, deger) => dene((d) => d.setItem(ad, JSON.stringify(deger)), () => yedek.set(ad, deger)),
      sil: (ad) => dene((d) => d.removeItem(ad), () => yedek.delete(ad)),
    };
  };

  function adres(deger) {
    try {
      const u = new URL(deger, document.baseURI);
      return u.protocol === 'https:' || u.protocol === 'http:' ? u : null;
    } catch {
      return null;
    }
  }

  function kur(secenek) {
    const betikAdresi = adres(etiket?.src || '');
    const klasor = adres(secenek.klasor || (betikAdresi ? new URL('.', betikAdresi).href : '/canli-destek/'));
    const sohbet = adres(secenek.sohbet || betikAdresi?.origin || '');
    if (!secenek.site || !klasor || !sohbet) return null;

    const dil = METIN[secenek.dil] ? secenek.dil : secenek.dil ? 'en' : 'tr';
    const metin = METIN[dil];
    const solda = SAGDAN_SOLA.includes(secenek.dil) || getComputedStyle(document.documentElement).direction === 'rtl';
    const kulakcikVar = secenek.kulakcik !== false;
    const kalici = depo('localStorage');
    const oturum = depo('sessionStorage');
    const GORUSME_ADI = `cronbi-destek:${secenek.site}`;
    const AYAR_ADI = `cronbi-destek-ayar:${secenek.site}:${dil}`;

    let ayar = null; // Sohbet sitesinin bu site için verdiği bilgiler
    let gorusme = null; // { t: anahtar, s: son geçerlilik anı, o: okunan son ekip mesajının anı }
    let mesajlar = [];
    let imlec = null;
    let acik = false;
    let kapandi = false;
    let zaman = 0;
    let hataSayisi = 0;
    let suren = null;
    let gonderim = 0; // Her gönderim bu sayıyı artırır. Daha önce sorulan liste eskimiş sayılır.
    let yolda = 0;
    let panel = null;
    let panelIsi = null;
    let donusOdagi = null;
    let sonDurum = '';

    // --- Gölge ağacı ---------------------------------------------------------------------
    const ev = document.createElement('cronbi-destek');
    // Kutusu yoktur. Kulakçık ve panel kendi katmanını doğrudan sayfada alır.
    ev.style.setProperty('display', 'contents', 'important');
    const golge = ev.attachShadow({ mode: 'open' });
    const kok = document.createElement('div');
    kok.className = 'kok';
    kok.lang = dil;
    kok.dir = 'ltr';
    kok.dataset.kenar = solda ? 'sol' : 'sag';
    kok.dataset.tema = ['acik', 'koyu'].includes(secenek.tema) ? secenek.tema : 'sistem';
    const duyuru = document.createElement('div');
    duyuru.setAttribute('role', 'status');
    // Yalnız ekran okuyucu duyar. Stil dosyası inmeden de gizli kalmalıdır.
    Object.assign(duyuru.style, { position: 'fixed', width: '1px', height: '1px', overflow: 'hidden', clipPath: 'inset(50%)', whiteSpace: 'nowrap' });
    // Panel dosyası inmezse görünür. Stil dosyası da inmemiş olabilir, bu yüzden stili buradadır.
    const acilmadi = document.createElement('div');
    acilmadi.setAttribute('role', 'alert');
    Object.assign(acilmadi.style, {
      position: 'fixed', bottom: '16px', [solda ? 'left' : 'right']: '16px', maxWidth: 'min(320px, calc(100vw - 32px))', boxSizing: 'border-box',
      padding: '12px 16px', borderRadius: 'var(--kd-kose, 12px)', background: 'var(--kd-metin, CanvasText)', color: 'var(--kd-zemin, Canvas)',
      font: '16px/1.45 var(--cronbi-destek-yazi, Outfit, system-ui, sans-serif)', zIndex: 'var(--cronbi-destek-panel-katman, 1001)', display: 'none',
    });
    function acilmadiYaz(yazi) {
      acilmadi.textContent = yazi;
      acilmadi.style.display = yazi ? 'block' : 'none';
    }
    kok.append(duyuru, acilmadi);
    golge.append(kok);

    const stiller = {};
    function stil(ad) {
      stiller[ad] ||= new Promise((tamam, olmadi) => {
        const bag = document.createElement('link');
        bag.rel = 'stylesheet';
        bag.href = new URL(`${ad}?v=${SURUM}`, klasor).href;
        bag.addEventListener('load', tamam, { once: true });
        bag.addEventListener('error', olmadi, { once: true });
        golge.append(bag);
      }).catch((hata) => { delete stiller[ad]; throw hata; });
      return stiller[ad];
    }

    const kulakcik = document.createElement('button');
    kulakcik.type = 'button';
    kulakcik.className = 'kulakcik';
    kulakcik.setAttribute('aria-haspopup', 'dialog');
    const kulakcikYazi = document.createElement('span');
    kulakcikYazi.className = 'kulakcik-yazi';
    kulakcikYazi.textContent = metin.ad;
    const sayac = document.createElement('span');
    sayac.className = 'sayac';
    sayac.hidden = true;
    kulakcik.append(kulakcikYazi, sayac);
    kulakcik.addEventListener('click', () => ac());

    // --- Durum ---------------------------------------------------------------------------
    const ekipMesajlari = () => mesajlar.filter((m) => m.from === 'agent');
    const okunmamis = () => ekipMesajlari().filter((m) => m.at > (gorusme?.o || 0)).length;

    function durumuBildir() {
      const durum = { hazir: !!ayar && !kapandi, acik, okunmamis: okunmamis() };
      kulakcik.hidden = acik;
      kulakcik.setAttribute('aria-expanded', String(acik));
      sayac.hidden = !durum.okunmamis;
      sayac.textContent = durum.okunmamis > 9 ? '9+' : String(durum.okunmamis || '');
      kulakcik.setAttribute('aria-label', durum.okunmamis ? `${metin.ad}, ${metin.yeni(durum.okunmamis)}` : metin.ad);
      const iz = JSON.stringify(durum);
      if (iz === sonDurum) return;
      sonDurum = iz;
      window.dispatchEvent(new CustomEvent(OLAY, { detail: durum }));
    }

    function gorusmeyiYaz() {
      gorusme.s = Date.now() + GORUSME_OMRU;
      kalici.yaz(GORUSME_ADI, gorusme);
    }

    function gorusmeyiUnut() {
      gorusme = null;
      mesajlar = [];
      imlec = null;
      kalici.sil(GORUSME_ADI);
      clearTimeout(zaman);
    }

    function gorusmeyiOku() {
      const kayit = kalici.oku(GORUSME_ADI);
      if (!kayit || typeof kayit.t !== 'string') return null;
      if (kayit.s > Date.now()) return kayit;
      kalici.sil(GORUSME_ADI);
      return null;
    }

    /** Açık ve görünen panelde ekip mesajı okunmuş sayılır. */
    function okunduYap() {
      const son = ekipMesajlari().at(-1)?.at || 0;
      if (!gorusme || !acik || document.hidden || son <= (gorusme.o || 0)) return;
      gorusme.o = son;
      gorusmeyiYaz();
    }

    // --- Sohbet sitesi -------------------------------------------------------------------
    /** Yanıt JSON'dur. Yalnız `file` ucu dosyanın kendisini verir. */
    async function cagir(uc, govde = {}) {
      const dosya = uc === 'file';
      const durdurucu = new AbortController();
      const sure = setTimeout(() => durdurucu.abort(), dosya ? DOSYA_SURESI : ISTEK_SURESI);
      try {
        const yanit = await fetch(new URL(`/api/method/cronbi_chat.live.api.${uc}`, sohbet), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ site: secenek.site, ...govde }),
          credentials: 'omit',
          referrerPolicy: 'no-referrer',
          cache: 'no-store',
          signal: durdurucu.signal,
        });
        if (dosya && yanit.ok) return await yanit.blob();
        const sonuc = (await yanit.json().catch(() => null))?.message;
        if (sonuc?.ok) return sonuc;
        throw Object.assign(new Error('canli-destek'), { kod: sonuc?.code || 'baglanti', bekle: sonuc?.retry_after || 0 });
      } catch (hata) {
        throw hata.kod && typeof hata.kod === 'string' ? hata : Object.assign(new Error('canli-destek'), { kod: 'baglanti', bekle: 0 });
      } finally {
        clearTimeout(sure);
      }
    }

    function sonucuAl(sonuc) {
      hataSayisi = 0;
      if (sonuc.token) gorusme = { t: sonuc.token, o: 0 };
      if (!gorusme) return;
      imlec = sonuc.cursor;
      if (sonuc.messages) {
        const once = okunmamis();
        mesajlar = sonuc.messages;
        if (!acik && okunmamis() > once) duyuru.textContent = metin.geldi;
      }
      okunduYap();
      // Her yazış öteki pencereyi uyandırır. Bu yüzden yalnız gerekince yazılır.
      if (sonuc.token || gorusme.s < Date.now() + GORUSME_OMRU - 60_000) gorusmeyiYaz();
      panel?.goster(goruntu());
      durumuBildir();
    }

    function planla(ms) {
      clearTimeout(zaman);
      if (!gorusme || kapandi || document.hidden) return;
      zaman = setTimeout(sor, ms ?? (acik ? ACIK_ARALIK : KAPALI_ARALIK));
    }

    async function sor() {
      if (suren || yolda || !gorusme) return;
      const sorulan = gorusme.t;
      const gonderimOnce = gonderim;
      suren = cagir('poll', { token: sorulan, cursor: imlec });
      let bekleme;
      try {
        const sonuc = await suren;
        // Bu arada görüşme bitmiş ya da değişmiş olabilir.
        if (gorusme?.t === sorulan && gonderimOnce === gonderim) sonucuAl(sonuc);
      } catch (hata) {
        if (gorusme?.t !== sorulan) return;
        if (hata.kod === 'gone') return bitti();
        hataSayisi += 1;
        bekleme = Math.min(EN_UZUN_ARALIK, Math.max(hata.bekle * 1000, ACIK_ARALIK * 2 ** hataSayisi));
        panel?.goster(goruntu());
      } finally {
        suren = null;
        planla(bekleme);
      }
    }

    function bitti() {
      gorusmeyiUnut();
      panel?.goster({ ...goruntu(), bitti: true });
      durumuBildir();
    }

    const goruntu = () => ({ gorusmeVar: !!gorusme, mesajlar, kopuk: hataSayisi > 1 });

    // --- Panelin kullandığı işler ----------------------------------------------------------
    const isler = {
      async gonder({ text, name, client_id }) {
        const govde = { text, client_id };
        gonderim += 1;
        yolda += 1;
        try {
          if (gorusme) sonucuAl(await cagir('send', { ...govde, token: gorusme.t, cursor: imlec }));
          else sonucuAl(await cagir('start', { ...govde, name, page: location.origin + location.pathname }));
        } catch (hata) {
          if (hata.kod === 'gone' && gorusme) bitti();
          throw hata;
        } finally {
          yolda -= 1;
          planla();
        }
      },
      /** Ekibin gönderdiği dosyanın içeriği. */
      async dosya(message) {
        const sorulan = gorusme?.t;
        try {
          return await cagir('file', { token: sorulan, message });
        } catch (hata) {
          if (hata.kod === 'gone' && sorulan && gorusme?.t === sorulan) bitti();
          throw hata;
        }
      },
      async bitir() {
        const { t } = gorusme || {};
        if (t) await cagir('close', { token: t }).catch((hata) => { if (hata.kod !== 'gone') throw hata; });
        bitti();
      },
      kapat: () => kapat(),
    };

    // --- Açma ve kapama --------------------------------------------------------------------
    function panelYukle() {
      panelIsi ||= Promise.all([
        new Promise((tamam, olmadi) => {
          if (api.panelKur) return tamam();
          const betik = document.createElement('script');
          betik.src = new URL(`panel.js?v=${SURUM}`, klasor).href;
          betik.addEventListener('load', tamam, { once: true });
          betik.addEventListener('error', olmadi, { once: true });
          document.head.append(betik);
        }),
        stil('ortak.css'),
        stil('panel.css'),
      ]).then(() => {
        if (kapandi) return;
        panel = api.panelKur({ kok, dil, ayar, isler });
        panel.goster(goruntu());
      }).catch((hata) => { panelIsi = null; throw hata; });
      return panelIsi;
    }

    async function ac() {
      if (acik || kapandi) return;
      if (!ayar) { acilsin = true; return; }
      donusOdagi = golge.activeElement || document.activeElement;
      // Safari, fareyle tıklanan düğmeye odak vermez. O zaman tıklanan düğme hatırlanır.
      if (!donusOdagi || donusOdagi === document.body) donusOdagi = window.event?.target?.closest?.('button, a[href], [tabindex]');
      acik = true;
      acilmadiYaz('');
      try {
        await panelYukle();
      } catch {
        acik = false;
        durumuBildir();
        acilmadiYaz(metin.acilmadi);
        return;
      }
      if (!acik || kapandi) return;
      panel.ac();
      duyuru.textContent = '';
      okunduYap();
      durumuBildir();
      planla(0);
    }

    function kapat() {
      acilsin = false;
      if (!acik) return;
      acik = false;
      const icerideydi = golge.activeElement;
      durumuBildir();
      panel?.kapat();
      // Odak, paneli açan düğmeye döner. Düğme artık yoksa kulakçığa gider.
      if (icerideydi || document.activeElement === document.body) {
        const hedef = donusOdagi?.isConnected && donusOdagi !== document.body ? donusOdagi : kulakcik;
        hedef.focus({ preventScroll: true });
      }
      planla();
    }
    let acilsin = false;

    // --- Olaylar ---------------------------------------------------------------------------
    // Görünür odak yalnız Tab ile açılır, işaretçi kapatır. Odağın kendisi değişmez.
    const olaylar = [
      [document, 'keydown', (o) => { if (o.key === 'Tab') kok.dataset.klavye = 'acik'; }, true],
      [document, 'pointerdown', () => { delete kok.dataset.klavye; }, true],
      [document, 'visibilitychange', () => {
        if (document.hidden) return clearTimeout(zaman);
        okunduYap();
        durumuBildir();
        planla(0);
      }],
      [window, 'storage', (o) => {
        if (o.key !== GORUSME_ADI) return;
        const kayit = gorusmeyiOku();
        if (!kayit && gorusme) return bitti();
        if (!kayit) return;
        const baskaGorusme = kayit.t !== gorusme?.t;
        if (baskaGorusme) { mesajlar = []; imlec = null; }
        gorusme = kayit;
        panel?.goster(goruntu());
        durumuBildir();
        if (baskaGorusme) planla(0);
      }],
    ];
    olaylar.forEach(([hedef, ad, is, yakala]) => hedef.addEventListener(ad, is, yakala));

    async function basla() {
      const kayit = oturum.oku(AYAR_ADI);
      let yeni = kayit?.an > Date.now() - AYAR_OMRU ? kayit.ayar : null;
      if (!yeni) {
        yeni = await cagir('config', { lang: dil }).catch((hata) => (hata.kod === 'unavailable' ? { ok: false } : null));
        if (yeni) oturum.yaz(AYAR_ADI, { an: Date.now(), ayar: yeni });
      }
      if (kapandi) return;
      if (!yeni?.ok) return durumuBildir();
      if (kulakcikVar) {
        kulakcik.style.display = 'none';
        kok.append(kulakcik);
        // Body dışında durur: panel tam ekranken body kapatılabilir.
        document.documentElement.append(ev);
        if (!(await Promise.all([stil('ortak.css'), stil('kulakcik.css')]).then(() => true, () => false)) || kapandi) return ev.remove();
        kulakcik.style.display = '';
      } else {
        document.documentElement.append(ev);
      }
      ayar = yeni;
      gorusme = gorusmeyiOku();
      durumuBildir();
      planla(0);
      if (acilsin) ac();
    }
    basla().catch(() => {});

    return {
      secenek,
      ac: () => { ac().catch(() => {}); },
      kapat,
      kaldir() {
        kapat();
        kapandi = true;
        clearTimeout(zaman);
        olaylar.forEach(([hedef, ad, is, yakala]) => hedef.removeEventListener(ad, is, yakala));
        panel?.kaldir();
        ev.remove();
        durumuBildir();
      },
    };
  }

  const api = {
    baslat(secenek = {}) {
      const temiz = { site: secenek.site, sohbet: secenek.sohbet, tema: secenek.tema, dil: secenek.dil, kulakcik: secenek.kulakcik, klasor: secenek.klasor };
      // Aynı ayarla ikinci çağrı bir şey yapmaz. Farklı ayar, örneğin yeni dil, baştan kurar.
      if (etkin && JSON.stringify(etkin.secenek) === JSON.stringify(temiz)) return;
      api.kaldir();
      try { etkin = kur(temiz); } catch { etkin = null; }
    },
    ac: () => etkin?.ac(),
    kapat: () => etkin?.kapat(),
    kaldir() { etkin?.kaldir(); etkin = null; },
  };
  window.CronbiDestek = api;

  const veri = etiket?.dataset;
  if (!veri?.site) return;
  const kendindenBasla = () => { if (!etkin) api.baslat({ site: veri.site, sohbet: veri.sohbet, tema: veri.tema, dil: veri.dil, kulakcik: veri.kulakcik !== 'yok' }); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', kendindenBasla, { once: true });
  else kendindenBasla();
})();
