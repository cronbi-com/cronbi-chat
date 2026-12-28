/**
 * Takım adlarını (“@devs”) Raven'in sayfasına ekler.
 *
 * - “@” yazınca açılan Raven listesinde takımlar da çıkar. Seçilen takım mesaja düz yazı olarak girer.
 *   Yazıyı sunucu işaretler (`cronbi_chat.teams`).
 * - Mesajdaki takım adı vurgulanır. Kişinin kendi takımı ayrı görünür. Ada basınca üyeler açılır.
 *
 * Raven eklenti yeri sunmaz. Beklenen öğelerden biri yoksa Raven eskisi gibi çalışır.
 * Deneme sürümü: Raven 3.3.0
 */
const surum = new URL(import.meta.url).search;
const UC = '/api/method/cronbi_chat.teams.of_channel';
const SURE_MS = 12000;
const TAZE_MS = 5 * 60 * 1000;
const YENIDEN_MS = 30 * 1000;
const ILK_BEKLEME_MS = 1500; // ilk “@” takım bilgisini en çok bu kadar bekler
const GEZINME_MS = 150; // fare adın üstünden geçerken kutu açılıp kapanmasın
// Bundan uzun basış Raven'indir. Dar ekranda mesajın eylemlerini, geniş ekranda sağ tık menüsünü açar.
const UZUN_BASIS_MS = { dar: 400, genis: 700 };
const DAR = matchMedia('(max-width: 767px)');
const KENAR = 12; // kutunun ekran kenarına en az uzaklığı
const ARA = 6; // ad ile kutu arasındaki boşluk
const ONEK = 'team:';
const AD = 'span[data-type="teamMention"]';
// Bu adreslerde ikinci parça çalışma alanı değil, sayfanın adıdır. Kanal yine üçüncü parçadır.
const KANAL_ADRESI = /^\/raven\/[^/]+\/([^/]+)/;

const kanal = () => decodeURIComponent(KANAL_ADRESI.exec(location.pathname)?.[1] || '');
/** Sunucudaki `fold` ile aynıdır: büyük harf ve İ/ı fark etmez. */
const sade = (yazi) => yazi.replaceAll('İ', 'i').toLowerCase().replaceAll('ı', 'i');

// --- Takım bilgisi -------------------------------------------------------------
const bilinen = new Map();
const arandi = new Set(); // sayfa açıkken kurulan takım. Her ad bir kez erken sorulur.

/** Kanalın bilinen takımlarını hemen döner. Bilgi yoksa ya da eskidiyse arkada yeniler. */
function bilgi(kimlik = kanal()) {
  const kayit = bilinen.get(kimlik) || { teams: [], mine: [], son: 0 };
  if (kayit.son < Date.now()) {
    kayit.son = Date.now() + TAZE_MS;
    bilinen.set(kimlik, kayit);
    kayit.istek = iste(kimlik).then(
      ({ teams, mine }) => { Object.assign(kayit, { teams, mine, geldi: true }); adlariIsaretle(); },
      () => { Object.assign(kayit, { son: Date.now() + YENIDEN_MS, geldi: true }); },
    );
  }
  return kayit;
}

/** Yavaş bağlantıda liste takımsız açılmasın. Yanıt gelmezse kişiler yine çıkar. */
const ilkBilgi = () => {
  const kayit = bilgi();
  return kayit.geldi ? null : Promise.race([kayit.istek, new Promise((bitti) => { setTimeout(bitti, ILK_BEKLEME_MS); })]);
};

async function iste(kimlik) {
  const yanit = await fetch(UC, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token || '' },
    body: JSON.stringify({ channel: kimlik }),
    signal: AbortSignal.timeout(SURE_MS),
  });
  if (!yanit.ok) throw new Error(`istek ${yanit.status}`);
  return (await yanit.json()).message;
}

// --- Öneri listesi -------------------------------------------------------------
const bagli = new WeakSet();
let listeNo = 0;

const eslesenler = (aranan) => bilgi().teams.filter(({ name, aliases }) => [name, ...aliases].some((ad) => sade(ad).startsWith(sade(aranan))));

/** Raven'in kişi önerisini sarar. Takımlar kişilerden önce gelir, kişiler değişmez. */
function takimliOneri(asil) {
  return {
    ...asil,
    items: async (girdi) => [
      ...(await ilkBilgi(), eslesenler(girdi.query)).map(({ name, people }) => ({ name: ONEK + name, full_name: name, enabled: 1, bilgi: `takım, ${people.length} kişi` })),
      ...(await asil.items(girdi)),
    ],
    command: (girdi) => {
      if (!girdi.props.id?.startsWith(ONEK)) return asil.command(girdi);
      const metin = `@${girdi.props.id.slice(ONEK.length)} `;
      return girdi.editor.chain().focus().insertContentAt(girdi.range, { type: 'text', text: metin }).run();
    },
    render: () => {
      const raven = asil.render();
      let kayitlar = [];
      let birak = null;
      return {
        ...raven,
        onStart(girdi) {
          kayitlar = girdi.items;
          raven.onStart(girdi);
          birak = listeyiTanit(girdi.editor.view.dom, () => kayitlar);
        },
        onUpdate(girdi) {
          kayitlar = girdi.items;
          raven.onUpdate(girdi);
        },
        onKeyDown(girdi) {
          // Ürün listesinde olduğu gibi Tab da işaretli satırı seçer.
          const { key, shiftKey } = girdi.event;
          return raven.onKeyDown(key === 'Tab' && !shiftKey ? { ...girdi, event: new KeyboardEvent('keydown', { key: 'Enter' }) } : girdi);
        },
        onExit(girdi) {
          birak?.();
          birak = null;
          raven.onExit(girdi);
        },
      };
    },
  };
}

/** Raven'in listesi rolsüz düğmelerden oluşur. Ekran okuyucu için rolleri ve seçili satırı yazar. */
function listeyiTanit(alan, kayitlar) {
  const yer = alan.closest('[data-raven-editor]');
  const kap = yer && [...yer.querySelectorAll(':scope > .absolute.bottom-full')].at(-1);
  if (!kap) return null;
  const no = `takim-onerisi-${(listeNo += 1)}`;
  const nitelikler = { role: 'combobox', 'aria-expanded': 'true', 'aria-haspopup': 'listbox', 'aria-autocomplete': 'list', 'aria-controls': no };
  const onceki = Object.keys(nitelikler).map((ad) => [ad, alan.getAttribute(ad)]);
  const yaz = (oge, ad, deger) => (deger === null ? oge.removeAttribute(ad) : oge.setAttribute(ad, deger));
  const geriKoy = () => {
    onceki.forEach(([ad, deger]) => yaz(alan, ad, deger));
    alan.removeAttribute('aria-activedescendant');
  };
  kap.dataset.takimListe = '';
  // Liste, üstünde kalan boşluktan uzun olmaz. Ekran klavyesi açıkken de böyledir.
  kap.style.setProperty('--takim-yer', `${Math.round(yer.getBoundingClientRect().top - (window.visualViewport?.offsetTop || 0))}px`);

  const tanit = () => {
    const satirlar = [...kap.querySelectorAll('button')];
    if (!satirlar.length) return geriKoy();
    const liste = satirlar[0].parentElement;
    Object.entries({ id: no, role: 'listbox', 'aria-label': 'Kişiler ve takımlar' }).forEach(([ad, deger]) => liste.setAttribute(ad, deger));
    Object.entries(nitelikler).forEach(([ad, deger]) => alan.setAttribute(ad, deger));
    satirlar.forEach((satir, i) => {
      const kayit = kayitlar()[i];
      const secili = satir.classList.contains('bg-surface-gray-3');
      satir.id = `${no}-${i}`;
      satir.setAttribute('role', 'option');
      satir.setAttribute('aria-selected', String(secili));
      yaz(satir, 'data-takim-bilgi', kayit?.bilgi ?? null);
      yaz(satir, 'aria-label', kayit?.bilgi ? `${kayit.full_name}, ${kayit.bilgi}` : null);
      if (secili) alan.setAttribute('aria-activedescendant', satir.id);
    });
  };
  const gozcu = new MutationObserver(tanit);
  gozcu.observe(kap, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  tanit();
  return () => {
    gozcu.disconnect();
    geriKoy();
  };
}

/** Eklenti ayarını kapanışta tutar. Bu yüzden ayar değişmez, eklentinin yenisi eskisinin yerine geçer. */
function bagla(alan) {
  const { editor } = alan;
  if (!editor || bagli.has(alan)) return;
  bagli.add(alan);
  const uzanti = editor.extensionManager.extensions.find(({ name }) => name === 'userMention');
  const asil = uzanti?.options.suggestion;
  if (!asil?.pluginKey || typeof asil.items !== 'function') return;
  let sahip = uzanti;
  while (sahip && !sahip.config.addProseMirrorPlugins) sahip = sahip.parent;
  const [yeni] = sahip.config.addProseMirrorPlugins.call({
    editor, name: uzanti.name, storage: uzanti.storage, type: editor.schema.nodes.userMention,
    options: { ...uzanti.options, suggestion: takimliOneri(asil) },
  });
  const eski = asil.pluginKey.get(editor.state);
  if (!yeni || !eski) return;
  // Yeni eklenti başta durur. Böylece Enter mesajı göndermez, listedeki satırı seçer.
  editor.registerPlugin(yeni, (eklenen, hepsi) => [eklenen, ...hepsi.filter((eklenti) => eklenti !== eski)]);
  bilgi();
}

// --- Mesajdaki takım adı ---------------------------------------------------------
/** Üyeler yalnız açık kanalın mesajında bilinir. Bildirim listesindeki mesaj başka kanaldan gelir. */
const takimi = (ad) => (ad.closest('[data-message-row]') ? bilgi().teams.find(({ name }) => name === ad.dataset.id) : null);
const uyeler = (ad) => takimi(ad)?.people || [];

function adlariIsaretle() {
  if (acik && !acik.isConnected) kapat();
  const adlar = document.querySelectorAll(AD);
  if (!adlar.length) return;
  const yeni = [...adlar].filter((ad) => ad.closest('[data-message-row]') && !takimi(ad) && !arandi.has(kanal() + ad.dataset.id));
  if (yeni.length && bilgi().geldi) {
    yeni.forEach((ad) => arandi.add(kanal() + ad.dataset.id));
    bilgi().son = 0;
  }
  const { mine } = bilgi();
  for (const ad of adlar) {
    // Kanala katılmadan okuyan kişiye bildirim gitmez. Ona “siz de” denmez.
    const benim = ad.closest('[data-message-row]') ? Boolean(takimi(ad)?.me) : mine.includes(ad.dataset.id);
    ad.toggleAttribute('data-takim-benim', benim);
    ad.setAttribute('aria-label', `${ad.textContent}${benim ? ' (siz de)' : ''}, takım`);
    if (uyeler(ad).length) {
      ad.setAttribute('role', 'button');
      ad.tabIndex = 0;
      if (ad !== acik) ad.setAttribute('aria-expanded', 'false');
    } else {
      ad.setAttribute('role', 'note');
      ad.removeAttribute('tabindex');
      ad.removeAttribute('aria-expanded');
    }
  }
}

const kutu = document.createElement('div');
kutu.className = 'takim-kutu';
// Ekran okuyucu gizliyken yazılan kutuyu duyurmaz. Adları hep açık duran bu bölümden okur.
const duyuru = document.createElement('div');
duyuru.className = 'takim-duyuru';
duyuru.setAttribute('role', 'status');
let acik = null;
let sabit = false; // kişi ada bastı. Fare ayrılınca kutu kapanmaz.
let sayac = 0;

function yaz(etiket, sinif, ...icerik) {
  const oge = document.createElement(etiket);
  oge.className = sinif;
  oge.append(...icerik);
  return oge;
}

function ac(ad, basildi) {
  clearTimeout(sayac);
  const kisiler = uyeler(ad);
  if (!kisiler.length) return;
  if (acik !== ad) {
    kapat();
    kutu.replaceChildren(
      yaz('p', 'takim-kutu-ad', `${ad.dataset.id} takımı`),
      yaz('p', 'takim-kutu-sayi', `Bu kanalda ${kisiler.length} kişi`),
      yaz('ul', 'takim-kutu-kisiler', ...kisiler.map((kisi) => yaz('li', '', kisi))),
    );
    acik = ad;
    yerlestir(ad);
    kutu.dataset.acik = '';
    ad.setAttribute('aria-expanded', 'true');
  }
  sabit ||= basildi;
  if (basildi) duyuru.textContent = `${ad.dataset.id} takımı. Bu kanalda ${kisiler.length} kişi: ${kisiler.join(', ')}`;
}

function yerlestir(ad) {
  const yer = ad.getBoundingClientRect();
  const ustte = yer.top - ARA - KENAR;
  const altta = innerHeight - yer.bottom - ARA - KENAR;
  kutu.style.maxHeight = '';
  const boy = Math.min(kutu.offsetHeight, Math.max(ustte, altta));
  kutu.style.maxHeight = `${boy}px`;
  kutu.style.top = `${boy <= ustte ? yer.top - ARA - boy : yer.bottom + ARA}px`;
  kutu.style.left = `${Math.max(KENAR, Math.min(yer.left, document.documentElement.clientWidth - kutu.offsetWidth - KENAR))}px`;
}

function kapat() {
  clearTimeout(sayac);
  if (!acik) return;
  acik.setAttribute('aria-expanded', 'false');
  acik = null;
  sabit = false;
  delete kutu.dataset.acik;
  duyuru.textContent = '';
}

const bul = (oge) => (oge instanceof Element ? oge.closest(`${AD}[role="button"]`) : null);
const bas = (ad) => (ad === acik && sabit ? kapat() : ac(ad, true));

function dinle() {
  let basladi = 0;
  let uzun = false;
  let fareYeri = '';
  let kapandigiYer = '';
  let kutuda = false; // kişi kutunun içine bastı, örneğin bir adı kopyalıyor
  document.addEventListener('pointerup', (olay) => { uzun = olay.timeStamp - basladi >= (DAR.matches ? UZUN_BASIS_MS.dar : UZUN_BASIS_MS.genis); }, true);
  document.addEventListener('click', (olay) => {
    const ad = bul(olay.target);
    // Ekran okuyucu yalnız tıklama gönderir. O tıklama uzun basış sayılmaz.
    if (ad && !uzun) bas(ad);
    uzun = false;
  });
  document.addEventListener('pointerover', (olay) => {
    if (olay.pointerType === 'touch') return;
    // Kutu Escape ile kapanınca altından başka bir ad çıkabilir. Fare oynamadıysa o ad açılmaz.
    const yer = `${olay.clientX},${olay.clientY}`;
    if (yer === kapandigiYer) return;
    kapandigiYer = '';
    fareYeri = yer;
    const ad = bul(olay.target);
    clearTimeout(sayac);
    if (ad) sayac = setTimeout(() => ad.isConnected && ac(ad, false), GEZINME_MS);
    else if (acik && !sabit && !kutu.contains(olay.target)) sayac = setTimeout(kapat, GEZINME_MS);
  });
  document.addEventListener('pointermove', (olay) => { fareYeri = `${olay.clientX},${olay.clientY}`; }, { passive: true });
  document.addEventListener('pointerdown', (olay) => {
    basladi = olay.timeStamp;
    uzun = false;
    kutuda = kutu.contains(olay.target);
    delete document.documentElement.dataset.takimKlavye;
    if (acik && !acik.contains(olay.target) && !kutu.contains(olay.target)) kapat();
  }, true);
  document.addEventListener('focusout', (olay) => { if (olay.target === acik && !kutuda) kapat(); });
  document.addEventListener('scroll', (olay) => { if (olay.target !== kutu) kapat(); }, true);
  window.addEventListener('resize', kapat);
  window.addEventListener('keydown', (olay) => {
    kutuda = false;
    if (olay.key === 'Tab') document.documentElement.dataset.takimKlavye = 'acik';
    const ad = bul(olay.target);
    if (olay.key === 'Escape' && acik) { kapandigiYer = fareYeri; kapat(); }
    else if (ad && (olay.key === 'Enter' || olay.key === ' ')) bas(ad);
    else if (ad && ad === acik && /^Arrow(Up|Down)$/.test(olay.key)) kutu.scrollBy({ top: olay.key === 'ArrowDown' ? 40 : -40 });
    else return;
    // Tuş burada biter. Escape konu dizisini de kapatmaz.
    olay.preventDefault();
    olay.stopImmediatePropagation();
  }, true);

  // Mesajlar sık yeniden çizilir. Adlar her karede en çok bir kez aranır.
  let bekliyor = false;
  new MutationObserver(() => {
    if (bekliyor) return;
    bekliyor = true;
    requestAnimationFrame(() => { bekliyor = false; adlariIsaretle(); });
  }).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-id'] });
}

// --- Başlangıç -------------------------------------------------------------------
const dene = (oge) => {
  const alan = oge instanceof Element ? oge.closest('.ProseMirror') : null;
  if (!alan) return;
  try { bagla(alan); } catch { /* Raven değişmiş olabilir. Kişi listesi eskisi gibi çalışır. */ }
};

if (!window.cronbiTakim) {
  window.cronbiTakim = true;
  const stil = document.createElement('link');
  stil.rel = 'stylesheet';
  stil.href = new URL(`./takim.css${surum}`, import.meta.url).href;
  document.head.append(stil);
  document.body.append(kutu, duyuru);
  dinle();
  adlariIsaretle();
  document.addEventListener('focusin', (olay) => dene(olay.target));
  document.addEventListener('beforeinput', (olay) => dene(olay.target), true);
  dene(document.activeElement);
}
