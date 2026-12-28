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

import { birakilanDosyalar, dosyaKuyruguKur, dosyaYukle, yapistirilanDosyalar } from './dosya.js';
import { dosyaGostericiKur } from './dosya-goster.js';
import { duzenlemeMetni, govdeyiKur } from './icerik.js';
import { acilirKur, silmeOnayiKur, tepkileriCiz, tepkileriOku, TEPKILER } from './mesaj-eylemleri.js';
import { iletiOzeti, mesajListesiKur, silinmisMi } from './mesaj-listesi.js';
import { HAZIR_DEGIL, gorunurYap, oge, simge } from './ortak.js';
import { kendiTakimlari, seslenmeKur } from './seslenme.js';
import { gonderileniCikar, taslakBosMu } from './taslak.js';
import { baglantilariKaydir, urunEtiketi, urunKaynagiKur, urunSecimiKur } from './urun-secimi.js';

export { guvenliIcerik } from './icerik.js';
export { saatYaz } from './ortak.js';

const GENIS_EKRAN = 720;
const MESAJ_YENILEME_MS = 5000;
const LISTE_YENILEME_MS = 15000;
const OLMAYAN_UC_SURESI_MS = 10 * 60 * 1000;
const OTURUM_BEKLEME_MS = 15 * 1000;
const TAKIM_BEKLEME_MS = 60 * 1000;
const KISI_YENILEME_MS = 60 * 1000;
const ISTEK_SURESI_MS = 12000;
const DOSYA_SURESI_MS = 120000;
const UYE_SURESI_MS = 5 * 60 * 1000;
const STILLER = ['sohbet-modulu.css', 'urun-secimi.css', 'dosya.css', 'mesaj-eylemleri.css'];
const ATAC = 'M20 11.5 12.2 19.3a5 5 0 0 1-7.1-7.1l8.2-8.2a3.3 3.3 0 0 1 4.7 4.7l-8.2 8.2a1.7 1.7 0 0 1-2.4-2.4l7.5-7.5';

export function sohbetModulunuBagla(kap, secenekler) {
  const taban = String(secenekler.sohbetAdresi || '').replace(/\/+$/, '');
  const modulAdresi = secenekler.modulAdresi || new URL('.', import.meta.url).href;
  const durum = { belirtec: null, kanallar: [], kisiler: new Map(), kisiBilgisi: new Map(), adlar: 0, ben: null, okunmamis: new Map(), yigin: [], bildirim: '', kapandi: false, gizli: false };
  const zamanlayicilar = new Set();
  const temizlikler = [];

  const TEMALAR = ['sistem', 'acik', 'koyu'];
  const temaSec = (tema) => (TEMALAR.includes(tema) ? tema : 'sistem');
  const kok = oge('section', {
    class: 'cronbi-sohbet', 'aria-label': 'Sohbet', 'data-duzen': 'dar', 'data-tema': temaSec(secenekler.tema),
  });
  for (const dosya of STILLER) {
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
    konusmayiBirak();
    kuyruklar.forEach(({ kuyruk }) => kuyruk.kapat());
    taslaklar.clear();
    gonderimler.clear();
    arama?.kaldir();
    kok.hidden = true;
    kok.replaceChildren();
    secenekler.gizle?.();
  };

  /** Aynı anda biten iki istek tek kod ister. Panelin backend'i kod sayısını sınırlar. */
  let acilanOturum = null;
  let oturumBekler = 0;
  /**
   * Oturumu açar. Sonuç 'acik', 'izinsiz' ya da 'ulasilamadi' olur.
   * Sunucuya ulaşılamadıysa kişinin izni kalkmış sayılmaz. Bir süre yeni kod istenmez.
   */
  function oturumAc() {
    if (oturumBekler > Date.now()) return Promise.resolve('ulasilamadi');
    acilanOturum ??= oturumIste().then((sonuc) => {
      oturumBekler = sonuc === 'ulasilamadi' ? Date.now() + OTURUM_BEKLEME_MS : 0;
      return sonuc;
    }).finally(() => { acilanOturum = null; });
    return acilanOturum;
  }

  const gecici = (kod) => kod === 429 || kod >= 500;
  /** Panelin `kodAl` işlevi yalnız ağ hatasında beklemeye izin verir. `null` ve öteki hatalar “izin yok” demektir. */
  const agHatasiMi = (hata) => ['TypeError', 'AbortError', 'TimeoutError'].includes(hata?.name) || gecici(hata?.durum ?? hata?.status);

  async function oturumIste() {
    let kod = null;
    try { kod = await secenekler.kodAl(); } catch (hata) { return agHatasiMi(hata) ? 'ulasilamadi' : 'izinsiz'; }
    if (!kod) return 'izinsiz';
    try {
      const yanit = await sureliIstek(`${taban}/api/method/cronbi_chat.sso.exchange.redeem_code`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ code: kod }),
      });
      if (!yanit.ok) return gecici(yanit.status) ? 'ulasilamadi' : 'izinsiz';
      const belirtec = (await yanit.json()).message?.access_token;
      if (!belirtec) return 'izinsiz';
      durum.belirtec = belirtec;
      return 'acik';
    } catch {
      return 'ulasilamadi';
    }
  }

  /** Oturumu biten istek yeniden denenebilir mi? İzin kalktıysa sohbet kapanır. Ulaşılamadıysa ekran olduğu gibi kalır. */
  async function oturumuYenile(belirtec) {
    // Bu sırada başka istek oturumu yenilemiş olabilir. O zaman yeni kod istenmez.
    if (durum.belirtec !== belirtec) return true;
    const sonuc = await oturumAc();
    if (sonuc === 'acik') return true;
    if (sonuc === 'ulasilamadi') throw Object.assign(new Error('oturum yenilenemedi'), { durum: 0, gitmedi: true });
    gizle();
    return false;
  }

  function sureliIstek(adres, { isaret, sure = ISTEK_SURESI_MS, ...ayar }) {
    const denetleyici = new AbortController();
    if (isaret?.aborted) denetleyici.abort();
    isaret?.addEventListener('abort', () => denetleyici.abort(), { once: true });
    let sureAsimi = false;
    const sayac = setTimeout(() => { sureAsimi = true; denetleyici.abort(); }, sure);
    return fetch(adres, { ...ayar, signal: denetleyici.signal, credentials: 'omit', cache: 'no-store' })
      .catch((hata) => { throw sureAsimi ? Object.assign(new Error('süre doldu'), { sureAsimi }) : hata; })
      .finally(() => clearTimeout(sayac));
  }

  /** Yanıt yolda kaybolduysa istek sunucuya ulaşmış olabilir. Oturumu açılamayan istek gitmemiştir. */
  const belirsizSonucMu = (hata) => !hata?.gitmedi && !hata?.ucYok && (hata?.sureAsimi || hata?.durum === undefined || [502, 503, 504].includes(hata.durum));

  const erisimYok = (hata) => [401, 403, 404].includes(hata?.durum);

  /**
   * Sunucu ile ekran aynı anda güncellenmez. Eski sunucuda olmayan uç burada durur ve bir süre yeniden sorulmaz.
   * Eski sunucu 417 döner ve yanıtta ucun adını yazar. Kaydı bulunmayan mesaj ya da dosya bundan ayrıdır.
   */
  const olmayanUclar = new Map();
  const ucYokHatasi = (yontem) => Object.assign(new Error(`${yontem} bu sunucuda yok`), { durum: 417, ucYok: true });
  async function ucYokMu(yontem, yanit) {
    if (!/^cronbi_chat\.(panel|teams)\./.test(yontem) || ![404, 417].includes(yanit.status)) return false;
    const govde = await yanit.text().catch(() => '');
    return yanit.status === 404 ? !govde.includes('DoesNotExistError') : govde.includes(yontem);
  }

  /**
   * Sohbet ucunu çağırır. Oturum bittiyse bir kez yeniden açar. Kişinin izni kalmadıysa
   * ekrandaki mesajlar silinir ve panele haber verilir. Sunucuya ulaşılamazsa ekran olduğu gibi kalır.
   */
  async function istekAt(yontem, govde, { yeniden = true, isaret, sure } = {}) {
    if (durum.gizli) throw new Error('sohbet kapalı');
    if (olmayanUclar.get(yontem) > Date.now()) throw ucYokHatasi(yontem);
    const belirtec = durum.belirtec;
    const ayar = { isaret, sure, headers: { Authorization: `Bearer ${belirtec}` } };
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
      if (await oturumuYenile(belirtec)) return istekAt(yontem, govde, { yeniden: false, isaret, sure });
    }
    if (await ucYokMu(yontem, yanit)) {
      olmayanUclar.set(yontem, Date.now() + OLMAYAN_UC_SURESI_MS);
      throw ucYokHatasi(yontem);
    }
    if (!yanit.ok) throw Object.assign(new Error(`istek ${yanit.status}`), { durum: yanit.status });
    return yanit;
  }

  async function cagir(yontem, govde, yeniden = true, isaret = undefined) {
    return (await (await istekAt(yontem, govde, { yeniden, isaret })).json()).message;
  }

  /**
   * Kanala bağlı bir şeyi okur. 403 iki anlama gelir: oturum bitti ya da kişi kanaldan çıkarıldı.
   * Kanal listesi ikisini ayırır ve oturumu gerekirse yeniler. Böylece açılmayan her dosya yeni kod istemez.
   */
  async function kanaldanOku(iste) {
    try {
      return await iste();
    } catch (hata) {
      if (![401, 403].includes(hata?.durum)) throw hata;
      await listeyiYenile();
      return iste();
    }
  }

  const dosyaOku = (mesaj, isaret) => kanaldanOku(async () => {
    const yanit = await istekAt('cronbi_chat.panel.files.read', { __get: { message: mesaj } }, { yeniden: false, isaret, sure: DOSYA_SURESI_MS });
    const blob = await yanit.blob();
    return blob.slice(0, blob.size, blob.type.split(';')[0].trim().toLowerCase());
  });

  /** Dosyayı gönderir. Süre sınırı yoktur. Oturum bittiyse bir kez yeniden açılır ve dosya yeniden gönderilir. */
  async function dosyaGonder(alanlar, ayar, yeniden = true) {
    if (durum.gizli || durum.kapandi) throw Object.assign(new Error('sohbet kapalı'), { iptal: true });
    const { belirtec } = durum;
    const adres = `${taban}/api/method/raven.api.upload_file.upload_file_with_message`;
    const yanit = await dosyaYukle({ adres, belirtec, alanlar, ...ayar });
    if (yanit.durum >= 200 && yanit.durum < 300) return;
    if ((yanit.durum === 401 || yanit.durum === 403) && yeniden) {
      if (await oturumuYenile(belirtec)) return dosyaGonder(alanlar, ayar, false);
    }
    throw Object.assign(new Error(`yükleme ${yanit.durum}`), { durum: yanit.durum, tur: yanit.govde?.exc_type });
  }

  /** Kişinin adı. Adı bilinmeyen kişinin e-posta adresi ekrana yazılmaz. */
  function adBul(kimlik) {
    if (!kimlik) return '';
    if (!durum.kisiBilgisi.has(kimlik)) kisileriTazele();
    return durum.kisiler.get(kimlik) || (String(kimlik).includes('@') ? 'Adı bilinmeyen kişi' : kimlik);
  }
  const kisiAdi = (m) => (m.is_bot_message ? m.bot : adBul(m.owner)) || '';

  let sonKisiIstegi = 0;
  let kisiIstegi = null;
  /** Kişi listesini alır. Liste gelmezse eldeki liste kalır. */
  function kisileriAl() {
    sonKisiIstegi = Date.now();
    kisiIstegi = cagir('raven.api.raven_users.get_list', undefined, false).catch(() => null).then((kisiler) => {
      if (!Array.isArray(kisiler) || !kisiler.length) return;
      durum.kisiBilgisi = new Map(kisiler.map((k) => [k.name, k]));
      durum.kisiler = new Map(kisiler.map((k) => [k.name, k.full_name || k.first_name]));
      durum.adlar += 1;
      uyeler.clear();
    });
    return kisiIstegi;
  }
  /** Listede olmayan kişi görülünce liste yeniden sorulur. En çok dakikada bir sorulur. */
  async function kisileriTazele() {
    if (!sonKisiIstegi || durum.kapandi || durum.gizli) return;
    if (Date.now() - sonKisiIstegi < KISI_YENILEME_MS) return kisiIstegi;
    const once = durum.adlar;
    await kisileriAl();
    if (durum.adlar !== once) konusma?.ciz();
  }

  /** Kişinin kendi kimliği. Alınamazsa kendi mesajının eylemleri görünmez ve sonra yeniden sorulur. */
  async function kendiniOgren() {
    if (durum.ben) return;
    const kisi = await cagir('raven.api.raven_users.get_current_raven_user', { __get: {} }, false).catch(() => null);
    durum.ben = typeof kisi?.name === 'string' ? kisi.name : null;
  }

  // Kanalın kişileri ve takımları yalnız gerekince sorulur.
  const uyeler = new Map();
  function uyeleriAl(kanal) {
    const kayit = uyeler.get(kanal);
    if (kayit && kayit.son > Date.now()) return kayit.sonuc;
    const sonuc = kanaldanOku(() => cagir('raven.api.raven_channel_member.get_channel_members', { __get: { channel_id: kanal } }, false))
      .then(async (liste) => {
        const kimlikler = Object.keys(liste || {});
        if (kimlikler.some((kimlik) => !durum.kisiBilgisi.has(kimlik))) await kisileriTazele();
        return kimlikler.filter((kimlik) => {
          const kisi = durum.kisiBilgisi.get(kimlik);
          return kisi && kimlik !== durum.ben && kisi.type !== 'Bot' && Number(kisi.enabled ?? 1) !== 0;
        }).map((kimlik) => ({ kimlik, ad: durum.kisiler.get(kimlik) }));
      });
    uyeler.set(kanal, { sonuc, son: Date.now() + UYE_SURESI_MS });
    sonuc.catch(() => uyeler.delete(kanal));
    return sonuc;
  }

  const takimlar = new Map();
  let takimUcuYok = false;
  const TAKIMSIZ = { teams: [], mine: [] };
  const takimBekler = new Map();
  /** Kanalın takımları. Uç yoksa liste boştur. İstek olmadıysa `olmadi` doğrudur ve bir dakika yeniden sorulmaz. Bu istek oturumu hiçbir zaman yenilemez. */
  function takimlariAl(kanal) {
    if (takimUcuYok) return Promise.resolve(TAKIMSIZ);
    if (takimBekler.get(kanal) > Date.now()) return Promise.resolve({ ...TAKIMSIZ, olmadi: true });
    if (!takimlar.has(kanal)) {
      takimlar.set(kanal, cagir('cronbi_chat.teams.of_channel', { channel: kanal }, false).then(
        (yanit) => {
          const teams = Array.isArray(yanit?.teams) ? yanit.teams.filter((t) => typeof t?.name === 'string') : [];
          return { teams, mine: kendiTakimlari(teams, Array.isArray(yanit?.mine) ? yanit.mine : []) };
        },
        (hata) => {
          if ([404, 417].includes(hata?.durum)) {
            takimUcuYok = true;
            return TAKIMSIZ;
          }
          takimlar.delete(kanal);
          takimBekler.set(kanal, Date.now() + TAKIM_BEKLEME_MS);
          return { ...TAKIMSIZ, olmadi: true };
        },
      ));
    }
    return takimlar.get(kanal);
  }

  // Mesaj yazarken “/” ile ürün arama. Kanalın bağlı olduğu sitede ürün yoksa liste açılmaz.
  const urunKaynagi = urunKaynagiKur((govde, isaret) => cagir('cronbi_chat.products.search.search', govde, true, isaret));
  let urunSecimi = null;
  let seslenme = null;
  // İmleç yazmadan da oynar. Liste imlecin yeni yerine göre açılır ya da kapanır.
  const imlecOynadi = () => { if (document.activeElement?.classList.contains('cs-kutu')) listeleriGuncelle(); };
  /** Önce kişi listesine bakılır. O açıksa ürün listesi açılmaz. */
  const listeleriGuncelle = () => {
    seslenme?.guncelle();
    urunSecimi?.guncelle();
  };
  document.addEventListener('selectionchange', imlecOynadi);
  temizlikler.push(() => document.removeEventListener('selectionchange', imlecOynadi));

  // --- Arama: dosyası yalnız kişi arama kutusuna girince iner ---------------------
  const girdi = oge('input', {
    type: 'search', class: 'cs-ara-kutu', 'aria-label': 'Mesajlarda ara', placeholder: 'Mesajlarda ara',
    maxlength: '100', autocomplete: 'off', spellcheck: 'false', enterkeyhint: 'search',
  });
  const temizle = oge('button', { type: 'button', class: 'cs-yazi-dugmesi', hidden: true, 'aria-label': 'Aramayı temizle' }, 'Temizle');
  const sonucYeri = oge('div', { class: 'cs-ara-yeri', hidden: true });
  const bildirimYeri = oge('div');
  const kanalYeri = oge('div', { class: 'cs-kanal-yeri' });
  listeBolmesi.append(
    oge('header', { class: 'cs-ust' }, oge('h2', { class: 'cs-baslik' }, 'Sohbet')),
    oge('div', { class: 'cs-ara', role: 'search' }, girdi, temizle),
    bildirimYeri, sonucYeri, kanalYeri);
  const aramaGorunumu = (acik) => {
    sonucYeri.hidden = !acik;
    kanalYeri.hidden = acik;
  };
  let arama = null;
  let aramaIniyor = false;
  async function aramayiHazirla() {
    if (arama || aramaIniyor) return;
    aramaIniyor = true;
    try {
      const { aramayiKur } = await import(new URL('arama.js', new URL(modulAdresi, location.href)).href);
      if (durum.kapandi || durum.gizli) return;
      sonucYeri.replaceChildren();
      arama = aramayiKur({
        girdi, temizle, yer: sonucYeri, kisiAdi, modulAdresi, gorunum: aramaGorunumu,
        ara: (text, isaret) => cagir('cronbi_chat.panel.messages.search', { text }, true, isaret),
        kanalAdi: (kimlik) => durum.kanallar.find((k) => k.name === kimlik)?.channel_name || 'Kanal',
        ac: sonucuAc,
        izinli: kanalIzinli,
      });
    } catch {
      sonucYeri.replaceChildren(oge('p', { class: 'cs-bos', role: 'status' }, 'Arama şu anda açılamıyor. Sayfayı yenileyip yeniden deneyin.'));
      aramaGorunumu(Boolean(girdi.value));
    } finally {
      aramaIniyor = false;
    }
  }
  girdi.addEventListener('focus', aramayiHazirla);
  girdi.addEventListener('input', aramayiHazirla);

  /** Bulunan mesajı kendi yerinde açar. Konu dizisindeki mesajda kanal altta kalır, “Geri” kanala döner. */
  function sonucuAc(sonuc) {
    const kanal = durum.kanallar.find((k) => k.name === sonuc.channel_id);
    const hedef = { kimlik: sonuc.channel_id, baslik: kanal?.channel_name || 'Kanal', ust: kanal?.workspace };
    if (!sonuc.thread) return konusmayiAc(hedef, false, sonuc.name);
    durum.yigin = [hedef];
    konusmayiAc({ kimlik: sonuc.thread, baslik: 'Konu dizisi', ust: hedef.baslik }, true, sonuc.name);
  }

  const kanalIzinli = (kimlik) => durum.kanallar.some((k) => k.name === kimlik);

  // --- Kanal listesi ---------------------------------------------------------
  const kanalSatiri = (kimlik) => listeBolmesi.querySelector(`[data-kanal="${CSS.escape(kimlik || '')}"]`);
  let cizilen = '';

  /** Kanalın gönderilemeyen mesajı ve dosyası. Dizideki hata da kanalın satırında yazar. */
  function satirHatalari(kanal) {
    const yazilar = [
      ...[...gonderimler.values()].filter((g) => g.ust === kanal).map((g) => g.hata?.satir),
      ...[...kuyruklar.values()].filter((k) => k.ust === kanal).map((k) => k.kuyruk.hataYazisi()),
    ];
    return [...new Set(yazilar.filter(Boolean))].map((yazi) => oge('span', { class: 'cs-satir-hata' }, yazi));
  }

  /** Kişi başka yerdeyken bir kanalda hata çıktı. Kişi hatayı bulunduğu ekranda okur. */
  function baskaYerdeSoyle(kanal, yazi) {
    if (durum.kapandi || durum.gizli || !kanalIzinli(kanal)) return;
    const kanalAdi = durum.kanallar.find((k) => k.name === kanal)?.channel_name;
    const cumle = `${kanalAdi || 'Başka bir'} kanalında ${yazi}`;
    if (konusma) konusma.uyar(cumle);
    else durum.bildirim = cumle;
    listeyiCiz();
  }

  function listeyiCiz() {
    const satirlar = durum.kanallar.map((kanal) => {
      const sayi = durum.okunmamis.get(kanal.name) || 0;
      return oge('li', {},
        oge('button', {
          type: 'button', class: 'cs-satir', 'data-kanal': kanal.name,
          'aria-current': durum.yigin[0]?.kimlik === kanal.name ? 'true' : false,
          onclick: () => kanaliAc(kanal),
        },
        oge('span', { class: 'cs-satir-metin' },
          oge('span', { class: 'cs-satir-ad' }, kanal.channel_name),
          oge('span', { class: 'cs-satir-alt' }, kanal.workspace || ''),
          ...satirHatalari(kanal.name)),
        sayi ? oge('span', { class: 'cs-rozet', 'aria-label': `${sayi} okunmamış mesaj` }, String(sayi)) : null));
    });
    // Liste yenilenince klavye odağı aynı kanalda kalır.
    const odak = kanalYeri.contains(document.activeElement) ? document.activeElement.dataset.kanal : null;
    kanalYeri.replaceChildren(durum.kanallar.length
      ? oge('ul', { class: 'cs-kanallar' }, ...satirlar)
      : oge('p', { class: 'cs-bos' }, 'Üyesi olduğunuz bir kanal yok.'));
    if (bildirimYeri.textContent !== durum.bildirim) {
      bildirimYeri.replaceChildren(...(durum.bildirim ? [oge('p', { class: 'cs-bos', role: 'status' }, durum.bildirim)] : []));
    }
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
    izinsizleriSil();
    const acik = durum.yigin[0]?.kimlik;
    if (acik && !durum.kanallar.some((k) => k.name === acik)) erisimiKapat();
  }

  /** Kişi açık kanaldan çıkarıldı. Kanalın mesajları ekrandan kalkar ve kişi nedenini okur. */
  function erisimiKapat() {
    const kapanan = durum.yigin[0]?.kimlik;
    durum.bildirim = 'Bu kanal artık size açık değil.';
    konusmayiKapat();
    izinsizleriSil(kapanan);
  }

  /** Açık konu dizisinin kök mesajı silindi. Yalnız dizi kapanır. Üst kanalın yazısı ve yüklemesi sürer. */
  function diziyiKapat() {
    const { hedef } = konusma;
    const odakVardi = mesajBolmesi.contains(document.activeElement);
    konusmayiAc(durum.yigin[0]);
    taslaklar.delete(hedef.kimlik);
    gonderimler.delete(hedef.kimlik);
    kuyruklar.get(hedef.kimlik)?.kuyruk.kapat();
    kuyruklar.delete(hedef.kimlik);
    listeyiCiz();
    konusma.uyar('Bu konu dizisi silinmiş.');
    if (odakVardi && !mesajBolmesi.contains(document.activeElement)) konusma.odakVer();
  }

  // --- Konuşma ----------------------------------------------------------------
  /**
   * Açık konuşma. `eski`, kişinin aramadan geldiği mesajdır. Doluysa ekranda o mesajın çevresi durur.
   * `sira` ve `uygulanan`, geç gelen eski yanıtın yeni listenin üstüne yazmasını önler.
   */
  let konusma = null;
  /** Kanalların dosya kuyrukları. Süren yükleme, kişi başka kanala geçince de kendi kanalına gider. */
  const kuyruklar = new Map();
  /** Kanalların yarım mesajları. Yalnız bellekte durur. Sayfa yenilenince silinir. */
  const taslaklar = new Map();
  /**
   * Kanalların süren ya da başarısız mesaj gönderimi: `{ ust, suruyor, hata }`. Kişi kanaldan çıkıp dönse de
   * aynı mesaj ikinci kez gitmez. `hata`, kişi başka yerdeyken çıkan ve henüz kanalda okunmayan hatadır.
   */
  const gonderimler = new Map();

  /** Kişinin artık göremediği kanalın yarım mesajı, dosyaları ve arama sonuçları silinir. */
  function izinsizleriSil(kapanan = null) {
    const izinli = (ust) => ust !== kapanan && kanalIzinli(ust);
    arama?.suz(izinli);
    for (const [kimlik, { ust }] of gonderimler) if (!izinli(ust)) gonderimler.delete(kimlik);
    for (const [kimlik, { ust }] of taslaklar) if (!izinli(ust)) taslaklar.delete(kimlik);
    for (const [kimlik, { ust, kuyruk }] of kuyruklar) {
      if (izinli(ust)) continue;
      kuyruklar.delete(kimlik);
      kuyruk.kapat();
    }
  }

  /** Açık kanala yeniden basınca konuşma yeniden kurulmaz. Kişi eski mesaja bakıyorsa son mesajlara döner. */
  function kanaliAc(kanal) {
    if (konusma && durum.yigin.length === 1 && durum.yigin[0].kimlik === kanal.name) {
      if (konusma.eski) konusma.sonaDon();
      return;
    }
    konusmayiAc({ kimlik: kanal.name, baslik: kanal.channel_name, ust: kanal.workspace });
  }

  /** Açık konuşmanın pencerelerini, menülerini ve inen dosyalarını bırakır. */
  function konusmayiBirak() {
    if (!konusma) return;
    const { hedef, ust, birakilacaklar } = konusma;
    const taslak = konusma.taslakAl();
    if (taslakBosMu(taslak)) taslaklar.delete(hedef.kimlik);
    else taslaklar.set(hedef.kimlik, { taslak, ust });
    konusma = null;
    urunSecimi?.kaldir();
    seslenme?.kaldir();
    urunSecimi = null;
    seslenme = null;
    birakilacaklar.forEach((is) => is());
    if (kuyruklar.get(hedef.kimlik)?.kuyruk.bosMu()) kuyruklar.delete(hedef.kimlik);
  }

  /** Mesajları yeniler. Art arda iki yenileme olmazsa kişi bunu okur. Yenileme düzelince yazı kalkar. */
  async function mesajlariYenile(asagiKaydir = false) {
    const k = konusma;
    if (!k) return;
    try {
      await mesajlariGetir(k, asagiKaydir);
      k.basarisiz = 0;
      k.agUyarisi(false);
    } catch (hata) {
      k.basarisiz += 1;
      if (k === konusma && k.basarisiz > 1) k.agUyarisi(true);
      throw hata;
    }
  }

  async function mesajlariGetir(k, asagiKaydir) {
    k.asagi ||= asagiKaydir;
    const sira = (k.sira += 1);
    const aranan = k.eski;
    const iste = () => cagir('raven.api.chat_stream.get_messages', {
      __get: { channel_id: k.hedef.kimlik, limit: '40', update_last_visit: 'false', ...(aranan ? { base_message: aranan } : {}) },
    }, false);
    let yanit;
    try {
      yanit = await iste();
    } catch (hata) {
      if (!erisimYok(hata)) throw hata;
      // Ya oturum bitti ya da kişi bu kanaldan çıkarıldı. Liste ikisini ayırır ve oturumu gerekirse yeniler.
      await listeyiYenile();
      if (k !== konusma) return;
      try {
        yanit = await iste();
      } catch (ikinci) {
        if (erisimYok(ikinci) && k === konusma) {
          // Liste az önce yenilendi. Kişi üst kanalı hâlâ görüyorsa yalnız konu dizisi yok olmuştur.
          if (durum.yigin.length > 1 && kanalIzinli(k.ust)) return diziyiKapat();
          erisimiKapat();
        }
        throw ikinci;
      }
    }
    if (k !== konusma || k.eski !== aranan || sira < k.uygulanan) return;
    k.uygulanan = sira;
    k.mesajlar = (yanit?.messages || []).filter((m) => m.message_type !== 'System').reverse();
    const ilkBakis = Boolean(aranan) && !k.bakildi;
    if (aranan) {
      const duruyor = k.mesajlar.some((m) => m.name === aranan);
      if (!duruyor && ilkBakis) k.uyar('Aradığınız mesaj bulunamadı. Mesaj silinmiş olabilir.');
      // Çevrede daha yeni mesaj yoksa ekranda zaten son mesajlar vardır.
      if (!duruyor || !yanit.has_new_messages) k.eski = null;
      if (!duruyor) k.asagi = true;
      k.bakildi = true;
    }
    k.eskiPencere = Boolean(k.eski);
    k.eskiSeridi.hidden = !k.eski;
    k.ciz(k.asagi);
    k.asagi = false;
    // Kişi bu arada yazmaya başladıysa odak kutuda kalır.
    if (ilkBakis) k.liste.ortala(aranan, !document.activeElement?.classList.contains('cs-kutu'));
    if (k.mesajlar.some((m) => String(m.text || '').includes('teamMention')) && !k.takimlarim) {
      k.takimlarim = [];
      takimlariAl(k.hedef.kimlik).then(({ mine, olmadi }) => {
        k.takimlarim = olmadi ? null : mine;
        if (k === konusma && mine.length) k.ciz();
      });
    }
  }

  function konusmayiAc(hedef, ustune = false, aranan = null) {
    const yeniYigin = ustune ? [...durum.yigin, hedef] : [hedef];
    konusmayiBirak();
    durum.yigin = yeniYigin;
    durum.bildirim = '';
    const ustKanal = durum.yigin[0].kimlik;
    const kutu = oge('textarea', { class: 'cs-kutu', rows: '1', 'aria-label': 'Mesaj', placeholder: 'Mesaj yazın', maxlength: '4000' });
    const gonderDugmesi = oge('button', { type: 'submit', class: 'cs-gonder' }, 'Gönder');
    const uyari = oge('p', { class: 'cs-uyari', role: 'status' });
    const duyuru = oge('p', { class: 'cs-gizli-yazi', role: 'status' });
    const seritYeri = oge('div', { class: 'cs-yanit-yeri' });
    const uyar = (yazi) => {
      uyari.textContent = yazi;
      delete uyari.dataset.ag;
      if (yazi) gorunurYap(uyari);
    };
    /** Bağlantı uyarısı başka uyarının üstüne yazılmaz ve yalnız kendisi kaldırılır. */
    const agUyarisi = (gorunsun) => {
      if (gorunsun && !uyari.textContent) {
        uyar('Mesajlar şu anda alınamıyor.');
        uyari.dataset.ag = 'evet';
        liste.yuklenemedi();
      } else if (!gorunsun && uyari.dataset.ag) uyar('');
    };

    // --- Yazı: ürünlerin ve kişilerin metindeki yeri. Adı bozulan işaret düşer, yazı düz metin olarak gider.
    let isaretler = [];
    let izlenenMetin = '';
    const isaretleriIzle = () => {
      isaretler = baglantilariKaydir(isaretler, izlenenMetin, kutu.value, kutu.selectionStart);
      izlenenMetin = kutu.value;
    };
    const metniDegistir = (bas, metin) => {
      kutu.setRangeText(metin, bas, kutu.selectionStart, 'end');
      isaretleriIzle();
    };
    const kutuyaYaz = (metin, yeniIsaretler = []) => {
      kutu.value = metin;
      izlenenMetin = metin;
      isaretler = yeniIsaretler;
      kutu.setSelectionRange(metin.length, metin.length);
    };
    const oku = () => (kutu.selectionStart === kutu.selectionEnd ? kutu.value.slice(0, kutu.selectionStart) : '');

    // --- Yanıt ve düzenleme kipleri. İkisi de kutunun üstünde bir şerit gösterir.
    let yanitlanan = null;
    let duzenlenen = null;
    /** Kaydetme sürerken düzenleme bırakılmaz. Kaydetme başarısız olursa kişinin yazısı elinde kalır. */
    const kaydediliyorMu = () => {
      const g = gonderimler.get(hedef.kimlik);
      return Boolean(duzenlenen && g?.suruyor && g.duzenleme);
    };
    const vazgeciAyarla = () => {
      const dugme = seritYeri.querySelector('.cs-duzenle-seridi .cs-vazgec');
      if (dugme) dugme.disabled = kaydediliyorMu();
    };
    const BEKLEYIN = 'Değişiklik kaydediliyor. Biraz bekleyin.';
    const seridiCiz = () => {
      gonderDugmesi.textContent = duzenlenen ? 'Kaydet' : 'Gönder';
      kutu.setAttribute('aria-label', duzenlenen ? 'Mesajı düzenleyin' : 'Mesaj');
      if (duzenlenen) kutu.setAttribute('aria-describedby', 'cs-duzenle-yazisi');
      else kutu.removeAttribute('aria-describedby');
      kuyruk.alan.dataset.kip = duzenlenen ? 'duzenleme' : 'yazma';
      ekleDugmesi.disabled = Boolean(duzenlenen);
      if (duzenlenen) {
        seritYeri.replaceChildren(oge('div', { class: 'cs-duzenle-seridi' },
          oge('p', { class: 'cs-duzenle-yazi', id: 'cs-duzenle-yazisi' }, 'Mesajı düzenliyorsunuz'),
          oge('button', { type: 'button', class: 'cs-vazgec', 'aria-label': 'Düzenlemekten vazgeç', onclick: () => duzenlemeyiBitir() }, 'Vazgeç')));
        vazgeciAyarla();
      } else if (yanitlanan) {
        seritYeri.replaceChildren(oge('div', { class: 'cs-yanit-seridi' },
          oge('span', { class: 'cs-yanit-metin' },
            oge('span', { class: 'cs-alinti-kim' }, `Yanıtlanan: ${yanitlanan.kim}`),
            oge('span', { class: 'cs-alinti-metin' }, yanitlanan.metin)),
          oge('button', { type: 'button', class: 'cs-vazgec', 'aria-label': 'Yanıttan vazgeç', onclick: () => { yanitiKapat(); kutu.focus(); } }, 'Vazgeç')));
      } else {
        seritYeri.replaceChildren();
      }
    };
    const taslakAl = () => ({ metin: kutu.value, isaretler, yanitlanan, duzenlenen });
    const taslagiKoy = (t) => {
      ({ yanitlanan, duzenlenen } = t);
      if (kutu.value !== t.metin) kutuyaYaz(t.metin, t.isaretler);
      isaretler = t.isaretler;
      seridiCiz();
    };
    const yanitiKapat = () => {
      yanitlanan = null;
      seridiCiz();
    };
    const yanitiBaslat = (m) => {
      if (kaydediliyorMu()) return uyar(BEKLEYIN);
      if (duzenlenen) duzenlemeyiBitir();
      yanitlanan = { kimlik: m.name, mesaj: m, kim: kisiAdi(m), metin: iletiOzeti(m) };
      seridiCiz();
      kutu.focus();
    };
    const duzenlemeyiBaslat = (m) => {
      if (kaydediliyorMu()) return uyar(BEKLEYIN);
      uyar('');
      const icerik = duzenlemeMetni(m.text);
      if (!icerik) return uyar('Bu mesajda özel biçim var. Mesajı sohbet sitesinde düzenleyin.');
      const taslak = duzenlenen?.taslak || taslakAl();
      taslagiKoy({ ...icerik, yanitlanan: null, duzenlenen: { kimlik: m.name, mesaj: m, ilkMetin: icerik.metin, taslak } });
      kutu.focus();
    };
    /** Düzenleme biter. Kişinin düzenlemeden önce yazdığı yarım mesaj ve seçtiği yanıt geri gelir. */
    const duzenlemeyiBitir = () => {
      if (kaydediliyorMu()) return;
      uyar('');
      taslagiKoy(duzenlenen.taslak);
      listeleriGuncelle();
      kutu.focus();
    };

    // --- Dosyalar
    let kuyruk = kuyruklar.get(hedef.kimlik)?.kuyruk;
    if (!kuyruk) {
      const acikMi = () => konusma?.hedef.kimlik === hedef.kimlik;
      kuyruk = dosyaKuyruguKur({
        kanal: hedef.kimlik,
        gonder: dosyaGonder,
        duyur: (yazi) => { if (acikMi()) konusma.duyur(yazi); },
        degisti: (gonderildi) => {
          if (!acikMi()) return;
          // Dosya arka planda biter. Kişi yukarıyı ya da eski mesajları okuyorsa yeri değişmez.
          if (gonderildi && !konusma.eski && konusma.liste.alttaMi()) konusma.sonaDon();
          else mesajlariYenile().catch(() => {});
        },
        uyar: (yazi) => { if (acikMi()) konusma.uyar(yazi); },
        hataDegisti: (yeni) => {
          if (yeni === 'yok' || acikMi()) return listeyiCiz();
          baskaYerdeSoyle(ustKanal, yeni === 'belirsiz' ? 'dosya gitmiş olabilir.' : 'dosya gönderilemedi.');
        },
        yaziyiGeriVer: (ek) => { if (acikMi()) konusma.yaziyiGeriAl(ek); },
        odakVer: () => { if (acikMi()) konusma.odakVer(); },
      });
      kuyruklar.set(hedef.kimlik, { kuyruk, ust: ustKanal });
    }
    const dosyaEkle = (dosyalar) => {
      if (duzenlenen || !dosyalar.length) return;
      uyar('');
      kuyruk.ekle(dosyalar);
    };
    const dosyaGirdisi = oge('input', {
      type: 'file', multiple: true, hidden: true, tabindex: '-1',
      onchange: () => {
        dosyaEkle([...dosyaGirdisi.files]);
        dosyaGirdisi.value = '';
      },
    });
    const ekleDugmesi = oge('button', { type: 'button', class: 'cs-ekle', 'aria-label': 'Dosya ekle', onclick: () => dosyaGirdisi.click() }, simge(ATAC));
    kutu.addEventListener('paste', (olay) => {
      const dosyalar = yapistirilanDosyalar(olay.clipboardData);
      if (!dosyalar.length || duzenlenen) return;
      olay.preventDefault();
      dosyaEkle(dosyalar);
    });
    const birakYazisi = oge('p', { class: 'cs-birak', 'aria-hidden': 'true' }, 'Dosyaları buraya bırakın');
    const dosyaMi = (olay) => [...(olay.dataTransfer?.types || [])].includes('Files');
    const surukle = {
      dragover(olay) {
        if (!dosyaMi(olay)) return;
        olay.preventDefault();
        olay.dataTransfer.dropEffect = duzenlenen ? 'none' : 'copy';
        if (!duzenlenen) mesajBolmesi.dataset.birak = 'evet';
      },
      dragleave(olay) {
        if (!mesajBolmesi.contains(olay.relatedTarget)) delete mesajBolmesi.dataset.birak;
      },
      drop(olay) {
        if (!dosyaMi(olay)) return;
        olay.preventDefault();
        delete mesajBolmesi.dataset.birak;
        const { dosyalar, klasorVar } = birakilanDosyalar(olay.dataTransfer);
        dosyaEkle(dosyalar);
        if (klasorVar && !duzenlenen) uyar('Klasör gönderilemez. Dosyaları tek tek seçin.');
      },
    };
    for (const [ad, is] of Object.entries(surukle)) mesajBolmesi.addEventListener(ad, is);

    // --- Gönderme
    /** Yanıt gelince yalnız gönderilen yazı temizlenir. Kişi başka kanala geçtiyse saklanan taslak düzelir. */
    const gonderildi = (an) => {
      if (konusma?.hedef.kimlik === hedef.kimlik) {
        konusma.gonderileniKaldir(an);
        return;
      }
      const kayit = taslaklar.get(hedef.kimlik);
      if (!kayit) return;
      kayit.taslak = gonderileniCikar(kayit.taslak, an);
      if (taslakBosMu(kayit.taslak)) taslaklar.delete(hedef.kimlik);
    };
    const metniGonder = async () => {
      const an = { metin: kutu.value, yanitlanan, duzenlenen: null };
      const govde = { channel_id: hedef.kimlik, text: govdeyiKur(kutu.value, isaretler).outerHTML };
      if (yanitlanan) Object.assign(govde, { is_reply: true, linked_message: yanitlanan.kimlik });
      await cagir('raven.api.raven_message.send_message', govde);
      gonderildi(an);
      if (konusma?.hedef.kimlik === hedef.kimlik) konusma.sonaDon();
    };
    const duzenlemeyiKaydet = async () => {
      const an = { metin: kutu.value, yanitlanan: null, duzenlenen: duzenlenen.kimlik };
      if (kutu.value !== duzenlenen.ilkMetin) {
        await cagir('cronbi_chat.panel.messages.edit', { message: duzenlenen.kimlik, text: govdeyiKur(kutu.value, isaretler).outerHTML });
      }
      gonderildi(an);
      mesajlariYenile().catch(() => {});
    };
    /** `yazi` konuşmada, `satir` kanal satırında, `uzakta` kişi başka yerdeyken görünür. */
    const gonderimHatasi = (neden, duzenleme) => {
      if (belirsizSonucMu(neden)) {
        return duzenleme
          ? { belirsiz: true, yazi: 'Değişiklik kaydedilmiş olabilir. Önce mesaja bakın.', satir: 'Değişiklik kaydedilmiş olabilir', uzakta: 'değişiklik kaydedilmiş olabilir.' }
          : { belirsiz: true, yazi: 'Mesaj gitmiş olabilir. Önce mesajlara bakın.', satir: 'Mesaj gitmiş olabilir', uzakta: 'mesaj gitmiş olabilir.' };
      }
      return duzenleme
        ? { yazi: neden?.ucYok ? HAZIR_DEGIL : 'Değişiklik kaydedilemedi. Yeniden deneyin.', satir: 'Değişiklik kaydedilemedi', uzakta: 'değişiklik kaydedilemedi.' }
        : { yazi: 'Mesaj gönderilemedi. Yeniden deneyin.', satir: 'Mesaj gönderilemedi', uzakta: 'mesaj gönderilemedi.' };
    };
    const form = oge('form', {
      class: 'cs-yaz',
      onsubmit: async (olay) => {
        olay.preventDefault();
        if (gonderimler.get(hedef.kimlik)?.suruyor) return;
        const yazi = kutu.value.trim();
        if (duzenlenen?.silindi) return uyar('Mesaj silinmiş. Değişiklik kaydedilemez. Yazınızı kopyalayın, sonra “Vazgeç” düğmesine basın.');
        if (duzenlenen && !yazi) return uyar('Mesaj boş kaydedilemez.');
        if (!duzenlenen && kuyruk.hazirVar()) {
          uyar('');
          // Yazı ilk dosyanın açıklaması olur.
          kuyruk.gonder({
            yazi: kutu.value, isaretler, html: yazi ? govdeyiKur(kutu.value, isaretler).outerHTML : '', yanit: yanitlanan?.kimlik, yanitlanan,
          });
          kutuyaYaz('');
          yanitiKapat();
          listeleriGuncelle();
          kutu.focus();
          return;
        }
        if (!yazi) return;
        const duzenleme = Boolean(duzenlenen);
        // Süren gönderim ekrana değil kanala bağlıdır. Konuşma yeniden kurulsa da düğme kapalı kalır.
        const gonderim = { ust: ustKanal, duzenleme, suruyor: true, hata: null };
        gonderimler.set(hedef.kimlik, gonderim);
        gonderDugmesi.disabled = true;
        vazgeciAyarla();
        uyar('');
        let hata = null;
        try {
          await (duzenleme ? duzenlemeyiKaydet() : metniGonder());
        } catch (neden) {
          hata = gonderimHatasi(neden, duzenleme);
        }
        // Kişi bu arada kanaldan çıkarıldıysa ya da sohbet kapandıysa söylenecek bir şey kalmaz.
        if (gonderimler.get(hedef.kimlik) !== gonderim) return;
        gonderimler.delete(hedef.kimlik);
        const ekranda = konusma?.hedef.kimlik === hedef.kimlik ? konusma : null;
        ekranda?.gonderimBitti();
        if (hata && ekranda) {
          if (hata.belirsiz) mesajlariYenile().catch(() => {});
          ekranda.uyar(hata.yazi);
        } else if (hata) {
          gonderimler.set(hedef.kimlik, { ust: ustKanal, suruyor: false, hata });
          baskaYerdeSoyle(ustKanal, hata.uzakta);
        }
      },
    }, dosyaGirdisi, ekleDugmesi, kutu, gonderDugmesi);
    // iPhone'da odak kutudan çıkarsa klavye kapanır, düğme yer değiştirir ve dokunuş boşa gider.
    gonderDugmesi.addEventListener('mousedown', (olay) => olay.preventDefault());
    kutu.addEventListener('keydown', (olay) => {
      if (olay.isComposing || olay.keyCode === 229) return;
      if (olay.key === 'Enter' && !olay.shiftKey) {
        olay.preventDefault();
        form.requestSubmit();
      } else if (olay.key === 'Escape' && duzenlenen) {
        olay.preventDefault();
        olay.stopPropagation();
        duzenlemeyiBitir();
      }
    });
    urunSecimi = urunSecimiKur({
      alan: kutu,
      yer: form,
      kanal: () => hedef.kimlik,
      kaynak: urunKaynagi,
      oku: () => (seslenme?.acikMi() ? '' : oku()),
      yaz: (bas, urun) => {
        const etiket = urunEtiketi(urun);
        metniDegistir(bas, `${etiket} `);
        isaretler.push({ bas, son: bas + etiket.length, link: urun.link });
      },
      komutYaz: metniDegistir,
    });
    seslenme = seslenmeKur({
      alan: kutu,
      yer: form,
      kaynak: async () => {
        const [kisiler, { teams }] = await Promise.all([uyeleriAl(ustKanal), takimlariAl(hedef.kimlik)]);
        return { kisiler, takimlar: teams };
      },
      oku,
      gecerli: (bas) => !isaretler.some((i) => i.bas <= bas && bas < i.son),
      acilinca: () => urunSecimi.kapat(),
      yaz: (bas, secilen) => {
        const yazi = `@${secilen.ad}`;
        metniDegistir(bas, `${yazi} `);
        // Takım düz yazıdır. Takımın etiketini sunucu koyar.
        if (!secilen.takim) isaretler.push({ bas, son: bas + yazi.length, kisi: secilen.kimlik, ad: secilen.ad });
      },
    });
    kutu.addEventListener('input', isaretleriIzle);
    kutu.addEventListener('input', listeleriGuncelle);

    // --- Mesajların eylemleri
    const benimMi = (m) => Boolean(durum.ben) && m.owner === durum.ben && !Number(m.is_bot_message);
    /** Geç gelen hata. Kişi bu kanaldaysa kısa cümleyi, başka yerdeyse kanalın adıyla yazılmış cümleyi okur. */
    const gecSoyle = (yazi, uzakta) => {
      if (konusma?.hedef.kimlik === hedef.kimlik) konusma.uyar(yazi);
      else baskaYerdeSoyle(ustKanal, uzakta);
    };
    const sonTepkiler = new Set();
    const tepkiVer = async (mesaj, tepki) => {
      // Çift basış aynı tepkiyi ekleyip hemen kaldırmasın.
      const anahtar = `${mesaj}|${tepki.anahtar}`;
      if (sonTepkiler.has(anahtar)) return;
      sonTepkiler.add(anahtar);
      uyar('');
      try {
        await cagir('raven.api.reactions.react', {
          message_id: mesaj, reaction: tepki.tepki, ...(tepki.ozel ? { is_custom: true, emoji_name: tepki.anahtar } : {}),
        });
        // Yeni durum alınamadıysa tepkinin eklendiği mi kaldırıldığı mı bilinmez. Yanlış bilgi duyurulmaz.
        const yenilendi = await mesajlariYenile().then(() => true, () => false);
        if (!yenilendi || konusma !== bu) return;
        const eklendi = tepkileriOku(mesajBul(mesaj)?.message_reactions).some((t) => t.anahtar === tepki.anahtar && t.kisiler.includes(durum.ben));
        duyuru.textContent = eklendi ? 'Tepki eklendi.' : 'Tepki kaldırıldı.';
      } catch (hata) {
        if (!belirsizSonucMu(hata)) return gecSoyle('Tepki kaydedilemedi. Yeniden deneyin.', 'tepki kaydedilemedi.');
        await mesajlariYenile().catch(() => {});
        gecSoyle('Tepki kaydedilmiş olabilir.', 'tepki kaydedilmiş olabilir.');
      } finally {
        sonTepkiler.delete(anahtar);
      }
    };
    const mesajBul = (kimlik) => konusma?.mesajlar.find((m) => m.name === kimlik);
    const tepkiMenusu = (m) => {
      const benimkiler = new Set(tepkileriOku(mesajBul(m.name)?.message_reactions).filter((t) => t.kisiler.includes(durum.ben)).map((t) => t.anahtar));
      acilir.ac({
        ad: 'Tepki seçin', mesaj: m.name, sinif: 'cs-tepki-menusu', dugme: () => liste.dugmeBul(m.name, 'tepki-ver'),
        satirlar: TEPKILER.map(([isaret, ad]) => ({
          yazi: isaret, ad, secili: benimkiler.has(isaret), is: () => tepkiVer(m.name, { anahtar: isaret, tepki: isaret }),
        })),
      });
    };
    const digerMenusu = (m) => {
      const guncel = () => mesajBul(m.name) || m;
      acilir.ac({
        ad: 'Mesaj işlemleri', mesaj: m.name, dugme: () => liste.dugmeBul(m.name, 'diger'),
        satirlar: [
          ...(m.message_type === 'Text' ? [{ yazi: 'Düzenle', is: () => duzenlemeyiBaslat(guncel()) }] : []),
          { yazi: 'Sil', is: () => silmeOnayi.ac({ kimlik: m.name, metin: iletiOzeti(guncel()), yanitVar: Boolean(Number(guncel().is_thread)) }) },
        ],
      });
    };
    const liste = mesajListesiKur({
      kisiAdi,
      kendi: () => ({ kimlik: durum.ben, takimlar: konusma?.takimlarim || [], adlar: durum.adlar }),
      dosyaCiz: (m) => gosterici.ciz(m),
      tepkiCiz: (m) => tepkileriCiz(tepkileriOku(m.message_reactions), { ben: durum.ben, adBul, tepkiVer: (t) => tepkiVer(m.name, t) }),
      eylemImzasi: (m) => [benimMi(m), m.message_type, m.is_thread],
      eylemCiz: (m) => oge('div', { class: 'cs-eylemler', 'aria-live': 'off' },
        oge('button', { type: 'button', class: 'cs-yanitla', 'data-odak': 'yanitla', onclick: () => yanitiBaslat(mesajBul(m.name) || m) }, 'Yanıtla'),
        oge('button', { type: 'button', class: 'cs-yazi-dugmesi', 'data-odak': 'tepki-ver', 'aria-haspopup': 'menu', 'aria-expanded': 'false', onclick: () => tepkiMenusu(m) }, 'Tepki ver'),
        benimMi(m)
          ? oge('button', { type: 'button', class: 'cs-yazi-dugmesi', 'data-odak': 'diger', 'aria-haspopup': 'menu', 'aria-expanded': 'false', onclick: () => digerMenusu(m) }, 'Diğer')
          : null,
        Number(m.is_thread)
          ? oge('button', {
            type: 'button', class: 'cs-dizi', 'data-odak': 'dizi',
            onclick: () => konusmayiAc({ kimlik: m.name, baslik: 'Konu dizisi', ust: durum.yigin[0]?.baslik || '' }, true),
          }, 'Yanıtları göster')
          : null),
    });
    const gosterici = dosyaGostericiKur({ oku: dosyaOku, kok, kaydirilan: liste.liste, uyar, odakla: (mesaj) => liste.odakla(mesaj, 'resim') });
    const silmeOnayi = silmeOnayiKur({
      kok,
      sil: (kimlik) => cagir('raven.api.raven_message.delete_messages', { message_ids: [kimlik] }),
      kapandi: (kimlik, silindi) => (silindi ? silindiyiSoyle(kimlik) : liste.odakla(kimlik, 'diger')),
      gecSonuc: (kimlik, silindi) => {
        if (!silindi) gecSoyle('Mesaj silinemedi. Yeniden deneyin.', 'mesaj silinemedi.');
        else if (konusma === bu) silindiyiSoyle(kimlik);
      },
    });
    const silindiyiSoyle = async (kimlik) => {
      const komsu = liste.komsu(kimlik);
      const icindeydi = liste.odakBurada(kimlik);
      await mesajlariYenile().catch(() => {});
      if (konusma !== bu) return;
      // Kişi bu arada yazmaya ya da başka düğmeye geçtiyse odağı alınmaz.
      // Silinen mesaj odaktaysa liste odağı geçici olarak kendine alır.
      const bos = [document.body, null, ...(icindeydi ? [liste.liste] : [])];
      if (bos.includes(document.activeElement) || liste.odakBurada(kimlik)) liste.odakla(komsu, 'yanitla');
      duyuru.textContent = 'Mesaj silindi.';
    };

    const eskiSeridi = oge('div', { class: 'cs-eski-serit', hidden: true },
      oge('p', { class: 'cs-duzenle-yazi', role: 'status' }, 'Eski mesajlara bakıyorsunuz'),
      oge('button', { type: 'button', class: 'cs-vazgec', onclick: () => { sonaDon(); liste.liste.focus({ preventScroll: true }); } }, 'Son mesajlara dön'));
    /** Son mesajlara döner ve listenin en altına iner. */
    const sonaDon = () => {
      if (konusma !== bu) return undefined;
      bu.eski = null;
      eskiSeridi.hidden = true;
      return mesajlariYenile(true).then(gorulduYaz).catch(() => agUyarisi(true));
    };
    /** Kişi son mesajları gördü. Eski mesaja bakarken okunmamış sayısı silinmez. */
    const gorulduYaz = async () => {
      if (konusma !== bu || bu.eski) return;
      await cagir('raven.api.raven_channel_member.track_visit', { channel_id: hedef.kimlik }).catch(() => {});
      durum.okunmamis.delete(hedef.kimlik);
    };

    const geri = oge('button', {
      type: 'button', class: 'cs-geri', 'aria-label': durum.yigin.length > 1 ? 'Geri, kanala dön' : 'Geri, kanallara dön',
      onclick: () => {
        // En çok iki kat vardır: kanal ve konu dizisi.
        if (durum.yigin.length > 1) konusmayiAc(durum.yigin[durum.yigin.length - 2]);
        else konusmayiKapat();
      },
    }, oge('span', { 'aria-hidden': 'true' }, '‹'), oge('span', { class: 'cs-geri-yazi' }, 'Geri'));
    mesajBolmesi.replaceChildren(
      oge('header', { class: 'cs-ust' }, geri,
        oge('div', { class: 'cs-ust-metin' },
          oge('h2', { class: 'cs-baslik' }, hedef.baslik),
          hedef.ust ? oge('p', { class: 'cs-alt-baslik' }, hedef.ust) : null)),
      liste.liste, eskiSeridi, uyari, seritYeri, kuyruk.alan, form, birakYazisi, duyuru);
    const acilir = acilirKur(mesajBolmesi, liste.liste);
    const saklanan = taslaklar.get(hedef.kimlik)?.taslak;
    if (saklanan) taslagiKoy(saklanan);
    else seridiCiz();

    const bilinen = new Map();
    if (duzenlenen) bilinen.set(duzenlenen.kimlik, duzenlenen.mesaj);
    const bu = {
      hedef, ust: ustKanal, liste, eskiSeridi, uyar, agUyarisi, sonaDon, taslakAl, taslagiKoy, basarisiz: 0, eski: aranan, eskiPencere: false, bakildi: false, asagi: false, sira: 0, uygulanan: 0, mesajlar: [], takimlarim: null,
      duyur: (yazi) => { duyuru.textContent = yazi; },
      odakVer: () => kutu.focus(),
      gonderimBitti() {
        gonderDugmesi.disabled = false;
        vazgeciAyarla();
        if (uyari.textContent === BEKLEYIN) uyar('');
        // Kişi bu arada başka düğmeye geçtiyse odağı geri alınmaz.
        if ([document.body, gonderDugmesi].includes(document.activeElement)) kutu.focus();
      },
      /** Giden yazı kutudan çıkar. Kişi yazmayı sürdürüyorsa imleci yazdığı yerde kalır. */
      gonderileniKaldir(an) {
        const eski = kutu.value, sondan = eski.length - kutu.selectionStart;
        taslagiKoy(gonderileniCikar(taslakAl(), an));
        const kalan = kutu.value;
        if (kalan && kalan !== eski && eski.endsWith(kalan) && document.activeElement === kutu) {
          const imlec = Math.max(0, kalan.length - sondan);
          kutu.setSelectionRange(imlec, imlec);
        }
        listeleriGuncelle();
      },
      /** Çıkarılan dosyanın açıklaması kutuya döner. Kutuda yazı varsa altına eklenir. */
      yaziyiGeriAl(ek) {
        const once = duzenlenen ? duzenlenen.taslak : taslakAl();
        const kaydir = once.metin ? once.metin.length + 1 : 0;
        const birlesik = {
          metin: once.metin ? `${once.metin}\n${ek.yazi}` : ek.yazi,
          isaretler: [...once.isaretler, ...ek.isaretler.map((i) => ({ ...i, bas: i.bas + kaydir, son: i.son + kaydir }))],
          yanitlanan: once.yanitlanan || ek.yanitlanan,
          duzenlenen: null,
        };
        if (duzenlenen) duzenlenen.taslak = birlesik;
        else taslagiKoy(birlesik);
      },
      ciz(asagi = false) {
        // İlk yanıt gelmeden hangi mesajın silindiği bilinmez.
        if (!bu.uygulanan) return;
        const { mesajlar } = bu;
        mesajlar.forEach((m) => bilinen.set(m.name, m));
        const silindiMi = (kimlik, kendisi = bilinen.get(kimlik)) => Boolean(kendisi) && silinmisMi(kendisi, mesajlar, bu.eskiPencere);
        liste.ciz(mesajlar, asagi);
        acilir.yenilendi();
        gosterici.denetle(silindiMi);
        if (silmeOnayi.acikMesaj() && !silmeOnayi.suruyorMu() && silindiMi(silmeOnayi.acikMesaj())) {
          silmeOnayi.kapat();
          uyar('Bu mesaj zaten silinmiş.');
        }
        if (duzenlenen && !duzenlenen.silindi && !gonderDugmesi.disabled && silindiMi(duzenlenen.kimlik)) {
          // Kip açık kalır. Yoksa düğme “Gönder” olur ve yazı kazara yeni mesaj olarak gider.
          duzenlenen.silindi = true;
          uyar('Düzenlediğiniz mesaj silinmiş. Yazınız kutuda duruyor.');
        }
        if (yanitlanan && !gonderDugmesi.disabled && silindiMi(yanitlanan.kimlik, yanitlanan.mesaj)) {
          const odakSeritte = seritYeri.contains(document.activeElement);
          yanitiKapat();
          if (odakSeritte) kutu.focus();
          uyar(`Yanıtladığınız mesaj silinmiş.${kutu.value ? ' Yazınız duruyor.' : ''}`);
        }
      },
      birakilacaklar: [
        () => acilir.kaldir(), () => silmeOnayi.kaldir(), () => gosterici.kapat(), () => liste.kaldir(),
        () => { for (const [ad, is] of Object.entries(surukle)) mesajBolmesi.removeEventListener(ad, is); },
        () => { delete mesajBolmesi.dataset.birak; },
      ],
    };
    konusma = bu;
    const gonderim = gonderimler.get(hedef.kimlik);
    gonderDugmesi.disabled = Boolean(gonderim?.suruyor);
    if (gonderim?.hata) {
      // Kişi hatayı artık kanalın içinde okuyor. Satırdaki yazı kalkar.
      gonderimler.delete(hedef.kimlik);
      uyar(gonderim.hata.yazi);
    }
    mesajBolmesi.hidden = false;
    kok.dataset.gorunum = 'konusma';
    listeyiCiz();
    kendiniOgren()
      .then(() => mesajlariYenile(!aranan))
      .then(gorulduYaz)
      .catch(() => { if (konusma === bu) agUyarisi(true); });
    if (kok.dataset.duzen === 'dar') geri.focus({ preventScroll: true });
  }

  function konusmayiKapat() {
    const kapanan = durum.yigin[0]?.kimlik;
    // Odak konuşmadaysa ya da hiçbir yerde değilse listeye geçer. Kişi başka yerdeyse odağı alınmaz.
    const odakTasinir = [document.body, null].includes(document.activeElement) || mesajBolmesi.contains(document.activeElement);
    konusmayiBirak();
    durum.yigin = [];
    mesajBolmesi.hidden = true;
    mesajBolmesi.replaceChildren();
    delete kok.dataset.gorunum;
    listeyiCiz();
    const donus = sonucYeri.hidden ? kanalSatiri(kapanan) : sonucYeri.querySelector('[data-son]');
    if (odakTasinir) (donus || girdi).focus({ preventScroll: true });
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
    if ((await oturumAc()) !== 'acik') return gizle();
    try {
      await Promise.all([kisileriAl(), listeyiYenile(), kendiniOgren()]);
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
      konusmayiBirak();
      kuyruklar.forEach(({ kuyruk }) => kuyruk.kapat());
      arama?.kaldir();
      Promise.resolve(genisKatman).then((katman) => katman?.kaldir());
      temizlikler.forEach((is) => is());
      kok.remove();
    },
  };
}
