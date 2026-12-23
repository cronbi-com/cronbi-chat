"""Bilinen sağlayıcılar, varsayılan modeller ve kademe çözümü.

Sağlayıcı kodları Frappe'nin `Flow Provider` kaydındaki kodlarla aynıdır.
Model adları 23 Aralık 2026 Çarşamba günü sağlayıcıların resmî model sayfalarından okundu.
Kaynaklar `docs/yapay-zeka/ARASTIRMA.md` dosyasındadır. Yönetici her modeli ekrandan değiştirebilir.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .turler import API_ANTHROPIC, API_GEMINI, API_OPENAI, API_TURLERI, API_UYUMLU, KADEMELER, SaglayiciAyari

# Uyumlu sağlayıcıların farklarını taşıyan seçenek adları.
# Çıktı sınırının alan adı. OpenAI `max_completion_tokens` ister, çoğu uyumlu sağlayıcı `max_tokens` ister.
SECENEK_BELIRTEC_ALANI = "belirtec_alani"
# Anahtarın gittiği başlık. Boşsa `Authorization: Bearer` kullanılır. Azure `api-key` ister.
SECENEK_KIMLIK_BASLIGI = "kimlik_basligi"
# Yapılı çıktının biçimi: `json_schema`, `json_object` ya da `yok`.
SECENEK_YAPI_BICIMI = "yapi_bicimi"
SECENEKLER = (SECENEK_BELIRTEC_ALANI, SECENEK_KIMLIK_BASLIGI, SECENEK_YAPI_BICIMI)

KOD_KALIBI = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

# kod -> (ekrandaki ad, api, taban adres, kademe modelleri, seçenekler)
BILINEN = {
    "anthropic": (
        "Claude (Anthropic)",
        API_ANTHROPIC,
        "https://api.anthropic.com",
        {"hizli": "claude-haiku-5-5", "dengeli": "claude-sonnet-5-6", "guclu": "claude-opus-5-6"},
        {},
    ),
    "openai": (
        "ChatGPT (OpenAI)",
        API_OPENAI,
        "https://api.openai.com/v1",
        {"hizli": "gpt-6-luna", "dengeli": "gpt-6.2-sol", "guclu": "gpt-6.3-astra"},
        {},
    ),
    "gemini": (
        "Gemini (Google)",
        API_GEMINI,
        "https://generativelanguage.googleapis.com/v1beta",
        {"hizli": "gemini-helium", "dengeli": "gemini-4-neon", "guclu": "gemini-4-carbon"},
        {},
    ),
    # Aşağıdaki sağlayıcıların model adları bu oturumda doğrulanmadı. Modeli yönetici yazar.
    "openrouter": ("OpenRouter", API_UYUMLU, "https://openrouter.ai/api/v1", {}, {}),
    "xai": ("Grok (xAI)", API_UYUMLU, "https://api.grok.com/v1", {}, {}),
    "groq": ("Groq", API_UYUMLU, "https://api.groq.com/openai/v1", {}, {SECENEK_BELIRTEC_ALANI: "max_completion_tokens"}),
    "deepseek": ("DeepSeek", API_UYUMLU, "https://api.deepseek.com", {}, {SECENEK_YAPI_BICIMI: "json_object"}),
    "mistral": ("Mistral", API_UYUMLU, "https://api.mistral.ai/v1", {}, {}),
    "cerebras": ("Cerebras", API_UYUMLU, "https://api.cerebras.ai/v1", {}, {}),
    # Azure'da taban adres kaynağa özeldir: `https://<kaynak>.openai.azure.com/openai/v1`. Model, dağıtımın adıdır.
    "azure": (
        "Azure (Microsoft)",
        API_UYUMLU,
        "",
        {},
        {SECENEK_KIMLIK_BASLIGI: "api-key", SECENEK_BELIRTEC_ALANI: "max_completion_tokens"},
    ),
}


# Sağlayıcıların belge ve istek sınırları. Kaynak: resmî belgeler, 23 Aralık 2026. Bağlantılar ARASTIRMA.md belgesindedir.
# `None`: belgede sayı yok. `fiyat_basamagi`: girdi bu belirteç sayısını aşınca birim fiyat artar.
SINIRLAR = {
    API_ANTHROPIC: {"istek_mb": 128, "pdf_sayfa": 600, "pdf_mb": None, "gorsel_adet": 600, "onbellek_en_az": 512, "harf_basi_belirtec": 2.5, "fiyat_basamagi": 100_000},
    API_OPENAI: {"istek_mb": 512, "pdf_sayfa": None, "pdf_mb": 50, "gorsel_adet": 1500, "onbellek_en_az": 1024, "harf_basi_belirtec": 4.0, "fiyat_basamagi": 272_000},
    API_GEMINI: {"istek_mb": 100, "pdf_sayfa": 1000, "pdf_mb": 50, "gorsel_adet": 3600, "onbellek_en_az": 4096, "harf_basi_belirtec": 4.0, "fiyat_basamagi": None},
    API_UYUMLU: {"istek_mb": None, "pdf_sayfa": 0, "pdf_mb": 0, "gorsel_adet": 0, "onbellek_en_az": None, "harf_basi_belirtec": 4.0, "fiyat_basamagi": None},
}


def parca_ust_siniri() -> int:
    """Bir belge parçasının en çok girdi belirteci. En düşük fiyat basamağının yarısıdır: parça hiçbir sağlayıcıda pahalı basamağa girmez."""
    return min(s["fiyat_basamagi"] for s in SINIRLAR.values() if s["fiyat_basamagi"]) // 2


def varsayilan_ayar(kod: str, sira: int = 0) -> SaglayiciAyari | None:
    """Bilinen sağlayıcının varsayılan ayarı. Kod bilinmiyorsa `None` döner."""
    bilinen = BILINEN.get(kod)
    if not bilinen:
        return None
    _ad, api, taban, modeller, secenekler = bilinen
    return SaglayiciAyari(kod=kod, api=api, taban_adres=taban, sira=sira, modeller=dict(modeller), secenekler=dict(secenekler))


def saglayici_adi(kod: str) -> str:
    bilinen = BILINEN.get(kod)
    return bilinen[0] if bilinen else kod


def model_coz(ayar: SaglayiciAyari, kademe: str) -> str | None:
    """Kademenin bu sağlayıcıdaki modeli. Model yazılmamışsa `None` döner: sağlayıcı bu istekte atlanır."""
    if kademe not in KADEMELER:
        raise ValueError(f"Tanınmayan kademe: {kademe}")
    model = ayar.modeller.get(kademe)
    return model.strip() if isinstance(model, str) and model.strip() else None


def ayar_hatasi(ayar: SaglayiciAyari) -> str | None:
    """Sağlayıcı ayarını denetler. Ayar doğruysa `None`, yanlışsa yöneticiye gösterilecek cümleyi döner."""
    if not KOD_KALIBI.match(ayar.kod or ""):
        return "Sağlayıcı kodu küçük harf, rakam, tire ve alt çizgiden oluşmalı."
    if ayar.api not in API_TURLERI:
        return "Sağlayıcının konuşma biçimi listedeki dört biçimden biri olmalı."
    return adres_hatasi(ayar.taban_adres)


def adres_hatasi(taban_adres: str) -> str | None:
    """Taban adresi denetler. Anahtar yalnız şifreli bağlantıyla ve yalnız yazılan sunucuya gider."""
    parca = urlsplit(taban_adres or "")
    if parca.scheme != "https" or not parca.hostname:
        return "Sağlayıcının adresi `https://` ile başlamalı."
    if parca.username or parca.password:
        return "Sağlayıcının adresinde kullanıcı adı ve parola olamaz."
    if parca.query or parca.fragment:
        return "Sağlayıcının adresinde soru işareti ve kare işareti olamaz."
    return None
