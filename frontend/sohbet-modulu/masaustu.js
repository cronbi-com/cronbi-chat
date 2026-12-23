/**
 * Geniş ekran katmanı. Bu dosya yalnız modül geniş bir alana yerleşince indirilir.
 * Telefon düzenine dokunmaz. Kanal listesini ve konuşmayı yan yana gösterir.
 */
export function genisDuzeniKur(kok, modulAdresi) {
  const stil = document.createElement('link');
  stil.rel = 'stylesheet';
  stil.href = new URL('masaustu.css', new URL(modulAdresi, location.href)).href;
  document.head.append(stil);

  const ipucu = document.createElement('p');
  ipucu.className = 'cs-secim';
  ipucu.textContent = 'Bir kanal seçin.';
  kok.append(ipucu);

  return {
    ayarla(genis) {
      kok.dataset.duzen = genis ? 'genis' : 'dar';
    },
    kaldir() {
      stil.remove();
      ipucu.remove();
    },
  };
}
