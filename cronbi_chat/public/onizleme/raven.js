/**
 * Raven'in mesaj menüsünden “Önizlemeyi göster” satırını kaldırır.
 *
 * Bu sitede bağlantı önizlemesi yoktur (`cronbi_chat.link_previews`). Raven yine de bağlantılı
 * mesajın menüsüne bu satırı koyar. Satır bir işe yaramaz.
 *
 * Raven eklenti yeri sunmaz. Satır bulunamazsa menü Raven'in kendi hâliyle kalır.
 * Deneme sürümü: Raven 3.3.0
 */
// Geniş ekranda açılır menü, dar ekranda alttan açılan pencere.
const SATIR = '[role="menu"] [role="menuitem"], [role="dialog"] button';

function kaldir() {
  // Raven satırın adını sayfadaki çeviriden alır. Çeviri sonradan yüklenebilir.
  const ad = window.frappe?._messages?.['Show preview'] || 'Show preview';
  for (const satir of document.querySelectorAll(SATIR)) {
    if (satir.textContent.trim() === ad) satir.hidden = true;
  }
}

new MutationObserver((olaylar) => {
  if (olaylar.some((olay) => olay.addedNodes.length)) kaldir();
}).observe(document.body, { childList: true, subtree: true });
