/**
 * Dosya gönderme: seçilen dosyaların sırası, ilerlemesi, iptali ve hatası.
 *
 * Her kanalın ayrı bir kuyruğu vardır. Kişi başka kanala geçince süren yükleme kendi kanalına gider.
 * Tek istek tek dosya taşır. Dosyalar sırayla gider.
 */
import { boyutYaz, gorunurYap, oge, veriAdresi } from './ortak.js';

/** Sunucu 25 MB üstündeki isteği okumadan geri çevirir. İsteğin öteki alanları için küçük bir pay kalır. */
export const EN_BUYUK_DOSYA = 25 * 1024 * 1024 - 64 * 1024;
const COK_BUYUK = 'Dosya çok büyük. En çok 25 MB dosya gönderebilirsiniz.';
const ONIZLENEN_TURLER = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
const ONIZLEME_SINIRI = 5 * 1024 * 1024;

const HATALAR = {
  VirusFoundError: 'Bu dosyada virüs bulundu. Dosya gönderilmedi.',
  ScannerUnavailableError: 'Virüs taraması şu anda yapılamıyor. Dosya gönderilmedi. Biraz sonra yeniden deneyin.',
  MaxFileSizeReachedError: 'Dosya çok büyük. Dosya gönderilmedi.',
};

/** Aynı dosya yeniden gönderilince sonucu değişmeyen hatalar. */
const kesinMi = ({ durum, tur }) => durum === 413 || ['VirusFoundError', 'MaxFileSizeReachedError'].includes(tur);

const BELIRSIZ = 'Dosya gitmiş olabilir. Önce mesajlara bakın.';

/** Baytların tümü gittiyse ve yanıt yolda kaybolduysa dosya kaydedilmiş olabilir. */
export const belirsizMi = ({ durum, tur }, tumuGitti) => tumuGitti && [0, 502, 503, 504].includes(durum) && !Object.hasOwn(HATALAR, tur || '');

/** Sunucunun hatasını kişinin anlayacağı cümleye çevirir. */
export function yuklemeHatasi({ durum, tur } = {}) {
  if (Object.hasOwn(HATALAR, tur || '')) return HATALAR[tur];
  if (durum === 413) return HATALAR.MaxFileSizeReachedError;
  if (durum === 0) return 'Dosya gönderilemedi. İnternet bağlantınızı ve dosyanın boyutunu denetleyin.';
  return 'Dosya gönderilemedi. Sunucu bu dosyayı kabul etmedi. Yeniden deneyin ya da başka bir dosya seçin.';
}

/**
 * Dosyayı gönderir. `fetch` gönderimin ilerlemesini söylemez, bu yüzden XMLHttpRequest kullanılır.
 * `ilerleme(oran)` 0 ile 1 arasıdır. Baytların tümü gidince `gitti()` çağrılır.
 * Yanıt JSON değilse `govde` boştur. Ağ kesilirse `durum` 0 olur.
 */
export function dosyaYukle({ adres, belirtec, alanlar, ilerleme, gitti, isaret }) {
  return new Promise((tamam, olmadi) => {
    const iptal = () => Object.assign(new Error('yükleme durduruldu'), { iptal: true });
    if (isaret.aborted) return olmadi(iptal());
    const form = new FormData();
    for (const [ad, deger] of Object.entries(alanlar)) form.append(ad, deger);
    const istek = new XMLHttpRequest();
    const durdur = () => istek.abort();
    const bitir = () => {
      isaret.removeEventListener('abort', durdur);
      let govde = null;
      try { govde = JSON.parse(istek.responseText); } catch { /* 413 yanıtı HTML olabilir. */ }
      tamam({ durum: istek.status, govde });
    };
    istek.open('POST', adres);
    istek.setRequestHeader('Authorization', `Bearer ${belirtec}`);
    istek.setRequestHeader('Accept', 'application/json');
    istek.upload.addEventListener('progress', (olay) => { if (olay.lengthComputable) ilerleme(olay.loaded / olay.total); });
    istek.upload.addEventListener('load', () => gitti());
    istek.addEventListener('load', bitir);
    istek.addEventListener('error', bitir);
    istek.addEventListener('abort', () => olmadi(iptal()));
    isaret.addEventListener('abort', durdur, { once: true });
    istek.send(form);
  });
}

/**
 * Bir kanalın dosya kuyruğu. `alan` yazma kutusunun üstünde durur.
 *
 * `gonder(alanlar, ayar)`  bir dosyayı gönderir. Hatada `{ durum, tur }` taşıyan hata fırlatır.
 * `duyur(yazi)`            ekran okuyucuya kısa bilgi verir
 * `uyar(yazi)`             herkesin gördüğü uyarıyı yazar
 * `hataDegisti(yeni)`      hatalı dosya sayısı değişti. `yeni`: 'yok', 'hata' ya da 'belirsiz'
 * `degisti(gonderildi)`    mesaj listesinin yenilenmesi gerekir
 * `yaziyiGeriVer(taslak)`  çıkarılan dosyayla birlikte gidecek yazı kutuya döner
 * `odakVer()`              kuyrukta odaklanacak düğme kalmadı
 */
export function dosyaKuyruguKur({ kanal, gonder, duyur, uyar, hataDegisti, degisti, yaziyiGeriVer, odakVer }) {
  const liste = oge('ul', { class: 'cs-dosyalar', 'aria-label': 'Eklenen dosyalar' });
  const sayi = oge('p', { class: 'cs-dosya-sayisi', hidden: true });
  const alan = oge('div', { class: 'cs-dosya-alani', hidden: true }, sayi, liste);
  let dosyalar = [];
  let calisiyor = false;
  let kapandi = false;

  let hataliSayisi = 0;
  const hatalilar = () => dosyalar.filter((d) => d.durum === 'hata');
  /** Liste kısadır ve kayar. Kaç dosya olduğunu ve kaçının gitmediğini üstteki satır söyler. */
  function say(yeni = 'hata') {
    const hatali = hatalilar().length;
    alan.hidden = !dosyalar.length;
    sayi.hidden = dosyalar.length < 2;
    sayi.textContent = `${dosyalar.length} dosya${hatali ? `, ${hatali} hatalı` : ''}`;
    if (hatali === hataliSayisi) return;
    const artti = hatali > hataliSayisi;
    hataliSayisi = hatali;
    hataDegisti(artti ? yeni : 'yok');
  }

  function ciz(d) {
    const boyut = boyutYaz(d.dosya.size);
    const yuzde = Math.floor(d.oran * 100);
    d.durumYazisi.textContent = {
      hazir: boyut,
      sirada: [boyut, 'Sırada bekliyor.'].filter(Boolean).join('. '),
      gidiyor: `Gönderiliyor: %${yuzde}`,
      denetleniyor: 'Dosya denetleniyor ve kaydediliyor.',
      hata: d.hata + (d.ek?.yazi ? (d.kesin ? ' Dosyayı çıkarınca yazınız kutuya döner.' : ' Yazınız dosyayla birlikte bekliyor.') : ''),
    }[d.durum];
    d.satir.dataset.durum = d.durum;
    const suruyor = d.durum === 'gidiyor' || d.durum === 'denetleniyor';
    d.cubuk.hidden = !suruyor;
    d.cubuk.style.setProperty('--cs-oran', d.oran);
    if (d.durum === 'gidiyor') d.cubuk.setAttribute('aria-valuenow', String(yuzde));
    else d.cubuk.removeAttribute('aria-valuenow');
    d.yeniden.hidden = d.durum !== 'hata' || d.kesin;
    const ad = suruyor || d.durum === 'sirada' ? 'İptal' : 'Çıkar';
    d.kaldir.textContent = ad;
    d.kaldir.setAttribute('aria-label', ad === 'İptal' ? `İptal: ${d.dosya.name} gönderilmesin` : `Çıkar: ${d.dosya.name}`);
  }

  function dusur(d) {
    const odakta = d.satir.contains(document.activeElement);
    const yer = dosyalar.indexOf(d);
    dosyalar = dosyalar.filter((x) => x !== d);
    d.satir.remove();
    say();
    if (!odakta) return;
    const komsu = dosyalar[yer] || dosyalar[yer - 1];
    if (komsu) komsu.kaldir.focus();
    else odakVer();
  }

  function kaldir(d) {
    const gitmisOlabilir = d.durum === 'denetleniyor';
    d.denetleyici?.abort();
    dusur(d);
    if (d.ek?.yazi) yaziyiGeriVer(d.ek);
    if (gitmisOlabilir) {
      uyar(`${d.dosya.name} durduruldu. Dosya gitmiş olabilir. Mesajlara bakın.`);
      degisti(false);
    } else {
      duyur(`${d.dosya.name} çıkarıldı.`);
    }
  }

  function ekle(yeniler) {
    for (const dosya of yeniler) {
      const d = { dosya, durum: 'hazir', oran: 0, hata: '', kesin: false, ek: null, denetleyici: null };
      d.durumYazisi = oge('span', { class: 'cs-dosya-durum' });
      d.cubuk = oge('span', { class: 'cs-cubuk', role: 'progressbar', 'aria-label': `${dosya.name} gönderiliyor`, 'aria-valuemin': '0', 'aria-valuemax': '100', hidden: true });
      d.yeniden = oge('button', {
        type: 'button', class: 'cs-yazi-dugmesi', 'aria-label': `Yeniden dene: ${dosya.name}`, hidden: true,
        onclick: () => { d.durum = 'sirada'; ciz(d); say(); d.kaldir.focus(); calis(); },
      }, 'Yeniden dene');
      d.kaldir = oge('button', { type: 'button', class: 'cs-yazi-dugmesi', onclick: () => kaldir(d) });
      d.satir = oge('li', { class: 'cs-dosya-satiri' },
        oge('span', { class: 'cs-dosya-metin' }, oge('span', { class: 'cs-dosya-ad' }, dosya.name), d.durumYazisi, d.cubuk),
        oge('span', { class: 'cs-dosya-dugmeler' }, d.yeniden, d.kaldir));
      if (ONIZLENEN_TURLER.includes(dosya.type) && dosya.size <= ONIZLEME_SINIRI) {
        veriAdresi(dosya).then((adres) => {
          const resim = oge('img', { class: 'cs-dosya-resim', alt: '', src: adres });
          resim.addEventListener('error', () => resim.remove());
          d.satir.prepend(resim);
        }, () => {});
      }
      if (dosya.size > EN_BUYUK_DOSYA) Object.assign(d, { durum: 'hata', hata: COK_BUYUK, kesin: true });
      ciz(d);
      dosyalar.push(d);
      liste.append(d.satir);
    }
    say();
    if (!yeniler.length) return;
    gorunurYap(dosyalar.at(-1).satir);
    const buyukler = yeniler.filter((dosya) => dosya.size > EN_BUYUK_DOSYA);
    duyur(buyukler.length ? `${buyukler[0].name}: ${COK_BUYUK}` : `${yeniler.length} dosya eklendi. Göndermek için “Gönder” düğmesine basın.`);
  }

  async function calis() {
    if (calisiyor) return;
    calisiyor = true;
    for (let d = siradaki(); d && !kapandi; d = siradaki()) await birini(d);
    calisiyor = false;
  }
  const siradaki = () => dosyalar.find((d) => d.durum === 'sirada');

  async function birini(d) {
    d.denetleyici = new AbortController();
    Object.assign(d, { durum: 'gidiyor', oran: 0, hata: '' });
    ciz(d);
    gorunurYap(d.satir);
    // Dosya herkese açık kaydedilmez. Bunu `is_private` alanı sağlar.
    const alanlar = { channelID: kanal, is_private: '1', folder: 'Home', compressImages: '0' };
    if (d.ek?.html) alanlar.caption = d.ek.html;
    if (d.ek?.yanit) Object.assign(alanlar, { is_reply: '1', linked_message: d.ek.yanit });
    try {
      await gonder({ ...alanlar, file: d.dosya }, {
        isaret: d.denetleyici.signal,
        ilerleme: (oran) => { Object.assign(d, { oran, durum: 'gidiyor' }); ciz(d); },
        gitti: () => {
          d.durum = 'denetleniyor';
          ciz(d);
          gorunurYap(d.satir);
          duyur(`${d.dosya.name}: dosya denetleniyor ve kaydediliyor.`);
        },
      });
      if (kapandi) return;
      dusur(d);
      duyur(`${d.dosya.name} gönderildi.`);
      degisti(true);
    } catch (hata) {
      if (hata?.iptal || kapandi || !dosyalar.includes(d)) return;
      const neden = { durum: hata?.durum ?? 0, tur: hata?.tur };
      const belirsiz = !hata?.gitmedi && belirsizMi(neden, d.durum === 'denetleniyor');
      Object.assign(d, { durum: 'hata', hata: belirsiz ? BELIRSIZ : yuklemeHatasi(neden), kesin: kesinMi(neden), belirsiz });
      ciz(d);
      say(belirsiz ? 'belirsiz' : 'hata');
      gorunurYap(d.satir);
      duyur(`${d.dosya.name}: ${d.hata}`);
      // Yanıt yolda kaybolmuş olabilir. Dosya gittiyse kişi onu mesajlarda görür.
      degisti(false);
    }
  }

  return {
    alan,
    ekle,
    /** Kanal satırındaki kısa yazı. Hatalı dosya yoksa boştur. */
    hataYazisi: () => (!hatalilar().length ? '' : hatalilar().every((d) => d.belirsiz) ? 'Dosya gitmiş olabilir' : 'Dosya gönderilemedi'),
    hazirVar: () => dosyalar.some((d) => d.durum === 'hazir'),
    /** Hazır dosyaları sıraya koyar. Yazı ve yanıt ilk dosyayla gider. */
    gonder(ek) {
      dosyalar.filter((d) => d.durum === 'hazir').forEach((d, i) => {
        d.durum = 'sirada';
        if (!i) d.ek = ek;
        ciz(d);
      });
      calis();
    },
    bosMu: () => !dosyalar.length,
    kapat() {
      kapandi = true;
      dosyalar.forEach((d) => d.denetleyici?.abort());
      dosyalar = [];
      alan.remove();
    },
  };
}

/** Yapıştırılan dosyalar. Tablodan ya da belgeden kopyalanan yazının yanında gelen resim alınmaz. */
export function yapistirilanDosyalar(pano) {
  const turler = [...(pano?.types || [])];
  if (turler.includes('text/plain') && turler.includes('text/html')) return [];
  return [...(pano?.files || [])];
}

/** Bırakılan dosyalar. Klasör gönderilemez, bu yüzden ayrılır. */
export function birakilanDosyalar(tasinan) {
  const ogeler = [...(tasinan?.items || [])].filter((o) => o.kind === 'file');
  if (!ogeler.length) return { dosyalar: [...(tasinan?.files || [])], klasorVar: false };
  const klasorMu = (o) => o.webkitGetAsEntry?.()?.isDirectory === true;
  return {
    dosyalar: ogeler.filter((o) => !klasorMu(o)).map((o) => o.getAsFile()).filter(Boolean),
    klasorVar: ogeler.some(klasorMu),
  };
}
