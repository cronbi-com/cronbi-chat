"""Alan önerisinin saf kuralları: hangi alan önerilir, modelden hangi biçim istenir, öneri nasıl denetlenir.

Girdi formun JSON Schema tanımıdır. Tanımı uygulama verir. Bu dosya formu ve kaydı bilmez.
Model alanın türüne uymayan, seçeneklerde olmayan ya da uzun bir değer yazarsa öneri atılır.
Öneri hiçbir zaman kayda yazılmaz. Kaydı yalnız kullanıcı, uygulamanın kendi kaydetme ucuyla yazar.
"""

from __future__ import annotations

import datetime
import math
import re

# Bu alanlar bir kişiyi tanıtır. Model bir kişinin telefonunu ya da e-postasını bilemez: yazarsa uydurmuş olur.
KISISEL_ALAN_ADLARI = frozenset({"telefon", "eposta", "musteri_eposta", "cep_telefonu", "tc_kimlik_no", "iban"})
NEDEN_EN_COK = 240
ALAN_EN_COK = 12

ENGEL_KISISEL = "kisisel"
ENGEL_TUR = "tur-desteklenmiyor"
ENGEL_YOK = "alan-yok"
ENGEL_CUMLELERI = {
    ENGEL_KISISEL: "Bu alan kişisel bilgidir. Yapay zekâ bu alan için öneri yapmaz.",
    ENGEL_TUR: "Bu alan türü için öneri yapılmıyor.",
    ENGEL_YOK: "Bu formda böyle bir alan yok.",
}

HATA_BICIM = "bicim"
HATA_BOS = "bos"
HATA_TUR = "tur"
HATA_SECENEK = "secenek"
HATA_UZUNLUK = "uzunluk"
HATA_ARALIK = "aralik"
HATA_NEDEN = "neden"
HATA_AYNI = "ayni"

_TARIH = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_EPOSTA = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_TURLER = ("string", "number", "integer", "boolean")


class OneriGecersiz(ValueError):
    """Modelin önerisi alanın kurallarına uymadı. `kod` nedenini söyler."""

    def __init__(self, kod: str):
        super().__init__(kod)
        self.kod = kod


def engel(ad: str, tanim: dict | None) -> str | None:
    """Alan önerilebilir mi? Önerilemiyorsa engelin kodu döner."""
    if not isinstance(tanim, dict):
        return ENGEL_YOK
    if ad in KISISEL_ALAN_ADLARI or tanim.get("format") == "email" or tanim.get("x-kisisel"):
        return ENGEL_KISISEL
    if tanim.get("type") not in _TURLER or tanim.get("readOnly"):
        return ENGEL_TUR
    return None


def onerilebilir_alanlar(sema: dict) -> dict:
    """Şemanın önerilebilen alanları. Sıra şemanın sırasıdır."""
    return {ad: tanim for ad, tanim in (sema.get("properties") or {}).items() if engel(ad, tanim) is None}


def _deger_semasi(tanim: dict) -> dict:
    # Sağlayıcıların sıkı kipi uzunluk ve biçim kurallarını her zaman desteklemez. O kuralları `deger_dogrula` denetler.
    tur = tanim["type"]
    if tur == "string" and isinstance(tanim.get("enum"), list):
        return {"type": "string", "enum": list(tanim["enum"])}
    return {"type": tur}


def alan_cikti_semasi(tanim: dict) -> dict:
    """Tek alan için modelden istenen JSON biçimi."""
    return {
        "type": "object",
        "properties": {"oneri_var": {"type": "boolean"}, "deger": _deger_semasi(tanim), "neden": {"type": "string"}},
        "required": ["oneri_var", "deger", "neden"],
        "additionalProperties": False,
    }


def form_cikti_semasi(alanlar: dict) -> dict:
    """Birkaç alan için modelden istenen JSON biçimi. Her alanın kendi türü ve seçenekleri vardır."""
    return {
        "type": "object",
        "properties": {ad: alan_cikti_semasi(tanim) for ad, tanim in alanlar.items()},
        "required": list(alanlar),
        "additionalProperties": False,
    }


def alan_tanitimi(ad: str, tanim: dict, zorunlu: bool) -> dict:
    """Modele giden alan tanımı: ad, başlık, tür, kurallar ve seçenekler. Kayıt değeri taşımaz."""
    tanitim = {"alan": ad, "baslik": str(tanim.get("title") or ad), "tur": tanim["type"], "zorunlu": bool(zorunlu)}
    for kaynak, hedef in (("format", "bicim"), ("maxLength", "en_cok_harf"), ("minimum", "en_az"), ("maximum", "en_cok"), ("x-yardim", "yardim")):
        if tanim.get(kaynak) is not None:
            tanitim[hedef] = tanim[kaynak]
    if isinstance(tanim.get("enum"), list):
        etiketler = tanim.get("x-etiketler") or {}
        tanitim["secenekler"] = [{"kod": kod, "ad": str(etiketler.get(kod, kod))} for kod in tanim["enum"]]
    return tanitim


def _sayi_mi(deger) -> bool:
    return isinstance(deger, (int, float)) and not isinstance(deger, bool) and math.isfinite(deger)


def deger_dogrula(tanim: dict, deger):
    """Değeri alanın türü, seçenekleri, uzunluğu ve aralığıyla denetler. Geçerli değeri döner, değilse `OneriGecersiz` verir."""
    tur = tanim.get("type")
    if tur == "string":
        if not isinstance(deger, str):
            raise OneriGecersiz(HATA_TUR)
        deger = deger.strip()
        if not deger:
            raise OneriGecersiz(HATA_BOS)
        if isinstance(tanim.get("enum"), list):
            if deger not in tanim["enum"]:
                raise OneriGecersiz(HATA_SECENEK)
            return deger
        if isinstance(tanim.get("maxLength"), int) and len(deger) > tanim["maxLength"]:
            raise OneriGecersiz(HATA_UZUNLUK)
        if isinstance(tanim.get("minLength"), int) and len(deger) < tanim["minLength"]:
            raise OneriGecersiz(HATA_UZUNLUK)
        bicim = tanim.get("format")
        if bicim == "date":
            if not _TARIH.match(deger):
                raise OneriGecersiz(HATA_BICIM)
            try:
                datetime.date.fromisoformat(deger)
            except ValueError as hata:
                raise OneriGecersiz(HATA_BICIM) from hata
        if bicim == "email" and not _EPOSTA.match(deger):
            raise OneriGecersiz(HATA_BICIM)
        if bicim != "cok-satir" and ("\n" in deger or "\r" in deger):
            raise OneriGecersiz(HATA_BICIM)
        if isinstance(tanim.get("pattern"), str) and not re.search(tanim["pattern"], deger):
            raise OneriGecersiz(HATA_BICIM)
        return deger
    if tur in ("number", "integer"):
        if not _sayi_mi(deger):
            raise OneriGecersiz(HATA_TUR)
        if tur == "integer":
            if float(deger) != int(deger):
                raise OneriGecersiz(HATA_TUR)
            deger = int(deger)
        if _sayi_mi(tanim.get("minimum")) and deger < tanim["minimum"]:
            raise OneriGecersiz(HATA_ARALIK)
        if _sayi_mi(tanim.get("maximum")) and deger > tanim["maximum"]:
            raise OneriGecersiz(HATA_ARALIK)
        return deger
    if tur == "boolean":
        if not isinstance(deger, bool):
            raise OneriGecersiz(HATA_TUR)
        return deger
    raise OneriGecersiz(HATA_TUR)


def _neden(metin) -> str:
    if not isinstance(metin, str) or not metin.strip():
        raise OneriGecersiz(HATA_NEDEN)
    metin = " ".join(metin.split())
    if len(metin) > NEDEN_EN_COK:
        raise OneriGecersiz(HATA_NEDEN)
    return metin


def oneriyi_coz(tanim: dict, yapi, mevcut=None) -> dict | None:
    """Modelin tek alan cevabını çözer. Model öneri yok dediyse `None` döner. Kurala uymayan cevap `OneriGecersiz` verir.

    Mevcut değerle aynı öneri de atılır: kullanıcıya yeni bir şey söylemez.
    """
    if not isinstance(yapi, dict) or not isinstance(yapi.get("oneri_var"), bool):
        raise OneriGecersiz(HATA_BICIM)
    if not yapi["oneri_var"]:
        return None
    deger = deger_dogrula(tanim, yapi.get("deger"))
    neden = _neden(yapi.get("neden"))
    if mevcut is not None and deger == mevcut:
        raise OneriGecersiz(HATA_AYNI)
    return {"deger": deger, "neden": neden}


def form_onerilerini_coz(alanlar: dict, yapi, mevcutlar: dict | None = None) -> tuple[list, list]:
    """Modelin form cevabını alan alan çözer. `(geçerli öneriler, atılanlar)` döner.

    Bir alanın önerisi kurala uymazsa yalnız o alan atılır. Öteki alanların önerisi kalır.
    Cevabın kendisi nesne değilse hepsi atılır ve `OneriGecersiz` verilir.
    """
    if not isinstance(yapi, dict):
        raise OneriGecersiz(HATA_BICIM)
    mevcutlar = mevcutlar or {}
    gecerli, atilan = [], []
    for ad, tanim in alanlar.items():
        try:
            oneri = oneriyi_coz(tanim, yapi.get(ad), mevcutlar.get(ad))
        except OneriGecersiz as hata:
            atilan.append({"alan": ad, "kod": hata.kod})
            continue
        if oneri:
            gecerli.append({"alan": ad, **oneri})
    return gecerli, atilan


def gorunen_deger(tanim: dict, deger) -> str:
    """Değerin ekranda yazan hali. Seçimde seçeneğin adı, evet-hayırda “Evet” ya da “Hayır” yazar."""
    if isinstance(deger, bool):
        return "Evet" if deger else "Hayır"
    etiketler = tanim.get("x-etiketler") or {}
    if isinstance(deger, str) and deger in etiketler:
        return str(etiketler[deger])
    if isinstance(deger, float) and deger == int(deger):
        return str(int(deger))
    return str(deger)
