/**
 * Ana ekrandan açılan Raven'de aşağı çekince sohbeti yeniler.
 *
 * Ana ekrandan açılan sayfada tarayıcının yenileme düğmesi yoktur. Raven'in kendi çekme
 * hareketi yalnız bildirim ve konu listelerinde vardır. Bu dosya kalan yerleri tamamlar.
 *
 * Sayfa baştan yüklenmez. Raven bağlantı geri gelince her şeyi sunucudan yeniden ister.
 * Burada aynı yol çalışır. Böylece yarım mesaj, eklenen dosya ve açık kanal yerinde kalır.
 */
const surum = new URL(import.meta.url).search;
const dil = window.frappe?.boot?.lang || document.documentElement.lang || navigator.language || 'tr';
const YAZI = dil.startsWith('en') ? {
  cek: 'Pull to refresh', birak: 'Release to refresh', suruyor: 'Refreshing', yok: 'No connection',
} : {
  cek: 'Yenilemek için çekin', birak: 'Bırakın, yenilensin', suruyor: 'Yenileniyor', yok: 'Bağlantı yok',
};

// Sayılar Raven'in kendi listelerindeki sayılardır. Parmak iki yerde aynı hissi alır.
const DIRENC = 0.5;
const ESIK = 64;
const EN_COK = 96;
// Raven 12 pikselde karar verir. Biz sonra bakarız ve Raven'in aldığı harekete karışmayız.
const KARAR = 16;
// Bu süreden uzun duran parmak mesaj menüsünü açar ya da metin seçer.
const BASILI_MS = 450;
const EN_AZ_MS = 600;
const UYARI_MS = 2500;
const ISTEK_MS = 8000;

const YAZILAN = 'input, textarea, select, [contenteditable="true"]';
const PENCERE = '[role="dialog"], [role="alertdialog"], [role="menu"], [role="listbox"]';

const bekle = (ms) => new Promise((tamam) => setTimeout(tamam, ms));
const gorunuyor = (oge) => oge.getClientRects().length > 0;
// Ürün seçicinin listesi sayfada hep durur. Boş liste açık sayılmaz.
const pencereAcik = () => [...document.querySelectorAll(PENCERE)].some((o) => o.childElementCount > 0 && gorunuyor(o));
const secimVar = () => { const s = getSelection(); return Boolean(s) && !s.isCollapsed; };

/** Dokunulan yerin bütün kaydırma alanları en başta mı? */
function enBasta(oge) {
  if (document.scrollingElement.scrollTop > 0) return false;
  for (let o = oge; o instanceof Element; o = o.parentElement) {
    if (o.scrollTop > 0 && /auto|scroll/.test(getComputedStyle(o).overflowY)) return false;
  }
  return true;
}

/** Yazı alanı ve altı mesaj yazmak içindir. */
function yazmaYeri(oge, y) {
  if (oge.closest(YAZILAN)) return true;
  return [...document.querySelectorAll('textarea, [contenteditable="true"]')]
    .some((alan) => gorunuyor(alan) && y >= alan.getBoundingClientRect().top - 8);
}

function gostergeKur() {
  const stil = document.createElement('link');
  stil.rel = 'stylesheet';
  stil.href = new URL(`./yenileme.css${surum}`, import.meta.url).href;
  const kutu = document.createElement('div');
  kutu.className = 'cy-gosterge';
  kutu.setAttribute('role', 'status');
  // Phosphor Icons, ArrowClockwise, bold. MIT License. https://phosphoricons.com
  kutu.innerHTML = '<svg viewBox="0 0 256 256" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="24" stroke-linecap="round" stroke-linejoin="round" d="M184 104h48V56M188.4 192a88 88 0 1 1 1.8-126.2L232 104"/></svg><span></span>';
  document.head.append(stil);
  document.body.append(kutu);
  const yazi = kutu.querySelector('span');
  return {
    /** `durum`: cek, birak, suruyor, yok ya da boş. `yol` parmağın gittiği yoldur. */
    goster(durum, yol = 0) {
      kutu.dataset.durum = durum;
      kutu.style.setProperty('--cy-yol', String(Math.min(yol / ESIK, 1)));
      if (durum && yazi.textContent !== YAZI[durum]) yazi.textContent = YAZI[durum];
    },
  };
}

/** Sunucu yanıt veriyor mu? Bağlantı yoksa hata fırlatır. */
async function sunucuyaSor() {
  const yanit = await fetch('/api/method/frappe.auth.get_logged_user', { cache: 'no-store', signal: AbortSignal.timeout(ISTEK_MS) });
  return yanit.status;
}

async function yenile() {
  const durum = await sunucuyaSor();
  // Oturum bitmiş. Sayfa yeniden açılınca giriş ekranı gelir.
  if (durum === 401 || durum === 403) return location.reload();
  if (durum >= 500) throw new Error(`sunucu ${durum}`);
  // Raven'in ekranı yoksa sayfa takılmıştır. Kaybolacak bir şey de yoktur.
  if (!document.querySelector('#root')?.childElementCount) return location.reload();
  window.dispatchEvent(new Event('online'));
  return undefined;
}

function basla() {
  const gosterge = gostergeKur();
  let dokunus = null, suruyor = false;

  const birak = () => {
    if (dokunus?.cekiyor && !suruyor) gosterge.goster('');
    dokunus = null;
  };

  const surukle = (olay) => {
    if (!dokunus) return;
    const dx = olay.touches[0].clientX - dokunus.x, dy = olay.touches[0].clientY - dokunus.y;
    // Raven, açık pencere ya da başka bir hareket olayı aldıysa bırakılır.
    if (olay.defaultPrevented || olay.touches.length !== 1 || !enBasta(dokunus.oge)) { birak(); return; }
    if (!dokunus.cekiyor) {
      if (Math.max(Math.abs(dx), Math.abs(dy)) < KARAR) return;
      if (dy < KARAR || Math.abs(dx) > dy || performance.now() - dokunus.an > BASILI_MS || secimVar()) { birak(); return; }
      dokunus.cekiyor = true;
    }
    dokunus.yol = Math.min(Math.max(dy, 0) * DIRENC, EN_COK);
    gosterge.goster(dokunus.yol >= ESIK ? 'birak' : 'cek', dokunus.yol);
  };

  const bitir = async () => {
    if (!dokunus?.cekiyor || dokunus.yol < ESIK) { birak(); return; }
    dokunus = null;
    suruyor = true;
    gosterge.goster('suruyor', ESIK);
    try {
      await Promise.all([yenile(), bekle(EN_AZ_MS)]);
    } catch {
      gosterge.goster('yok', ESIK);
      await bekle(UYARI_MS);
    }
    gosterge.goster('');
    suruyor = false;
  };

  document.addEventListener('touchstart', (olay) => {
    birak();
    const [nokta] = olay.touches;
    const oge = olay.target instanceof Element ? olay.target : null;
    if (suruyor || olay.touches.length !== 1 || !oge) return;
    if (secimVar() || !enBasta(oge) || yazmaYeri(oge, nokta.clientY) || pencereAcik()) return;
    dokunus = { oge, x: nokta.clientX, y: nokta.clientY, an: performance.now(), cekiyor: false, yol: 0 };
    // Raven parmağın altındaki öğeyi silebilir. Silinen öğenin olayları belgeye çıkmaz.
    const silindiyse = (is) => (o) => { if (!oge.isConnected) is(o); };
    oge.ontouchmove = silindiyse(surukle);
    oge.ontouchend = silindiyse(bitir);
    oge.ontouchcancel = silindiyse(birak);
  }, { passive: true });

  // Belge olayı en son görür. Böylece önce Raven'in kendi hareketleri karar verir.
  // Dinleme pasiftir. Mesaj listesi kayarken bu dosyayı beklemez.
  document.addEventListener('touchmove', surukle, { passive: true });
  document.addEventListener('touchend', bitir, { passive: true });
  document.addEventListener('touchcancel', birak, { passive: true });
}

// Tarayıcı sekmesinde tarayıcının kendi yolu vardır. Orada hiçbir şey eklenmez.
if (navigator.standalone === true || matchMedia('(display-mode: standalone)').matches) basla();
