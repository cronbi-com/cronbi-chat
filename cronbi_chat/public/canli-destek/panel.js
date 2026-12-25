/* Canlı destek paneli. Bu dosyayı kulakcik.js ilk açılışta yükler. Kendi başına çalışmaz. */
(() => {
  'use strict';
  const METIN = {
    tr: {
      baslik: 'Canlı destek', kapat: 'Kapat', karsilama: 'Merhaba. Sorunuzu yazın, ekibimiz size buradan yanıt verir.',
      kapaliSaat: 'Şu anda çalışma saatleri dışındayız. Mesajınızı yazabilirsiniz.',
      ad: 'Adınız (isteğe bağlı)', mesaj: 'Mesajınız', ornek: 'Mesajınızı yazın', altBaslik: 'Ekibimiz size buradan yanıt verir', gonder: 'Gönder', gizlilikOnce: 'Ekibimiz yazdıklarınızı okur ve saklar.', gizlilik: 'Gizlilik metnini okuyun',
      yeniSekme: '(yeni sekmede açılır)', bos: 'Önce mesajınızı yazın.', siz: 'Siz', ekip: 'Destek ekibi', gorusme: 'Görüşme',
      ulasti: 'Mesajınız ekibe ulaştı. Yanıt burada görünür.', gonderiliyor: 'Gönderiliyor…', gitmedi: 'Mesaj gönderilemedi.', yeniden: 'Yeniden gönder',
      hizli: 'Çok sık mesaj yazdınız. Biraz bekleyin ve yeniden gönderin.', kopuk: 'Bağlantı kesildi. Yeniden bağlanmayı deniyoruz.',
      bitir: 'Görüşmeyi bitir', dolu: 'Bu görüşme doldu. Önce görüşmeyi bitirin. Sonra yeni bir görüşme başlatın.', soru: 'Görüşme bitsin mi? Mesajlar bu ekrandan silinir.', evet: 'Evet, bitir', vazgec: 'Vazgeç',
      bitmedi: 'Görüşme bitirilemedi. Yeniden deneyin.', bitti: 'Görüşme bitti.', yeni: 'Yeni görüşme başlat',
      randevu: 'Randevu saatinizi seçin', resim: 'Resim', indir: 'İndir', iniyor: 'Dosya iniyor…', inmedi: 'Dosya inmedi. Yeniden deneyin.',
    },
    en: {
      baslik: 'Live support', kapat: 'Close', karsilama: 'Hello. Write your question and our team will answer you here.',
      kapaliSaat: 'We are closed right now. You can still leave your message.',
      ad: 'Your name (optional)', mesaj: 'Your message', ornek: 'Write your message', altBaslik: 'Our team answers you here', gonder: 'Send', gizlilikOnce: 'Our team reads and stores what you write.', gizlilik: 'Read the privacy notice',
      yeniSekme: '(opens in a new tab)', bos: 'Write your message first.', siz: 'You', ekip: 'Support team', gorusme: 'Conversation',
      ulasti: 'Our team has your message. The answer will appear here.', gonderiliyor: 'Sending…', gitmedi: 'The message was not sent.', yeniden: 'Send again',
      hizli: 'You are writing too fast. Wait a moment and send it again.', kopuk: 'The connection was lost. We are trying to reconnect.',
      bitir: 'End the conversation', dolu: 'This conversation is full. End it first. Then start a new one.', soru: 'End the conversation? The messages will leave this screen.', evet: 'Yes, end it', vazgec: 'Keep it',
      bitmedi: 'The conversation could not be ended. Try again.', bitti: 'The conversation has ended.', yeni: 'Start a new conversation',
      randevu: 'Choose your appointment time', resim: 'Picture', indir: 'Download', iniyor: 'The file is downloading…', inmedi: 'The file did not download. Try again.',
    },
  };
  // Dar ya da kısa ekranda panel tam ekrandır. Aynı sınır panel.css dosyasında da vardır.
  const TAM_EKRAN = '(max-width: 599.98px), (max-height: 479.98px)';
  // Aynı kişinin bu süre içindeki mesajları tek öbekte durur.
  const OBEK_SURESI = 5 * 60_000;
  // Başlık ve yazma yeri bu yüksekliğe birlikte sığar.
  const EN_AZ_YUKSEKLIK = 240;
  const KENAR_PAYI = 48; // Geniş ekranda panelin üstündeki ve altındaki boşluk
  const CIFT_TIKLAMA = 500; // Milisaniye
  // Daha büyük resim kendiliğinden inmez. Ziyaretçi onu düğmeyle indirir.
  const ONIZLEME_BAYT = 2 * 1024 * 1024;
  const ONIZLEME_PIKSEL = 640;

  /** Öğe kurar. Metin her zaman yazı olarak eklenir, HTML olarak okunmaz. */
  function oge(ad, ozellik = {}, ...cocuklar) {
    const e = document.createElement(ad);
    for (const [k, v] of Object.entries(ozellik)) {
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, '');
      else if (v !== false && v != null) e.setAttribute(k, v);
    }
    e.append(...cocuklar.filter((c) => c != null));
    return e;
  }
  const dugme = (sinif, yazi, onclick, ek = {}) => oge('button', { type: 'button', class: `dugme ${sinif}`, onclick, ...ek }, oge('span', { class: 'dugme-yazi' }, yazi));
  /** Çizgi simge. Adı düğmenin aria-label değeri söyler. */
  function simge(yol) {
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    const cizgi = document.createElementNS(NS, 'path');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', 'simge');
    svg.setAttribute('aria-hidden', 'true');
    cizgi.setAttribute('d', yol);
    svg.append(cizgi);
    return svg;
  }
  const SIMGE = { kapat: 'M6 6l12 12M18 6L6 18', gonder: 'M20.5 3.5L3.5 10l7 3.5 3.5 7 6.5-17zM10.5 13.5l4-4' };
  const kimlik = () => crypto.randomUUID?.() ?? [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');

  function panelKur({ kok, dil, ayar, isler }) {
    const m = METIN[dil];
    const sayi = (unit, deger) => new Intl.NumberFormat(dil, { style: 'unit', unit, maximumFractionDigits: 1 }).format(deger);
    const boyut = (bayt) => (bayt < 1e6 ? sayi('kilobyte', Math.max(1, Math.round(bayt / 1e3))) : sayi('megabyte', bayt / 1e6));
    const saat = new Intl.DateTimeFormat(dil, { hour: '2-digit', minute: '2-digit' });
    const bekleyenler = []; // Henüz sohbet sitesine ulaşmamış mesajlar
    let son = { gorusmeVar: false, mesajlar: [], kopuk: false, bitti: false };
    let acik = false;
    let acilis = 0;
    let bitiyor = false;
    let gonderimZinciri = Promise.resolve();

    const baslik = oge('h2', { class: 'baslik', id: 'baslik', tabindex: '-1' }, m.baslik);
    const altBaslik = oge('p', { class: 'alt-baslik' }, m.altBaslik);
    const bitirDugmesi = dugme('sade sessiz', m.bitir, () => soruyuGoster(true));
    const kapatDugmesi = oge('button', { type: 'button', class: 'dugme sade kapat', 'aria-label': m.kapat, title: m.kapat, onclick: isler.kapat }, simge(SIMGE.kapat));
    const evet = dugme('dolu', m.evet, bitir);
    const soru = oge('div', { class: 'soru', role: 'group', 'aria-label': m.bitir, hidden: true },
      oge('p', {}, m.soru), oge('div', { class: 'satir' }, evet, dugme('cizgili', m.vazgec, () => { soruyuGoster(false); bitirDugmesi.focus(); })));
    const bitirme = oge('div', { class: 'bitirme', hidden: true }, bitirDugmesi, soru);

    const giris = oge('div', { class: 'giris' },
      oge('p', { class: 'karsilama' }, ayar.welcome || m.karsilama),
      ayar.open ? null : oge('p', { class: 'bilgi' }, ayar.outside_hours || m.kapaliSaat));
    const liste = oge('ol', { class: 'mesajlar' });
    const gunluk = oge('div', { class: 'gunluk', role: 'log', 'aria-label': m.gorusme, tabindex: '0' }, liste);
    // Bu öğe hep durur, yalnız yazısı değişir. Ekran okuyucu değişen yazıyı böyle duyurur.
    const bilgi = oge('p', { class: 'bilgi durum', role: 'status' });
    const yeniDugmesi = dugme('dolu', m.yeni, yeniGorusme);
    const bitis = oge('div', { class: 'bitis', hidden: true }, yeniDugmesi);
    const govde = oge('div', { class: 'govde' }, giris, gunluk, bilgi, bitirme, bitis);

    const ad = oge('input', { class: 'alan', id: 'ad', type: 'text', autocomplete: 'given-name', maxlength: '60', dir: 'auto' });
    const adSatiri = oge('div', { class: 'alan-satiri' }, oge('label', { for: 'ad' }, m.ad), ad);
    const kutu = oge('textarea', { class: 'alan', id: 'mesaj', rows: '1', placeholder: m.ornek, maxlength: String(ayar.max_text), dir: 'auto', 'aria-describedby': 'uyari' });
    const uyari = oge('p', { class: 'uyari', id: 'uyari', role: 'alert' });
    const gizlilik = oge('p', { class: 'gizlilik' }, `${m.gizlilikOnce} `,
      oge('a', { href: ayar.privacy_url, target: '_blank', rel: 'noopener noreferrer' }, m.gizlilik, oge('span', { class: 'gorunmez' }, ` ${m.yeniSekme}`)));
    const form = oge('form', { class: 'yaz', novalidate: true, onsubmit: (o) => { o.preventDefault(); yolla(); } },
      adSatiri,
      oge('div', { class: 'alan-satiri' }, oge('label', { for: 'mesaj' }, m.mesaj),
        oge('div', { class: 'yazma' }, kutu, oge('button', { type: 'submit', class: 'dugme dolu gonder', 'aria-label': m.gonder, title: m.gonder }, simge(SIMGE.gonder)))),
      uyari, gizlilik);

    // tabindex: panelin boş yerine tıklanınca odak panelde kalır. Yoksa Escape çalışmaz.
    const panel = oge('section', { class: 'panel', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': 'baslik', tabindex: '-1', hidden: true },
      oge('header', { class: 'ust' }, oge('div', { class: 'adlar' }, baslik, altBaslik), kapatDugmesi), govde, form);
    // Örtü yalnız fare ve dokunma içindir. Klavyede Escape ve "Kapat" düğmesi vardır.
    // Çift tıklamanın ikinci vuruşu örtüye denk gelebilir. O vuruş paneli kapatmaz.
    const ortu = oge('div', { class: 'ortu', hidden: true, onclick: () => { if (performance.now() - acilis > CIFT_TIKLAMA) isler.kapat(); } });
    kok.append(ortu, panel);

    /** Yazma yeri yazıyla birlikte büyür. En büyük boyu panel.css dosyasındadır. */
    function boyla() {
      kutu.style.height = '';
      if (kutu.scrollHeight > kutu.clientHeight) kutu.style.height = `${kutu.scrollHeight + kutu.offsetHeight - kutu.clientHeight}px`;
    }

    kutu.addEventListener('keydown', (o) => {
      // Dokunmatik klavyede Enter yeni satır açar. Orada gönder düğmesi kullanılır.
      if (o.key !== 'Enter' || o.shiftKey || o.isComposing || matchMedia('(pointer: coarse)').matches) return;
      o.preventDefault();
      form.requestSubmit();
    });
    kutu.addEventListener('input', () => { uyari.textContent = ''; boyla(); });
    // Odak panelin dışına düşse de Escape çalışır. Site, panel açıkken bu tuşu görmez.
    function kacis(o) {
      if (!acik || o.key !== 'Escape' || o.isComposing) return;
      o.stopPropagation();
      isler.kapat();
    }
    window.addEventListener('keydown', kacis, true);

    const alttaMi = () => govde.scrollHeight - govde.scrollTop - govde.clientHeight < 60;
    const altaKay = () => { govde.scrollTop = govde.scrollHeight; };

    // --- Dosyalar --------------------------------------------------------------------------
    /** Resim tuvale çizilir. Böylece sitenin CSP kuralına resim izni eklemek gerekmez. */
    async function onizleme(blob, ad) {
      const resim = await createImageBitmap(blob);
      const oran = Math.min(1, ONIZLEME_PIKSEL / Math.max(resim.width, resim.height));
      const tuval = oge('canvas', { class: 'onizleme', role: 'img', 'aria-label': ad });
      tuval.width = Math.max(1, Math.round(resim.width * oran));
      tuval.height = Math.max(1, Math.round(resim.height * oran));
      tuval.getContext('2d').drawImage(resim, 0, 0, tuval.width, tuval.height);
      resim.close();
      return tuval;
    }

    function kaydet(blob, ad) {
      // iPhone, PDF türündeki dosyayı indirmez, sitenin yerine açar. Bu tür bütün tarayıcılarda indirir.
      const adres = URL.createObjectURL(new Blob([blob], { type: 'application/octet-stream' }));
      oge('a', { href: adres, download: ad }).click();
      setTimeout(() => URL.revokeObjectURL(adres), 60_000);
    }

    // Resimler sırayla iner ve çizilir. Birlikte açılan çok sayıda resim telefonun belleğini doldurabilir.
    let onizlemeZinciri = Promise.resolve();

    function dosyaOgesi({ id, file }) {
      let inen = null; // Önizleme için inen dosya, düğmeye basınca yeniden inmez.
      const al = () => (inen ||= isler.dosya(id).catch((hata) => { inen = null; throw hata; }));
      const durum = oge('p', { class: 'dosya-durum' });
      let suruyor = false;
      const indir = dugme('cizgili', m.indir, async () => {
        if (suruyor) return;
        suruyor = true;
        durum.textContent = m.iniyor;
        try {
          kaydet(await al(), file.name);
          durum.textContent = '';
        } catch {
          durum.textContent = m.inmedi;
        } finally {
          suruyor = false;
        }
      }, { 'aria-label': `${m.indir}: ${file.name}` });
      const kart = oge('div', { class: 'dosya' },
        oge('p', { class: 'dosya-ad', dir: 'auto' }, file.name),
        oge('p', { class: 'kim' }, `${file.kind === 'image' ? m.resim : 'PDF'}, ${boyut(file.size)}`),
        indir, durum);
      if (file.kind === 'image' && file.size <= ONIZLEME_BAYT) {
        onizlemeZinciri = onizlemeZinciri.then(async () => {
          if (!kart.isConnected) return;
          const tuval = await onizleme(await al(), file.name);
          const altta = alttaMi();
          kart.prepend(tuval);
          if (altta) altaKay();
        }).catch(() => {}); // Önizleme olmasa da dosya düğmeyle iner.
      }
      return kart;
    }

    // --- Mesajlar --------------------------------------------------------------------------
    /** CRM'in randevu bağlantıları yazıdan ayrılır ve düğme olur. Uzun adres ekranda görünmez. */
    function randevuyuAyir(parcalar) {
      const adresler = [...new Set(parcalar.filter((p) => p.kind === 'appointment').map((p) => p.href))];
      if (!adresler.length) return { yazi: parcalar, adresler };
      // Çıkan adresin yerini bu özel harf tutar. Böylece ondan kalan boşluk ve nokta da temizlenir.
      const YER = '\uE000';
      const yazi = [];
      for (const p of parcalar) {
        if (p.href && p.kind !== 'appointment') { yazi.push(p); continue; }
        // Ekibin bağlantıya kendi yazdığı sözler cümlede kalır. Yalnız adresin kendisi çıkar.
        const adresMi = p.href && (p.text === p.href || /^https?:\/\/\S+$/i.test(p.text) || p.text.includes('sales_partner_core.rest.yonlendir'));
        const text = adresMi ? YER : p.text;
        const onceki = yazi.at(-1);
        if (onceki && !onceki.href) onceki.text += text;
        else yazi.push({ text });
      }
      for (const p of yazi) {
        if (p.href) continue;
        p.text = p.text
          .replace(/ *\uE000([.,;]?)/g, (_, isaret, yer, tumu) => (/[^\s\uE000•:.,;!?][ \uE000]*$/.test(tumu.slice(0, yer)) ? isaret : ''))
          .replace(/^• *$/gm, '').replace(/ *\n */g, '\n').replace(/\n{3,}/g, '\n\n');
      }
      if (yazi.length && !yazi[0].href) yazi[0].text = yazi[0].text.trimStart();
      if (yazi.length && !yazi.at(-1).href) yazi.at(-1).text = yazi.at(-1).text.trimEnd();
      if (yazi.every((p) => !p.href && /^[\s.,;:!?•()-]*$/.test(p.text))) return { yazi: [], adresler };
      return { yazi: yazi.filter((p) => p.text), adresler };
    }

    const randevuDugmesi = (href) => oge('a', { class: 'dugme dolu randevu', href, target: '_blank', rel: 'noopener noreferrer nofollow' },
      oge('span', { class: 'dugme-yazi' }, m.randevu), oge('span', { class: 'gorunmez' }, ` ${m.yeniSekme}`));

    /** `devam`: aynı kişi az önce de yazdı. Adı görünmez, yalnız ekran okuyucu duyar. */
    function mesajOgesi(mesaj, devam) {
      const benim = mesaj.from === 'visitor';
      const { yazi, adresler } = randevuyuAyir(mesaj.parts);
      const metin = yazi.length > 0 && oge('p', { class: 'metin', dir: 'auto' }, ...yazi.map((p) => (p.href
        ? oge('a', { href: p.href, target: '_blank', rel: 'noopener noreferrer nofollow' }, p.text)
        : p.text)));
      const kisi = benim ? m.siz : mesaj.name || m.ekip;
      const kim = oge('p', { class: devam ? 'kim gorunmez' : 'kim' }, oge('span', { class: 'kisi' }, kisi), mesaj.at ? ` ${saat.format(mesaj.at)}` : '');
      const harf = benim || devam ? null : [...kisi][0].toLocaleUpperCase(dil);
      return oge('li', { class: `mesaj ${benim ? 'benim' : 'ekibin'}${devam ? ' devam' : ''}`, 'data-harf': harf }, kim, mesaj.file ? dosyaOgesi(mesaj) : null, metin || null, ...adresler.map(randevuDugmesi));
    }

    function bekleyenOgesi(b, devam) {
      const e = mesajOgesi({ from: 'visitor', parts: [{ text: b.text }] }, devam);
      e.append(oge('p', { class: 'kim' }, b.hata ? b.hata : m.gonderiliyor));
      if (b.hata) e.append(dugme('cizgili', m.yeniden, () => { b.hata = ''; ciz(); kutu.focus(); gonder(b); }));
      return e;
    }

    const ogeler = new Map();
    function ciz() {
      const altta = alttaMi();
      const odakli = kok.getRootNode().activeElement;
      const satirlar = [
        ...son.mesajlar.map((x, i) => {
          const once = son.mesajlar[i - 1];
          const devam = !!once && once.from === x.from && once.name === x.name && x.at - once.at < OBEK_SURESI;
          return [x.id, JSON.stringify([x, devam]), () => mesajOgesi(x, devam)];
        }),
        ...bekleyenler.map((b, i) => {
          const once = i ? bekleyenler[i - 1] : son.mesajlar.at(-1);
          const devam = !!once && (i > 0 || once.from === 'visitor') && b.at - once.at < OBEK_SURESI;
          return [b.client_id, JSON.stringify([b, devam]), () => bekleyenOgesi(b, devam)];
        }),
      ];
      // Değişmeyen satıra dokunulmaz. Yoksa ekran okuyucu bütün mesajları yeniden okur.
      const kalan = new Set(satirlar.map(([id]) => id));
      for (const [id, eski] of ogeler) if (!kalan.has(id)) { eski.e.remove(); ogeler.delete(id); }
      satirlar.forEach(([id, iz, yap], sira) => {
        let kayit = ogeler.get(id);
        if (!kayit || kayit.iz !== iz) {
          const e = yap();
          kayit?.e.replaceWith(e);
          kayit = { iz, e };
          ogeler.set(id, kayit);
        }
        if (liste.children[sira] !== kayit.e) liste.insertBefore(kayit.e, liste.children[sira] || null);
      });

      const basladi = son.gorusmeVar || bekleyenler.length > 0;
      giris.hidden = basladi || son.bitti;
      altBaslik.hidden = !giris.hidden || son.bitti;
      panel.toggleAttribute('data-ilk', !giris.hidden);
      gunluk.hidden = !basladi && !son.mesajlar.length;
      const ulasti = son.gorusmeVar && son.mesajlar.length && !son.mesajlar.some((x) => x.from === 'agent');
      const durum = son.bitti ? m.bitti : ulasti ? m.ulasti : '';
      if (bilgi.textContent !== durum) bilgi.textContent = durum;
      bitis.hidden = !son.bitti;
      form.hidden = son.bitti;
      adSatiri.hidden = basladi;
      gizlilik.hidden = basladi;
      bitirme.hidden = !son.gorusmeVar;
      if (!son.gorusmeVar) soruyuGoster(false);
      if (son.kopuk) uyari.textContent = m.kopuk;
      else if (uyari.textContent === m.kopuk) uyari.textContent = '';
      if (altta && giris.hidden) altaKay(); // Karşılama yazısı hep baştan görünür.
      // Odaklı öğe gizlendiyse ya da kalktıysa odak sayfaya düşmez, panelde kalır.
      if (acik && odakli && (!odakli.isConnected || odakli.closest('[hidden]'))) (son.bitti ? yeniDugmesi : baslik).focus();
    }

    function yolla() {
      const text = kutu.value.trim();
      if (!text) {
        uyari.textContent = m.bos;
        kutu.focus();
        return;
      }
      uyari.textContent = '';
      const b = { text, name: ad.value.trim(), client_id: kimlik(), hata: '', at: Date.now() };
      bekleyenler.push(b);
      kutu.value = '';
      boyla();
      ciz();
      altaKay();
      kutu.focus({ preventScroll: true });
      gonder(b);
    }

    /**
     * Mesajlar sırayla gider. İlk mesaj görüşmeyi açar, sonraki mesaj onu bekler.
     * İlk mesajın yanıtı kaybolduysa görüşme açılmış olabilir. O mesaj önce aynı anahtarla yinelenir.
     */
    function gonder(b) {
      gonderimZinciri = gonderimZinciri.then(async () => {
        const sira = bekleyenler.indexOf(b);
        if (sira < 0) return;
        for (const giden of son.gorusmeVar ? [b] : bekleyenler.slice(0, sira + 1)) {
          giden.hata = '';
          ciz();
          try {
            await isler.gonder(giden);
            bekleyenler.splice(bekleyenler.indexOf(giden), 1);
          } catch (hata) {
            // Süresi geçen anahtar bir daha kabul edilmez.
            if (hata.kod === 'gone') giden.client_id = kimlik();
            b.hata = giden.hata = { 'too-many': m.hizli, full: m.dolu }[hata.kod] || m.gitmedi;
            break;
          }
        }
        ciz();
      });
    }

    // --- Görüşmeyi bitirme -----------------------------------------------------------------
    function soruyuGoster(gorunsun) {
      if (soru.hidden === !gorunsun) return;
      soru.hidden = !gorunsun;
      bitirDugmesi.hidden = gorunsun;
      if (gorunsun) evet.focus();
    }
    async function bitir() {
      // `disabled` kullanılmaz. O zaman odak panelden düşer.
      if (bitiyor) return;
      bitiyor = true;
      evet.setAttribute('aria-disabled', 'true');
      let odakBurada = false;
      try {
        await isler.bitir();
      } catch {
        uyari.textContent = m.bitmedi;
        odakBurada = soru.contains(kok.getRootNode().activeElement);
      } finally {
        bitiyor = false;
        evet.removeAttribute('aria-disabled');
        soruyuGoster(false);
        if (odakBurada) bitirDugmesi.focus();
      }
    }
    function yeniGorusme() {
      son = { gorusmeVar: false, mesajlar: [], kopuk: false, bitti: false };
      // Gönderilemeyen yazı kaybolmaz, yazma yerine döner.
      kutu.value = [...bekleyenler.map((b) => b.text), kutu.value].filter(Boolean).join('\n');
      bekleyenler.length = 0;
      ciz();
      boyla();
      kutu.focus();
    }

    // --- Ekrana yerleşme -------------------------------------------------------------------
    const dar = matchMedia(TAM_EKRAN);
    const eskiSayfa = { inert: false, tasmaX: '', tasmaY: '', bosluk: '', saydamlik: '', kayma: 0 };
    let sayfaKapali = false;
    let sayfaGizli = false;
    /** iPhone'da yazarken arkadaki sayfa gizlenir. Sitenin kendi değeri sonra geri gelir. */
    function sayfayiGizle(gizli) {
      if (gizli === sayfaGizli) return;
      sayfaGizli = gizli;
      if (gizli) eskiSayfa.saydamlik = document.body.style.opacity;
      document.body.style.opacity = gizli ? '0' : eskiSayfa.saydamlik;
    }
    /** Panel açıkken arkadaki sayfa kullanılamaz ve kaymaz. */
    function sayfayiAyarla() {
      const html = document.documentElement;
      const tamEkran = acik && dar.matches;
      if (acik !== sayfaKapali) {
        if (acik) {
          Object.assign(eskiSayfa, { inert: document.body.inert, tasmaX: html.style.overflowX, tasmaY: html.style.overflowY, bosluk: html.style.paddingRight, kayma: window.scrollY });
          // Kaydırma çubuğunun yeri kadar boşluk eklenir. Yoksa çubuk kalkınca sayfa yana kayar.
          // Site bu yeri `scrollbar-gutter` ile zaten ayırdıysa ek boşluk gerekmez.
          const bicim = getComputedStyle(html);
          const cubuk = (bicim.scrollbarGutter ?? 'auto') === 'auto' ? window.innerWidth - html.clientWidth : 0;
          if (cubuk > 0) html.style.paddingRight = `${parseFloat(bicim.paddingRight) + cubuk}px`;
          document.body.inert = true;
          html.style.overflow = 'hidden';
        } else {
          document.body.inert = eskiSayfa.inert;
          html.style.overflowX = eskiSayfa.tasmaX;
          html.style.overflowY = eskiSayfa.tasmaY;
          html.style.paddingRight = eskiSayfa.bosluk;
          // iOS yazı alanına odaklanırken arkadaki sayfayı kaydırır. Ziyaretçi kaldığı yere döner.
          window.scrollTo({ top: eskiSayfa.kayma, behavior: 'instant' });
        }
        sayfaKapali = acik;
      }
      if (!tamEkran) sayfayiGizle(false);
      // Ekran klavyesi açılınca panel, klavyenin üstünde kalan alana sığar.
      const gorunen = window.visualViewport?.scale === 1 ? window.visualViewport : null;
      const yaz = (ad, deger) => (deger == null ? panel.style.removeProperty(ad) : panel.style.setProperty(ad, `${deger}px`));
      yaz('--kd-yukseklik', tamEkran && gorunen ? gorunen.height : null);
      yaz('--kd-ust', acik && gorunen ? gorunen.offsetTop : null);
      yaz('--kd-klavye', acik && !tamEkran && gorunen ? Math.max(0, window.innerHeight - gorunen.height - gorunen.offsetTop) : null);
      // Yatay telefonda klavye açılınca başlık ve form birlikte sığmaz. O zaman panelin tamamı kayar.
      const sigmiyor = acik && gorunen && gorunen.height - (tamEkran ? 0 : KENAR_PAYI) < EN_AZ_YUKSEKLIK;
      if (!sigmiyor && 'sigmiyor' in panel.dataset) panel.scrollTop = 0;
      panel.toggleAttribute('data-sigmiyor', Boolean(sigmiyor));
      yaziyiGoster();
    }
    // Yazılan alan, klavyenin üstünde kalan bölümde görünür.
    function yaziyiGoster() {
      if (!('sigmiyor' in panel.dataset)) return;
      const satir = panel.getRootNode().activeElement?.closest?.('.alan-satiri');
      if (satir) panel.scrollTop += satir.getBoundingClientRect().bottom + 8 - panel.getBoundingClientRect().bottom;
    }
    // iPhone'da ekran klavyesi saydamdır. Yazarken arkada site görünmesin diye sayfa gizlenir.
    panel.addEventListener('focusin', (o) => {
      if (sayfaKapali && dar.matches && o.target.matches('input, textarea') && matchMedia('(pointer: coarse)').matches) sayfayiGizle(true);
      yaziyiGoster();
    });
    dar.addEventListener('change', sayfayiAyarla);
    window.visualViewport?.addEventListener('resize', sayfayiAyarla);
    window.visualViewport?.addEventListener('scroll', sayfayiAyarla);

    return {
      goster(yeni) {
        // Bitiş ekranı, ziyaretçi yeni görüşme başlatana kadar kalır.
        son = { ...yeni, bitti: yeni.bitti || (son.bitti && !yeni.gorusmeVar) };
        ciz();
      },
      ac() {
        acik = true;
        acilis = performance.now();
        panel.hidden = ortu.hidden = false;
        panel.inert = false;
        panel.getBoundingClientRect(); // Geçiş kapalı durumdan başlasın.
        panel.dataset.acik = ortu.dataset.acik = '';
        sayfayiAyarla();
        boyla();
        if (giris.hidden) altaKay();
        // Dokunmatik ekranda klavye kendiliğinden açılmaz. Ziyaretçi önce metni okur.
        (matchMedia('(pointer: coarse)').matches || form.hidden ? baslik : kutu).focus({ preventScroll: true });
      },
      kapat() {
        acik = false;
        delete panel.dataset.acik;
        delete ortu.dataset.acik;
        panel.inert = true;
        sayfayiAyarla();
        // Panel, kapanma hareketi bitince gizlenir. Hareket yoksa hemen gizlenir.
        Promise.allSettled([panel, ortu].flatMap((e) => e.getAnimations()).map((a) => a.finished)).then(() => { if (!acik) panel.hidden = ortu.hidden = true; });
      },
      kaldir() {
        acik = false;
        sayfayiAyarla();
        window.removeEventListener('keydown', kacis, true);
        dar.removeEventListener('change', sayfayiAyarla);
        window.visualViewport?.removeEventListener('resize', sayfayiAyarla);
        window.visualViewport?.removeEventListener('scroll', sayfayiAyarla);
        panel.remove();
        ortu.remove();
      },
    };
  }

  if (window.CronbiDestek) window.CronbiDestek.panelKur = panelKur;
})();
