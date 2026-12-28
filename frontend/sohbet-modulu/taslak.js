/**
 * Yarım kalan mesaj: `{ metin, isaretler, yanitlanan, duzenlenen }`.
 * Düzenleme sürüyorsa `duzenlenen.taslak`, kişinin düzenlemeden önce yazdığı yarım mesajdır.
 */

export const taslakBosMu = (t) => !t || !(t.metin || t.yanitlanan || t.duzenlenen);

/**
 * Sunucu yanıt verince gönderilen yazı taslaktan çıkar. `an`, gönderme anındaki durumdur:
 * `{ metin, yanitlanan, duzenlenen }`. Kişinin bu arada yazdığı, seçtiği ya da açtığı şey silinmez.
 * Kişi gönderdiği yazının sonuna eklediyse yalnız eklediği kalır. Yazının başını değiştirdiyse yazı olduğu gibi kalır.
 */
export function gonderileniCikar(t, an) {
  if (an.duzenlenen) {
    if (t.duzenlenen?.kimlik !== an.duzenlenen) return t;
    return t.metin === an.metin ? t.duzenlenen.taslak : { ...t, duzenlenen: { ...t.duzenlenen, ilkMetin: an.metin } };
  }
  if (t.duzenlenen) return { ...t, duzenlenen: { ...t.duzenlenen, taslak: gonderileniCikar(t.duzenlenen.taslak, an) } };
  const giden = t.metin.startsWith(an.metin) ? an.metin.length : 0;
  return {
    ...t,
    metin: t.metin.slice(giden),
    isaretler: giden ? t.isaretler.filter((i) => i.bas >= giden).map((i) => ({ ...i, bas: i.bas - giden, son: i.son - giden })) : t.isaretler,
    yanitlanan: t.yanitlanan?.kimlik === an.yanitlanan?.kimlik ? null : t.yanitlanan,
  };
}
