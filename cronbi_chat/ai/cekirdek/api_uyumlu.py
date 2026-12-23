"""Chat Completions eşlemesi: OpenAI uyumlu adresler.

OpenRouter, Grok, Groq, DeepSeek, Mistral, Cerebras, Azure ve özel adresler bu biçimle konuşur.
Sağlayıcıların farkları `SaglayiciAyari.secenekler` alanındadır. Seçenek adları `saglayicilar.py` dosyasındadır.
"""

from __future__ import annotations

import json

from . import hatalar
from .hatalar import SaglayiciHatasi, Siniflama
from .saglayicilar import SECENEK_BELIRTEC_ALANI, SECENEK_KIMLIK_BASLIGI, SECENEK_YAPI_BICIMI
from .siniflandir import siniflandir
from .turler import (
    API_UYUMLU,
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

YOL = "/chat/completions"
BITISLER = {"stop": BITIS_TAMAM, "length": BITIS_KESILDI, "tool_calls": BITIS_ARAC, "content_filter": BITIS_REDDEDILDI}


def _mesajlar(m) -> list:
    if m.rol == ROL_ASISTAN:
        if m.ham and m.ham.get("api") == API_UYUMLU:
            return [m.ham["icerik"]]
        ileti: dict = {"role": "assistant", "content": m.metin or None}
        if m.arac_cagrilari:
            ileti["tool_calls"] = [
                {"id": c.kimlik, "type": "function", "function": {"name": c.ad, "arguments": json.dumps(c.girdi, ensure_ascii=False)}}
                for c in m.arac_cagrilari
            ]
        return [ileti]
    iletiler = []
    if m.rol == ROL_ARAC:
        iletiler += [{"role": "tool", "tool_call_id": s.cagri_kimligi, "content": s.icerik} for s in m.arac_sonuclari]
    if m.metin:
        iletiler.append({"role": "user", "content": m.metin})
    return iletiler


def istek_kur(ayar: SaglayiciAyari, model: str, istek: Istek, key_degeri: str) -> tuple:
    kimlik_basligi = ayar.secenekler.get(SECENEK_KIMLIK_BASLIGI)
    secret_basliklar = {"content-type": "application/json"}
    if kimlik_basligi:
        secret_basliklar[kimlik_basligi] = key_degeri
    else:
        secret_basliklar["Authorization"] = f"Bearer {key_degeri}"
    mesajlar = [{"role": "system", "content": istek.sistem}] if istek.sistem else []
    for m in istek.mesajlar:
        mesajlar += _mesajlar(m)
    govde: dict = {"model": model, "messages": mesajlar}
    govde[ayar.secenekler.get(SECENEK_BELIRTEC_ALANI) or "max_tokens"] = istek.en_cok_belirtec
    if istek.araclar:
        govde["tools"] = [
            {"type": "function", "function": {"name": a.ad, "description": a.aciklama, "parameters": a.sema}} for a in istek.araclar
        ]
    if istek.yapi is not None:
        bicim = ayar.secenekler.get(SECENEK_YAPI_BICIMI) or "json_schema"
        if bicim == "json_schema":
            govde["response_format"] = {"type": "json_schema", "json_schema": {"name": istek.yapi_adi, "strict": True, "schema": istek.yapi}}
        elif bicim == "json_object":
            govde["response_format"] = {"type": "json_object"}
    return ayar.taban_adres.rstrip("/") + YOL, secret_basliklar, govde


def yanit_coz(govde: dict, istek: Istek) -> Yanit:
    secenek = govde["choices"][0]
    if isinstance(secenek.get("error"), dict):
        # Sağlayıcı hatayı 200 yanıtının içinde bildirdi. Hata kodu HTTP durum kodu gibi okunur.
        kod = secenek["error"].get("code")
        durum = kod if isinstance(kod, int) else 500
        raise SaglayiciHatasi(siniflandir(API_UYUMLU, durum, {}, json.dumps({"error": secenek["error"]}), 0.0), durum_kodu=durum)
    ileti = secenek.get("message") or {}
    metin = ileti.get("content") if isinstance(ileti.get("content"), str) else ""
    cagrilar = tuple(
        AracCagrisi(kimlik=c["id"], ad=c["function"]["name"], girdi=json.loads(c["function"].get("arguments") or "{}"))
        for c in ileti.get("tool_calls") or []
    )
    if ileti.get("refusal"):
        bitis, metin = BITIS_REDDEDILDI, metin or str(ileti["refusal"])
    else:
        bitis = BITISLER.get(secenek.get("finish_reason"), BITIS_ARAC if cagrilar else BITIS_TAMAM)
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
        kullanim=Kullanim(girdi=int(k.get("prompt_tokens") or 0), cikti=int(k.get("completion_tokens") or 0)),
        ham={"api": API_UYUMLU, "icerik": ileti},
    )
