"""Gemini Interactions API eşlemesi.

Google yeni işler için Interactions API'yi önerir. Eski `generateContent` yolu kullanılmaz.
Seçimin nedeni hata kodlarıdır: bu API dakikalık sınırı (`rate_limit_exceeded`) ve günlük kotayı (`quota_exceeded`) ayırır.
Eski yol ikisini tek kodla bildirir.

`store: false` gönderilir: Google konuşmayı saklamaz. Bu durumda konuşma her istekte baştan gönderilir.
Araç döngüsünde modelin bütün adımları sırası bozulmadan geri gönderilir. Düşünme adımları da geri gider.
Anahtar `x-goog-api-key` başlığıyla gider, adrese yazılmaz.
"""

from __future__ import annotations

import base64
import json

from . import hatalar
from .hatalar import SaglayiciHatasi, Siniflama
from .siniflandir import gemini_kod_sinifi
from .turler import (
    API_GEMINI,
    EK_PDF,
    BITIS_ARAC,
    BITIS_KESILDI,
    BITIS_TAMAM,
    ROL_ARAC,
    ROL_ASISTAN,
    AracCagrisi,
    Istek,
    Kullanim,
    SaglayiciAyari,
    Yanit,
)

YOL = "/interactions"


def _adimlar(m) -> list:
    if m.rol == ROL_ASISTAN:
        if m.ham and m.ham.get("api") == API_GEMINI:
            return list(m.ham["icerik"])
        adimlar = [{"type": "model_output", "content": [{"type": "text", "text": m.metin}]}] if m.metin else []
        adimlar += [{"type": "function_call", "id": c.kimlik, "name": c.ad, "arguments": c.girdi} for c in m.arac_cagrilari]
        return adimlar
    adimlar = []
    if m.rol == ROL_ARAC:
        for s in m.arac_sonuclari:
            adim = {"type": "function_result", "name": s.ad, "call_id": s.cagri_kimligi, "result": s.icerik}
            if s.hata:
                adim["is_error"] = True
            adimlar.append(adim)
    if m.ekler:
        icerik = [
            {"type": "document" if ek.tur == EK_PDF else "image", "data": base64.b64encode(ek.veri).decode(), "mime_type": ek.mime}
            for ek in m.ekler
        ]
        if m.metin:
            icerik.append({"type": "text", "text": m.metin})
        adimlar.append({"type": "user_input", "content": icerik})
    elif m.metin:
        adimlar.append({"type": "user_input", "content": m.metin})
    return adimlar


def istek_kur(ayar: SaglayiciAyari, model: str, istek: Istek, key_degeri: str) -> tuple:
    secret_basliklar = {"x-goog-api-key": key_degeri, "content-type": "application/json"}
    govde: dict = {"model": model, "store": False}
    if istek.sistem:
        govde["system_instruction"] = istek.sistem
    govde["input"] = [adim for m in istek.mesajlar for adim in _adimlar(m)]
    govde["generation_config"] = {"max_output_tokens": istek.en_cok_belirtec}
    if istek.araclar:
        govde["tools"] = [{"type": "function", "name": a.ad, "description": a.aciklama, "parameters": a.sema} for a in istek.araclar]
    if istek.yapi is not None:
        govde["response_format"] = {"type": "text", "mime_type": "application/json", "schema": istek.yapi}
    return ayar.taban_adres.rstrip("/") + YOL, secret_basliklar, govde


def yanit_coz(govde: dict, istek: Istek) -> Yanit:
    durum = govde.get("status")
    if durum in ("failed", "cancelled"):
        kod = next((h.get("code") for h in govde.get("errors") or [] if isinstance(h, dict)), None)
        raise SaglayiciHatasi(Siniflama(gemini_kod_sinifi(kod if isinstance(kod, str) else "") or hatalar.SUNUCU_HATASI))
    adimlar = govde["steps"]
    metin = "".join(
        parca.get("text", "")
        for adim in adimlar
        if adim.get("type") == "model_output"
        for parca in adim.get("content") or []
        if parca.get("type") == "text"
    )
    cagrilar = tuple(
        AracCagrisi(kimlik=a["id"], ad=a["name"], girdi=a.get("arguments") or {}) for a in adimlar if a.get("type") == "function_call"
    )
    if cagrilar:
        bitis = BITIS_ARAC
    elif durum == "completed":
        bitis = BITIS_TAMAM
    else:
        # `incomplete`: çıktı sınırı doldu. Cevap yarımdır.
        bitis = BITIS_KESILDI
    yapi = None
    if istek.yapi is not None and bitis == BITIS_TAMAM:
        try:
            yapi = json.loads(metin)
        except ValueError:
            raise SaglayiciHatasi(Siniflama(hatalar.YANIT_BOZUK)) from None
    k = govde.get("usage") or {}
    return Yanit(
        metin=metin,
        arac_cagrilari=cagrilar,
        yapi=yapi,
        bitis=bitis,
        kullanim=Kullanim(
            girdi=int(k.get("total_input_tokens") or 0),
            # Düşünme belirteçleri çıktıdan ayrı sayılır ve çıktı gibi ücretlenir.
            cikti=int(k.get("total_output_tokens") or 0) + int(k.get("total_thought_tokens") or 0),
            onbellek_okuma=int(k.get("total_cached_tokens") or 0),
        ),
        ham={"api": API_GEMINI, "icerik": adimlar},
    )
