/* Canlı destek paneli. Bu dosyayı kulakcik.js ilk açılışta yükler. Kendi başına çalışmaz. */
(() => {
  'use strict';
  const METIN = {
    tr: {
      baslik: 'Canlı destek', kapat: 'Kapat', karsilama: 'Merhaba. Sorunuzu yazın, ekibimiz size buradan yanıt verir.',
      kapaliSaat: 'Şu anda çalışma saatleri dışındayız. Mesajınızı yazabilirsiniz.',
      ad: 'Adınız (isteğe bağlı)', mesaj: 'Mesajınız', gonder: 'Gönder', gizlilikOnce: 'Ekibimiz yazdıklarınızı okur ve saklar.', gizlilik: 'Gizlilik metnini okuyun',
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
      ad: 'Your name (optional)', mesaj: 'Your message', gonder: 'Send', gizlilikOnce: 'Our team reads and stores what you write.', gizlilik: 'Read the privacy notice',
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
  // Başlık ve yazma yeri bu yüksekliğe birlikte sığar.
  const EN_AZ_YUKSEKLIK = 240;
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
  const kimlik = () => crypto.randomUUID?.() ?? [...crypto.getRandomValues(new Uint8Array(16))].map((b) => b.toString(16).padStart(2, '0')).join('');

  function panelKur({ kok, dil, ayar, isler }) {
    const m = METIN[dil];
    const sayi = (unit, deger) => new Intl.NumberFormat(dil, { style: 'unit', unit, maximumFractionDigits: 1 }).format(deger);
    const boyut = (bayt) => (bayt < 1e6 ? sayi('kilobyte', Math.max(1, Math.round(bayt / 1e3))) : sayi('megabyte', bayt / 1e6));
    const saat = new Intl.DateTimeFormat(dil, { hour: '2-digit', minute: '2-digit' });
    const bekleyenler = []; // Henüz sohbet sitesine ulaşmamış mesajlar
    let son = { gorusmeVar: false, mesajlar: [], kopuk: false, bitti: false };
    let acik = false;
    let gonderimZinciri = Promise.resolve();

    const baslik = oge('h2', { class: 'baslik', id: 'baslik', tabindex: '-1' }, m.baslik);
    const bitirDugmesi = dugme('cizgili', m.bitir, () => soruyuGoster(true));
    const kapatDugmesi = dugme('sade', m.kapat, isler.kapat);
    const evet = dugme('dolu', m.evet, bitir);
    const soru = oge('div', { class: 'soru', role: 'group', 'aria-label': m.bitir, hidden: true },
      oge('p', {}, m.soru), oge('div', { class: 'satir' }, evet, dugme('cizgili', m.vazgec, () => { soruyuGoster(false); bitirDugmesi.focus(); })));
    const bitirme = oge('div', { class: 'bitirme', hidden: true }, bitirDugmesi, soru);

    const giris = oge('div', { class: 'giris' },
      oge('p', {}, ayar.welcome || m.karsilama),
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
    const kutu = oge('textarea', { class: 'alan', id: 'mesaj', rows: '2', maxlength: String(ayar.max_text), dir: 'auto', 'aria-describedby': 'uyari' });
    const uyari = oge('p', { class: 'uyari', id: 'uyari', role: 'alert' });
    const gizlilik = oge('p', { class: 'gizlilik' }, `${m.gizlilikOnce} `,
      oge('a', { href: ayar.privacy_url, target: '_blank', rel: 'noopener noreferrer' }, m.gizlilik, oge('span', { class: 'gorunmez' }, ` ${m.yeniSekme}`)));
    const form = oge('form', { class: 'yaz', novalidate: true, onsubmit: (o) => { o.preventDefault(); yolla(); } },
      adSatiri,
      oge('div', { class: 'alan-satiri' }, oge('label', { for: 'mesaj' }, m.mesaj),
        oge('div', { class: 'satir yazma' }, kutu, oge('button', { type: 'submit', class: 'dugme dolu gonder' }, oge('span', { class: 'dugme-yazi' }, m.gonder)))),
      uyari, gizlilik);

    const panel = oge('section', { class: 'panel', role: 'dialog', 'aria-labelledby': 'baslik', hidden: true },
      oge('header', { class: 'ust' }, baslik, kapatDugmesi), govde, form);
    kok.append(panel);

    kutu.addEventListener('keydown', (o) => {
      // Dokunmatik klavyede Enter yeni satır açar. Orada gönder düğmesi kullanılır.
      if (o.key !== 'Enter' || o.shiftKey || o.isComposing || matchMedia('(pointer: coarse)').matches) return;
      o.preventDefault();
      form.requestSubmit();
    });
    kutu.addEventListener('input', () => { uyari.textContent = ''; });
    panel.addEventListener('keydown', (o) => {
      if (o.key !== 'Escape' || o.isComposing) return;
      o.stopPropagation();
      isler.kapat();
    });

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

    function mesajOgesi(mesaj) {
      const benim = mesaj.from === 'visitor';
      const { yazi, adresler } = randevuyuAyir(mesaj.parts);
      const metin = yazi.length > 0 && oge('p', { class: 'metin', dir: 'auto' }, ...yazi.map((p) => (p.href
        ? oge('a', { href: p.href, target: '_blank', rel: 'noopener noreferrer nofollow' }, p.text)
        : p.text)));
      const kim = oge('p', { class: 'kim' }, benim ? m.siz : mesaj.name || m.ekip, mesaj.at ? ` ${saat.format(mesaj.at)}` : '');
      return oge('li', { class: `mesaj ${benim ? 'benim' : 'ekibin'}` }, kim, mesaj.file ? dosyaOgesi(mesaj) : null, metin || null, ...adresler.map(randevuDugmesi));
    }

    function bekleyenOgesi(b) {
      const e = mesajOgesi({ from: 'visitor', parts: [{ text: b.text }] });
      e.append(oge('p', { class: 'kim' }, b.hata ? b.hata : m.gonderiliyor));
      if (b.hata) e.append(dugme('cizgili', m.yeniden, () => { b.hata = ''; ciz(); kutu.focus(); gonder(b); }));
      return e;
    }

    const ogeler = new Map();
    function ciz() {
      const altta = alttaMi();
      const odakli = kok.getRootNode().activeElement;
      const satirlar = [
        ...son.mesajlar.map((x) => [x.id, JSON.stringify(x), () => mesajOgesi(x)]),
        ...bekleyenler.map((b) => [b.client_id, JSON.stringify(b), () => bekleyenOgesi(b)]),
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
      if (altta) altaKay();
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
      const b = { text, name: ad.value.trim(), client_id: kimlik(), hata: '' };
      bekleyenler.push(b);
      kutu.value = '';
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
      evet.disabled = true;
      try {
        await isler.bitir();
      } catch {
        uyari.textContent = m.bitmedi;
      } finally {
        evet.disabled = false;
        soruyuGoster(false);
      }
    }
    function yeniGorusme() {
      son = { gorusmeVar: false, mesajlar: [], kopuk: false, bitti: false };
      // Gönderilemeyen yazı kaybolmaz, yazma yerine döner.
      kutu.value = [...bekleyenler.map((b) => b.text), kutu.value].filter(Boolean).join('\n');
      bekleyenler.length = 0;
      ciz();
      kutu.focus();
    }

    // --- Ekrana yerleşme -------------------------------------------------------------------
    const dar = matchMedia(TAM_EKRAN);
    const eskiBody = { inert: false, tasma: '', saydamlik: '', kayma: 0 };
    let sayfaKapali = false;
    function sayfayiAyarla() {
      const kapali = acik && dar.matches;
      panel.setAttribute('aria-modal', String(kapali));
      if (kapali !== sayfaKapali) {
        const html = document.documentElement;
        if (kapali) {
          Object.assign(eskiBody, { inert: document.body.inert, tasma: html.style.overflow, saydamlik: document.body.style.opacity, kayma: window.scrollY });
          document.body.inert = true;
          html.style.overflow = 'hidden';
        } else {
          document.body.inert = eskiBody.inert;
          html.style.overflow = eskiBody.tasma;
          document.body.style.opacity = eskiBody.saydamlik;
          // iOS yazı alanına odaklanırken arkadaki sayfayı kaydırır. Ziyaretçi kaldığı yere döner.
          window.scrollTo({ top: eskiBody.kayma, behavior: 'instant' });
        }
        sayfaKapali = kapali;
      }
      // Ekran klavyesi açılınca panel, klavyenin üstünde kalan alana sığar.
      const gorunen = window.visualViewport;
      if (kapali && gorunen && gorunen.scale === 1) {
        panel.style.setProperty('--kd-yukseklik', `${gorunen.height}px`);
        panel.style.setProperty('--kd-ust', `${gorunen.offsetTop}px`);
      } else {
        panel.style.removeProperty('--kd-yukseklik');
        panel.style.removeProperty('--kd-ust');
      }
      // Yatay telefonda klavye açılınca başlık ve form birlikte sığmaz. O zaman panelin tamamı kayar.
      const sigmiyor = kapali && gorunen?.scale === 1 && gorunen.height < EN_AZ_YUKSEKLIK;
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
      if (sayfaKapali && o.target.matches('input, textarea') && matchMedia('(pointer: coarse)').matches) document.body.style.opacity = '0';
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
        panel.hidden = false;
        panel.inert = false;
        panel.getBoundingClientRect(); // Geçiş kapalı durumdan başlasın.
        panel.dataset.acik = '';
        sayfayiAyarla();
        altaKay();
        // Dokunmatik ekranda klavye kendiliğinden açılmaz. Ziyaretçi önce metni okur.
        (matchMedia('(pointer: coarse)').matches || form.hidden ? baslik : kutu).focus({ preventScroll: true });
      },
      kapat() {
        acik = false;
        delete panel.dataset.acik;
        panel.inert = true;
        sayfayiAyarla();
        // Panel, kapanma hareketi bitince gizlenir. Hareket yoksa hemen gizlenir.
        Promise.allSettled(panel.getAnimations().map((a) => a.finished)).then(() => { if (!acik) panel.hidden = true; });
      },
      kaldir() {
        acik = false;
        sayfayiAyarla();
        dar.removeEventListener('change', sayfayiAyarla);
        window.visualViewport?.removeEventListener('resize', sayfayiAyarla);
        window.visualViewport?.removeEventListener('scroll', sayfayiAyarla);
        panel.remove();
      },
    };
  }

  if (window.CronbiDestek) window.CronbiDestek.panelKur = panelKur;
})();
