/**
 * Yarım kalan mesaj: `{ metin, isaretler, yanitlanan, duzenlenen }`.
 * Düzenleme sürüyorsa `duzenlenen.taslak`, kişinin düzenlemeden önce yazdığı yarım mesajdır.
 */

export const taslakBosMu = (t) => !t || !(t.metin || t.yanitlanan || t.duzenlenen);

/**
 * Sunucu yanıt verince gönderilen yazı taslaktan çıkar. `an`, gönderme anındaki durumdur:
 * `{ metin, yanitlanan, duzenlenen }`. Kişinin bu arada yazdığı, seçtiği ya da açtığı şey silinmez.
 */
export function gonderileniCikar(t, an) {
  if (an.duzenlenen) {
    if (t.duzenlenen?.kimlik !== an.duzenlenen) return t;
    return t.metin === an.metin ? t.duzenlenen.taslak : { ...t, duzenlenen: { ...t.duzenlenen, ilkMetin: an.metin } };
  }
  if (t.duzenlenen) return { ...t, duzenlenen: { ...t.duzenlenen, taslak: gonderileniCikar(t.duzenlenen.taslak, an) } };
  const ayni = t.metin === an.metin;
  return {
    ...t,
    metin: ayni ? '' : t.metin,
    isaretler: ayni ? [] : t.isaretler,
    yanitlanan: t.yanitlanan?.kimlik === an.yanitlanan?.kimlik ? null : t.yanitlanan,
  };
}
