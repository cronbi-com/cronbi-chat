/**
 * Ürün seçimini Raven'in kendi mesaj kutusuna bağlar.
 *
 * Raven eklenti yeri sunmaz. Bu dosya kutuyu odaklanınca tanır ve yalnız kutunun kendi
 * düzenleyicisini kullanır. Beklenen öğelerden biri yoksa hiçbir şey yapmaz.
 * Deneme sürümü: Raven 3.3.0
 */
const surum = new URL(import.meta.url).search;
const { urunEtiketi, urunKaynagiKur, urunSecimiKur } = await import(`./urun-secimi.js${surum}`);

const UC = '/api/method/cronbi_chat.products.search.search';
const SURE_MS = 12000;
// Bu adreslerde ikinci parça çalışma alanı değil, sayfanın adıdır. Kanal yine üçüncü parçadır.
const KANAL_ADRESI = /^\/raven\/[^/]+\/([^/]+)/;
const bagli = new WeakSet();

const kaynak = urunKaynagiKur(async (govde, isaret) => {
  const sureli = AbortSignal.timeout(SURE_MS);
  const yanit = await fetch(UC, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token || '' },
    body: JSON.stringify(govde),
    signal: isaret && AbortSignal.any ? AbortSignal.any([isaret, sureli]) : isaret || sureli,
  });
  if (!yanit.ok) throw new Error(`istek ${yanit.status}`);
  return (await yanit.json()).message;
});

const kanal = () => decodeURIComponent(KANAL_ADRESI.exec(location.pathname)?.[1] || '');

/** İmleçten önceki metin. Her düğüm bir harf sayılır. Böylece metindeki yer ile belgedeki yer aynı kalır. */
function oku(duzenleyici) {
  const { empty, $from } = duzenleyici.state.selection;
  if (!empty || !$from.parent.isTextblock || $from.parent.type.spec.code || duzenleyici.isActive('code')) return '';
  return $from.parent.textBetween(0, $from.parentOffset, '\n', (dugum) => (dugum.type.name === 'hardBreak' ? '\n' : '\ufffc'));
}

function degistir(duzenleyici, bas, icerik) {
  const { $from } = duzenleyici.state.selection;
  duzenleyici.chain().focus().insertContentAt({ from: $from.start() + bas, to: $from.pos }, icerik).run();
}

function bagla(alan) {
  const duzenleyici = alan.editor;
  const yer = alan.closest('[data-raven-editor]');
  if (!yer || bagli.has(alan) || !duzenleyici?.state?.schema?.marks?.link || typeof duzenleyici.chain !== 'function') return;
  bagli.add(alan);
  const secim = urunSecimiKur({
    alan,
    yer,
    kanal,
    kaynak,
    sinif: 'us-raven',
    oku: () => oku(duzenleyici),
    yaz: (bas, urun) => degistir(duzenleyici, bas, [
      { type: 'text', text: urunEtiketi(urun), marks: [{ type: 'link', attrs: { href: urun.link } }] },
      { type: 'text', text: ' ' },
    ]),
    komutYaz: (bas, metin) => degistir(duzenleyici, bas, [{ type: 'text', text: metin }]),
  });
  duzenleyici.on('update', secim.guncelle);
  duzenleyici.on('selectionUpdate', secim.guncelle);
  duzenleyici.on('destroy', secim.kaldir);
}

const stil = document.createElement('link');
stil.rel = 'stylesheet';
stil.href = new URL(`./urun-secimi.css${surum}`, import.meta.url).href;
document.head.append(stil);

const dene = (oge) => {
  const alan = oge instanceof Element ? oge.closest('.ProseMirror') : null;
  if (!alan) return;
  try { bagla(alan); } catch { /* Raven değişmiş olabilir. Mesaj kutusu eskisi gibi çalışır. */ }
};
document.addEventListener('focusin', (olay) => dene(olay.target));
document.addEventListener('beforeinput', (olay) => dene(olay.target), true);
dene(document.activeElement);
