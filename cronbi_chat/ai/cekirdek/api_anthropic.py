"""Anthropic Messages API eşlemesi. Sürüm başlığı `2026-10-21`.

Bu sürümde `temperature`, `top_p` ve `top_k` alanları 400 döndürür: hiçbiri gönderilmez.
Güncel modellerde düşünme kendiliğinden açıktır ve kapatılamaz: `thinking` alanı gönderilmez.
Düşünme `max_tokens` sınırına sayılır. Çabayı istek seçer: `output_config.effort`.
Güncel modeller zorla araç seçimini reddeder: `tool_choice` gönderilmez.
Yapılı çıktı `output_config.format` alanıyla istenir.
"""

from __future__ import annotations

import base64
import json
import re

from . import hatalar
from .hatalar import SaglayiciHatasi, Siniflama
from .turler import (
    API_ANTHROPIC,
    EK_PDF,
    BITIS_ARAC,
    BITIS_KESILDI,
    BITIS_REDDEDILDI,
    BITIS_TAMAM,
    ROL_ARAC,
    ROL_ASISTAN,
    AracCagrisi,
    Istek,
    Kullanim,
    SaglayiciAyari,
    Yanit,
)

SURUM_BASLIGI = "2026-10-21"
YOL = "/v1/messages"
# Bu eski modeller `effort` alanını 400 ile reddeder. Yönetici eski bir modeli elle yazabilir.
CABASIZ_MODEL = re.compile(r"claude-(?:3|haiku-4|sonnet-4-(?:0|2|5)|opus-4-(?:0|1|2))")

BITISLER = {
    "end_turn": BITIS_TAMAM,
    "stop_sequence": BITIS_TAMAM,
    "tool_use": BITIS_ARAC,
    "max_tokens": BITIS_KESILDI,
    # Girdi sığdı, çıktı bağlam penceresini doldurdu. Cevap yarımdır.
    "model_context_window_exceeded": BITIS_KESILDI,
    # Yalnız sunucu araçlarında görülür. Bu katman sunucu aracı kullanmaz.
    "pause_turn": BITIS_KESILDI,
    "refusal": BITIS_REDDEDILDI,
}


def _mesaj(m) -> dict:
    if m.rol == ROL_ASISTAN:
        if m.ham and m.ham.get("api") == API_ANTHROPIC:
            # Düşünme blokları imzalarıyla ve sırasıyla geri gitmek zorundadır.
            return {"role": "assistant", "content": m.ham["icerik"]}
        icerik = [{"type": "text", "text": m.metin}] if m.metin else []
        icerik += [{"type": "tool_use", "id": c.kimlik, "name": c.ad, "input": c.girdi} for c in m.arac_cagrilari]
        return {"role": "assistant", "content": icerik}
    icerik = []
    if m.rol == ROL_ARAC:
        # Araç sonuçları metinden önce gelir.
        for s in m.arac_sonuclari:
            blok = {"type": "tool_result", "tool_use_id": s.cagri_kimligi, "content": s.icerik}
            if s.hata:
                blok["is_error"] = True
            icerik.append(blok)
    # Belge ve görsel metinden önce gelir.
    for ek in m.ekler:
        tur = "document" if ek.tur == EK_PDF else "image"
        icerik.append({"type": tur, "source": {"type": "base64", "media_type": ek.mime, "data": base64.b64encode(ek.veri).decode()}})
    if m.metin:
        icerik.append({"type": "text", "text": m.metin})
    return {"role": "user", "content": icerik}


def istek_kur(ayar: SaglayiciAyari, model: str, istek: Istek, key_degeri: str) -> tuple:
    secret_basliklar = {"x-api-key": key_degeri, "anthropic-version": SURUM_BASLIGI, "content-type": "application/json"}
    govde: dict = {"model": model, "max_tokens": istek.cikti_tavani}
    if istek.sistem:
        govde["system"] = istek.sistem
    govde["messages"] = [_mesaj(m) for m in istek.mesajlar]
    if istek.araclar:
        govde["tools"] = [{"name": a.ad, "description": a.aciklama, "input_schema": a.sema} for a in istek.araclar]
    cikti_ayari = {} if CABASIZ_MODEL.search(model) else {"effort": istek.caba}
    if istek.yapi is not None:
        cikti_ayari["format"] = {"type": "json_schema", "schema": istek.yapi}
    if cikti_ayari:
        govde["output_config"] = cikti_ayari
    if istek.kullanici_izi:
        govde["metadata"] = {"user_id": istek.kullanici_izi}
    if istek.onbellek:
        # Otomatik önbellek. Ön ekin sırası araçlar, sistem metni ve mesajlardır. Kısa istemde alan etkisizdir, hata vermez.
        govde["cache_control"] = {"type": "ephemeral"}
    return ayar.taban_adres.rstrip("/") + YOL, secret_basliklar, govde


def yanit_coz(govde: dict, istek: Istek) -> Yanit:
    neden = govde.get("stop_reason")
    if neden == "schema_enforcement_failed":
        raise SaglayiciHatasi(Siniflama(hatalar.YANIT_BOZUK))
    # `content` alanı yoksa yanıt bozuktur.
    icerik = govde["content"]
    metin = "".join(b.get("text", "") for b in icerik if b.get("type") == "text")
    cagrilar = tuple(
        AracCagrisi(kimlik=b["id"], ad=b["name"], girdi=b.get("input") or {}) for b in icerik if b.get("type") == "tool_use"
    )
    bitis = BITISLER.get(neden, BITIS_ARAC if cagrilar else BITIS_TAMAM)
    yapi = None
    if istek.yapi is not None and bitis == BITIS_TAMAM:
        try:
            yapi = json.loads(metin)
        except ValueError:
            raise SaglayiciHatasi(Siniflama(hatalar.YANIT_BOZUK)) from None
    k = govde.get("usage") or {}
    okuma, yazma = int(k.get("cache_read_input_tokens") or 0), int(k.get("cache_creation_input_tokens") or 0)
    return Yanit(
        metin=metin,
        arac_cagrilari=cagrilar,
        yapi=yapi,
        bitis=bitis,
        kullanim=Kullanim(
            girdi=int(k.get("input_tokens") or 0) + okuma + yazma,
            cikti=int(k.get("output_tokens") or 0),
            onbellek_okuma=okuma,
            onbellek_yazma=yazma,
        ),
        ham={"api": API_ANTHROPIC, "icerik": icerik},
    )
