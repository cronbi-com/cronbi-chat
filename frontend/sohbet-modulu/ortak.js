/**
 * Modülün dosyalarının ortak kullandığı küçük işlevler.
 */

/** Öğe kurar. Yazı her zaman düz metin olarak eklenir, HTML olarak işlenmez. */
export function oge(etiket, ozellikler = {}, ...cocuklar) {
  const e = document.createElement(etiket);
  for (const [ad, deger] of Object.entries(ozellikler)) {
    if (ad === 'class') e.className = deger;
    else if (ad.startsWith('on')) e.addEventListener(ad.slice(2), deger);
    else if (deger !== false && deger != null) e.setAttribute(ad, deger === true ? '' : deger);
  }
  e.append(...cocuklar.filter((c) => c != null));
  return e;
}

/** Çizgi simgesi. Yanında ya da düğmenin erişilebilir adında yazı bulunur. */
export function simge(yol) {
  const uzay = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(uzay, 'svg');
  for (const [ad, deger] of Object.entries({ viewBox: '0 0 24 24', class: 'cs-simge', 'aria-hidden': 'true', focusable: 'false' })) svg.setAttribute(ad, deger);
  const cizgi = document.createElementNS(uzay, 'path');
  cizgi.setAttribute('d', yol);
  svg.append(cizgi);
  return svg;
}

/**
 * Karşılaştırmak için yazıyı sadeleştirir: küçük harf, şapkasız ve noktasız.
 * Harf sayısı değişmez. Böylece bulunan yer asıl yazıda da aynı yerdir.
 */
export function katla(metin) {
  return String(metin).replace(/[Iİı]/g, 'i').split('').map((harf) => harf.normalize('NFD')[0]).join('').toLowerCase();
}

/** Uzun yazının ilk bölümü. Düz metindir. */
export function ozet(metin) {
  const duz = String(metin || '').replace(/\s+/g, ' ').trim();
  return duz.length > 140 ? `${duz.slice(0, 140)}…` : duz;
}

const tariheCevir = (tarih) => new Date(String(tarih).replace(' ', 'T'));

/** Saati kısa biçimde yazar. Örnek: 14:05 */
export function saatYaz(tarih) {
  const d = tariheCevir(tarih);
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('tr-TR', { hour: '2-digit', minute: '2-digit' });
}

/** Bugünün mesajında yalnız saati, eski mesajda günü de yazar. Örnek: 27 Aralık 14:05 */
export function zamanYaz(tarih, simdi = new Date()) {
  const d = tariheCevir(tarih);
  if (Number.isNaN(d.getTime())) return '';
  if (d.toDateString() === simdi.toDateString()) return saatYaz(tarih);
  const gun = d.toLocaleDateString('tr-TR', {
    day: 'numeric', month: 'long', ...(d.getFullYear() === simdi.getFullYear() ? {} : { year: 'numeric' }),
  });
  return `${gun} ${saatYaz(tarih)}`;
}

/** Dosya boyutu. Örnek: 1,3 MB. Boyut bilinmiyorsa boş döner. */
export function boyutYaz(bayt) {
  const sayi = Number(bayt);
  if (!Number.isFinite(sayi) || sayi <= 0) return '';
  if (sayi < 1024) return `${sayi} bayt`;
  if (sayi < 1024 * 1024) return `${Math.round(sayi / 1024)} KB`;
  return `${(sayi / 1024 / 1024).toLocaleString('tr-TR', { maximumFractionDigits: 1 })} MB`;
}

/** Sohbet sunucusu panelden eskiyse yeni uçlar orada yoktur. O zaman kişi bu cümleyi okur. */
export const HAZIR_DEGIL = 'Bu özellik henüz hazır değil.';

/** Öğeyi modülün içindeki kayan yüzeylerde görünür yapar. Ev sahibi sayfa kaymaz. */
export function gorunurYap(e) {
  for (let ust = e.parentElement; ust && !ust.classList.contains('cronbi-sohbet'); ust = ust.parentElement) {
    if (ust.scrollHeight <= ust.clientHeight || !/auto|scroll/.test(getComputedStyle(ust).overflowY)) continue;
    const u = ust.getBoundingClientRect(), k = e.getBoundingClientRect();
    if (k.top < u.top || k.height > u.height) ust.scrollTop += k.top - u.top;
    else if (k.bottom > u.bottom) ust.scrollTop += k.bottom - u.bottom;
  }
}

/** Blob'u `data:` adresine çevirir. Panellerin güvenlik kuralı `blob:` adresli resme izin vermez. */
export function veriAdresi(blob) {
  return new Promise((tamam, olmadi) => {
    const okuyucu = new FileReader();
    okuyucu.onload = () => tamam(okuyucu.result);
    okuyucu.onerror = () => olmadi(okuyucu.error);
    okuyucu.readAsDataURL(blob);
  });
}
