"""Cevabı kimin ürettiğini söyleyen tek etiket: `kural` ya da `model`.

Her yapay zekâ özelliği cevabına bu etiketi koyar. Kurallı cevap hiçbir zaman `model` diye etiketlenmez.
Model yazamadıysa cevap kurallıdır ve `uretim_nedeni` nedenini tek yalın cümleyle söyler.
Özellik zaten yalnız kurallarla çalışıyorsa neden boştur: orada kural bir yedek değildir.

Asistan uçları eskiden `yapay_zeka` yazıyordu. Aynı anlam artık her yerde `model` adını taşır.
Eski adı isteyen istemci `X-Uretim-Surumu: 1` başlığını gönderir. Kural `eski_ad` işlevindedir.
"""

from __future__ import annotations

from . import hatalar

URETIM_KURAL = "kural"
URETIM_MODEL = "model"
URETIMLER = (URETIM_KURAL, URETIM_MODEL)
# Asistan uçlarının 1. sürümdeki değeri. Yalnız uyumluluk başlığıyla döner.
ESKI_MODEL_ADI = "yapay_zeka"
SURUM_BASLIGI = "X-Uretim-Surumu"
ESKI_SURUM = "1"

NEDEN_ANAHTAR_YOK = "anahtar-yok"
NEDEN_KAPALI = "kapali"
NEDEN_SINIR = "sinir-doldu"
NEDEN_DOGRULAMA = "dogrulama"
NEDEN_KULLANILAMIYOR = "kullanilamiyor"
NEDEN_REDDEDILDI = "istek-reddedildi"
NEDENLER = (NEDEN_ANAHTAR_YOK, NEDEN_KAPALI, NEDEN_SINIR, NEDEN_DOGRULAMA, NEDEN_KULLANILAMIYOR, NEDEN_REDDEDILDI)

NEDEN_CUMLELERI = {
    NEDEN_ANAHTAR_YOK: "Yapay zekâ bu sitede bağlı olmadığı için cevabı kurallar hazırladı.",
    NEDEN_KAPALI: "Yapay zekâ bu sitede kapalı olduğu için cevabı kurallar hazırladı.",
    NEDEN_SINIR: "Bugünkü yapay zekâ sınırı dolduğu için cevabı kurallar hazırladı.",
    NEDEN_DOGRULAMA: "Yapay zekânın cevabı denetimden geçmediği için cevabı kurallar hazırladı.",
    NEDEN_KULLANILAMIYOR: "Yapay zekâ şu anda yanıt veremediği için cevabı kurallar hazırladı.",
    NEDEN_REDDEDILDI: "Sağlayıcı isteği kabul etmediği için cevabı kurallar hazırladı.",
}

_KOD_NEDENI = {
    hatalar.KOD_AYAR_YOK: NEDEN_ANAHTAR_YOK,
    hatalar.KOD_KAPALI: NEDEN_KAPALI,
    hatalar.KOD_GUNLUK_SINIR_PROJE: NEDEN_SINIR,
    hatalar.KOD_GUNLUK_SINIR_KULLANICI: NEDEN_SINIR,
    hatalar.KOD_HEPSI_KULLANILAMAZ: NEDEN_KULLANILAMIYOR,
}


def neden_kodu(kod: str | None) -> str:
    """Katmanın kullanılamama kodunu kullanıcıya söylenen nedene çevirir. Tanınmayan kod "şu anda yanıt veremedi" olur."""
    if kod in _KOD_NEDENI:
        return _KOD_NEDENI[kod]
    if kod in hatalar.ISTEK_SINIFLARI:
        return NEDEN_REDDEDILDI
    return NEDEN_KULLANILAMIYOR


def neden(kod: str) -> dict:
    if kod not in NEDEN_CUMLELERI:
        raise ValueError(f"Tanınmayan neden: {kod}")
    return {"kod": kod, "cumle": NEDEN_CUMLELERI[kod]}


def kural_etiketi(neden_kodu_: str | None = None) -> dict:
    """Kurallı cevabın etiketi. `neden_kodu_` doluysa kural bir yedektir ve nedeni yanında yazar."""
    return {"uretim": URETIM_KURAL, "uretim_nedeni": neden(neden_kodu_) if neden_kodu_ else None}


def model_etiketi() -> dict:
    return {"uretim": URETIM_MODEL, "uretim_nedeni": None}


def tek_ad(deger: str | None) -> str:
    """Saklanan ya da gelen değeri tek ada çevirir. Eski `yapay_zeka` değeri `model` olur."""
    if deger == ESKI_MODEL_ADI:
        return URETIM_MODEL
    return deger if deger in URETIMLER else URETIM_KURAL


def eski_ad(deger: str | None, surum: str | None) -> str:
    """İstemcinin istediği sürüme göre değeri yazar.

    Başlık yoksa ya da değeri `1` değilse yeni ad döner: `kural` ya da `model`.
    Başlık `1` ise model cevabı eski adıyla döner: `yapay_zeka`. Kurallı cevabın adı iki sürümde de `kural` adıdır.
    """
    yeni = tek_ad(deger)
    if (surum or "").strip() == ESKI_SURUM and yeni == URETIM_MODEL:
        return ESKI_MODEL_ADI
    return yeni
