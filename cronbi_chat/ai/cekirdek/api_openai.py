"""OpenAI Responses API eşlemesi.

OpenAI yeni işler için Responses API'yi önerir. Araç çağrısı bazı güncel modellerde yalnız bu API'de çalışır.
`store: false` gönderilir: OpenAI konuşmayı saklamaz. Bu durumda akıl yürütme öğeleri şifreli gelir.
Araç döngüsünde bütün çıktı öğeleri sırası bozulmadan geri gönderilir.
Örnekleme alanları gönderilmez: akıl yürütme açıkken 400 döndürebilir.
"""

from __future__ import annotations

import base64
import json

from . import hatalar
from .hatalar import SaglayiciHatasi, Siniflama
from .turler import (
    API_OPENAI,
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

YOL = "/responses"
# Belgedeki en küçük çıktı sınırı.
EN_AZ_CIKTI = 16

BASARISIZ_KODLAR = {
    "rate_limit_exceeded": hatalar.KISA_SINIR,
    "server_error": hatalar.SUNUCU_HATASI,
    "invalid_prompt": hatalar.ISTEK_HATALI,
}


def _ogeler(m) -> list:
    if m.rol == ROL_ASISTAN:
        if m.ham and m.ham.get("api") == API_OPENAI:
            return list(m.ham["icerik"])
        ogeler = [{"role": "assistant", "content": m.metin}] if m.metin else []
        ogeler += [
            {"type": "function_call", "call_id": c.kimlik, "name": c.ad, "arguments": json.dumps(c.girdi, ensure_ascii=False)}
            for c in m.arac_cagrilari
        ]
        return ogeler
    ogeler = []
    if m.rol == ROL_ARAC:
        ogeler += [{"type": "function_call_output", "call_id": s.cagri_kimligi, "output": s.icerik} for s in m.arac_sonuclari]
    if m.ekler:
        icerik = []
        for ek in m.ekler:
            veri = f"data:{ek.mime};base64,{base64.b64encode(ek.veri).decode()}"
            icerik.append({"type": "input_file", "filename": ek.ad, "file_data": veri} if ek.tur == EK_PDF else {"type": "input_image", "image_url": veri})
        if m.metin:
            icerik.append({"type": "input_text", "text": m.metin})
        ogeler.append({"role": "user", "content": icerik})
    elif m.metin:
        ogeler.append({"role": "user", "content": m.metin})
    return ogeler


def istek_kur(ayar: SaglayiciAyari, model: str, istek: Istek, key_degeri: str) -> tuple:
    secret_basliklar = {"Authorization": f"Bearer {key_degeri}", "content-type": "application/json"}
    govde: dict = {"model": model}
    # GPT-6.2 ve sonrası `instructions` alanını girdinin sonuna ekler ve önbelleğe almaz.
    # Sistem metni bu yüzden ilk `developer` mesajı olarak gider: önbelleğin sabit ön eki olur.
    sistem = [{"role": "developer", "content": istek.sistem}] if istek.sistem else []
    govde["input"] = sistem + [oge for m in istek.mesajlar for oge in _ogeler(m)]
    govde["max_output_tokens"] = max(EN_AZ_CIKTI, istek.en_cok_belirtec)
    govde["store"] = False
    if istek.araclar:
        govde["tools"] = [{"type": "function", "name": a.ad, "description": a.aciklama, "parameters": a.sema} for a in istek.araclar]
    if istek.yapi is not None:
        govde["text"] = {"format": {"type": "json_schema", "name": istek.yapi_adi, "strict": True, "schema": istek.yapi}}
    return ayar.taban_adres.rstrip("/") + YOL, secret_basliklar, govde


def yanit_coz(govde: dict, istek: Istek) -> Yanit:
    durum = govde.get("status")
    if durum == "failed":
        kod = (govde.get("error") or {}).get("code")
        raise SaglayiciHatasi(Siniflama(BASARISIZ_KODLAR.get(kod, hatalar.SUNUCU_HATASI)))
    # `output` alanı yoksa yanıt bozuktur.
    cikti = govde["output"]
    metinler, cagrilar, ret = [], [], False
    for oge in cikti:
        if oge.get("type") == "function_call":
            cagrilar.append(AracCagrisi(kimlik=oge["call_id"], ad=oge["name"], girdi=json.loads(oge.get("arguments") or "{}")))
        elif oge.get("type") == "message":
            for parca in oge.get("content") or []:
                if parca.get("type") == "output_text":
                    metinler.append(parca.get("text", ""))
                elif parca.get("type") == "refusal":
                    ret = True
                    metinler.append(parca.get("refusal", ""))
    metin = "".join(metinler)
    if ret:
        bitis = BITIS_REDDEDILDI
    elif durum == "incomplete":
        neden = (govde.get("incomplete_details") or {}).get("reason")
        bitis = BITIS_REDDEDILDI if neden == "content_filter" else BITIS_KESILDI
    elif cagrilar:
        bitis = BITIS_ARAC
    else:
        bitis = BITIS_TAMAM
    yapi = None
    if istek.yapi is not None and bitis == BITIS_TAMAM:
        try:
            yapi = json.loads(metin)
        except ValueError:
            raise SaglayiciHatasi(Siniflama(hatalar.YANIT_BOZUK)) from None
    k = govde.get("usage") or {}
    return Yanit(
        metin=metin,
        arac_cagrilari=tuple(cagrilar),
        yapi=yapi,
        bitis=bitis,
        kullanim=Kullanim(
            girdi=int(k.get("input_tokens") or 0),
            cikti=int(k.get("output_tokens") or 0),
            onbellek_okuma=int((k.get("input_tokens_details") or {}).get("cached_tokens") or 0),
            onbellek_yazma=int((k.get("input_tokens_details") or {}).get("cache_write_tokens") or 0),
        ),
        ham={"api": API_OPENAI, "icerik": cikti},
    )
