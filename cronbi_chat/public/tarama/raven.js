/**
 * Dosya yüklenirken virüs taramasının durumunu dosya kutusunda gösterir.
 *
 * Taramayı sunucu yapar. Bu dosya yalnız olanı gösterir:
 * - Dosyanın tamamı gidince sunucu taramaya başlar. Kutuda “Virüs taraması yapılıyor” yazar.
 * - Sonucu sunucu yanıtın başlığında söyler. Başlık yoksa kutuda hiçbir sonuç yazmaz.
 *
 * Kutu Raven'indir. Bu yüzden kutuya öğe eklenmez, yalnız bir işaret konur. Yazıyı stil dosyası gösterir.
 */
const surum = new URL(import.meta.url).search;
const BASLIK = 'X-Cronbi-Chat-Scan';
const UC = /\/api\/method\/(upload_file|raven\.api\.upload_file\.\w+)(\?|$)/;
const SATIR = 'form h4 + p'; // Raven'in dosya kutusunda ad h4, boyut p içindedir
const EN_AZ_MS = 700; // çok hızlı taramada yazı yanıp sönmesin
const HABER_MS = 10000;
const SONUC = { clean: 'temiz', virus: 'virus', unavailable: 'yok' };
const dil = window.frappe?.boot?.lang || document.documentElement.lang || navigator.language || 'tr';
const YAZI = dil.startsWith('en') ? {
  suruyor: 'Scanning for viruses', temiz: 'No virus found',
  virus: 'Virus found, file not saved', yok: 'Virus scan failed',
} : {
  suruyor: 'Virüs taraması yapılıyor', temiz: 'Virüs bulunmadı',
  virus: 'Virüs bulundu, dosya kaydedilmedi', yok: 'Virüs taraması yapılamadı',
};

const dosyalar = []; // { ad, durum, suruyor, satir }
const duyuru = document.createElement('div');
duyuru.className = 'ct-duyuru';
duyuru.setAttribute('role', 'status');
const stil = document.createElement('link');
stil.rel = 'stylesheet';
stil.href = new URL(`./tarama.css${surum}`, import.meta.url).href;

/**
 * Her dosyayı kendi kutusuna bağlar ve işareti koyar.
 *
 * Raven kutuların sırasını yükleme bitince değiştirir, ama kutunun öğesi aynı kalır. Bu yüzden
 * dosya, kutusunu ilk gördüğünde o öğeye bağlanır. Aynı adlı iki dosyanın sonucu böylece karışmaz.
 */
function goster() {
  const bos = [...document.querySelectorAll(SATIR)].filter((satir) => yukleniyor(satir) && !dosyalar.some((d) => d.satir === satir));
  for (const dosya of [...dosyalar]) {
    if (!dosya.satir && dosya.suruyor) {
      // Sayılar eşitse sıra da aynıdır. Eşit değilse kutunun kime ait olduğu belli değildir.
      const kutular = bos.filter((satir) => adi(satir) === dosya.ad);
      const bekleyen = dosyalar.filter((d) => d.ad === dosya.ad && d.suruyor && !d.satir);
      if (kutular.length === bekleyen.length) {
        [dosya.satir] = kutular;
        bos.splice(bos.indexOf(dosya.satir), 1);
      }
    }
    // Kutusu kapanan dosya başka kutuya bağlanmaz. Sonuç göstermemek, yanlış sonuç göstermekten iyidir.
    const kapandi = dosya.satir ? !dosya.satir.isConnected || adi(dosya.satir) !== dosya.ad : !dosya.suruyor;
    if (kapandi) {
      if (dosya.satir) isaretle(dosya.satir, '');
      dosyalar.splice(dosyalar.indexOf(dosya), 1);
    } else if (dosya.satir) isaretle(dosya.satir, dosya.durum);
  }
  if (!dosyalar.length) gozcu.disconnect();
}
const adi = (satir) => satir.previousElementSibling.textContent.trim();
/** Yüklemesi biten kutuda düğme vardır, yüklenen kutuda yoktur. */
const yukleniyor = (satir) => !satir.parentElement.parentElement.querySelector('button');
function isaretle(satir, durum) {
  const kutu = satir.parentElement;
  if ((kutu.dataset.ctTarama || '') === durum) return;
  if (durum) {
    kutu.dataset.ctTarama = durum;
    satir.dataset.ctYazi = YAZI[durum];
  } else {
    delete kutu.dataset.ctTarama;
    delete satir.dataset.ctYazi;
  }
}
const gozcu = new MutationObserver(goster);

function durumYaz(dosya, durum) {
  dosya.durum = durum;
  if (durum) {
    // Her haber ayrı satırdır. Birlikte biten iki dosyanın haberi birbirini silmez.
    const haber = document.createElement('p');
    haber.textContent = `${dosya.ad}: ${YAZI[durum]}`;
    duyuru.append(haber);
    setTimeout(() => haber.remove(), HABER_MS);
  }
  goster();
}

function izle(istek, govde) {
  const gonderilen = govde.get('file');
  if (!gonderilen?.name) return;
  // Büyük dosya parça parça gider. Tarama son parçadan sonra başlar.
  const parca = Number(govde.get('chunk_index') ?? 0), toplam = Number(govde.get('total_chunk_count') ?? 1);
  if (parca < toplam - 1) return;
  const dosya = { ad: gonderilen.name, durum: '', suruyor: true, satir: null };
  let basladi = 0;
  dosyalar.push(dosya);
  gozcu.observe(document.body, { childList: true, subtree: true });
  goster();
  istek.upload.addEventListener('load', () => {
    basladi = performance.now();
    durumYaz(dosya, 'suruyor');
  });
  istek.addEventListener('loadend', () => {
    dosya.suruyor = false;
    const sonuc = SONUC[istek.getResponseHeader(BASLIK)] || '';
    const bekle = basladi && sonuc ? Math.max(0, EN_AZ_MS - (performance.now() - basladi)) : 0;
    setTimeout(() => durumYaz(dosya, sonuc), bekle);
  });
}

if (!window.cronbiTarama) {
  window.cronbiTarama = true;
  document.head.append(stil);
  document.body.append(duyuru);
  const { open, send } = XMLHttpRequest.prototype;
  const adresler = new WeakMap();
  XMLHttpRequest.prototype.open = function ac(yontem, adres, ...kalan) {
    adresler.set(this, String(adres));
    return open.call(this, yontem, adres, ...kalan);
  };
  XMLHttpRequest.prototype.send = function gonder(govde) {
    try {
      if (govde instanceof FormData && UC.test(adresler.get(this) || '')) izle(this, govde);
    } catch { /* Gösterge çalışmazsa yükleme yine sürer. */ }
    return send.call(this, govde);
  };
}
