"""Sağlayıcı hatasını sınıflandırır.

Girdi HTTP durum kodu, başlıklar ve gövdedir. Çıktı hata sınıfı, bekleme süresi ve kotanın yenilenme anıdır.
Her kuralın kaynağı `docs/yapay-zeka/ARASTIRMA.md` dosyasındaki sınıflandırma tablosudur.
Gövdedeki secret_ileti sınıfı bulmak için okunur, hiçbir yere kaydedilmez.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from . import hatalar as h
from .hatalar import Siniflama
from .turler import API_ANTHROPIC, API_GEMINI, API_TURLERI

# OpenAI'nin kota, bakiye ve harcama sınırı kodları. Bu hatalar yeniden denemeyle geçmez.
OPENAI_KOTA_KODLARI = frozenset(
    {
        "insufficient_quota",
        "credit_balance_exhausted",
        "billing_not_active",
        "organization_spend_limit_exceeded",
        "project_spend_limit_exceeded",
        "api_key_spend_limit_exceeded",
        "organization_usage_limit_exceeded",
    }
)
# Uyumlu sağlayıcılar kodu yazmayabilir. 429 iletisinde bu sözler varsa hata bakiye hatasıdır.
# Liste dardır: "billing" gibi genel bir söz dakikalık sınır iletisinde de geçer ve iyi anahtarı kapatırdı.
BAKIYE_SOZLERI = ("insufficient_quota", "insufficient balance", "insufficient credit", "credit balance")
ANTHROPIC_KOTA_KODLARI = ("enforced_spend_limit_reached", "contract_spend_limit_reached")
GEMINI_ENGEL_KODLARI = frozenset(
    {"safety", "recitation", "language", "prohibited_content", "spii", "blocklist", "content_blocked", "jailbreak"}
)
# Gemini günlük kotayı Pasifik saatiyle gece yarısı yeniler. Yaz saatinde bu an 07.00, kış saatinde 08.00 (UTC) olur.
# Güvenli an 08.00 (UTC) seçildi: anahtar en çok bir saat geç denenir, erken denenmez.
GEMINI_YENILENME_SAATI = 8


def _govde(secret_metin: str) -> dict:
    try:
        secret_cozulen = json.loads(secret_metin) if secret_metin else {}
    except ValueError:
        return {}
    return secret_cozulen if isinstance(secret_cozulen, dict) else {}


def _hata_alani(secret_govde: dict) -> dict:
    """Gövdedeki `error` nesnesi. Bazı sağlayıcılar `error` alanına düz metin yazar."""
    secret_hata = secret_govde.get("error")
    if isinstance(secret_hata, dict):
        return secret_hata
    if isinstance(secret_hata, str):
        return {"message": secret_hata}
    return {}


def _metin(deger) -> str:
    return deger if isinstance(deger, str) else ""


def _saniye(deger) -> float | None:
    try:
        sayi = float(deger)
    except (TypeError, ValueError):
        return None
    return sayi if sayi >= 0 else None


def bekleme_oku(basliklar: dict, simdi: float) -> float | None:
    """Sağlayıcının bildirdiği bekleme. Birimi saniyedir. Bildirim yoksa ya da bozuksa `None` döner.

    Önce `retry-after-ms`, sonra `retry-after` okunur. `retry-after` saniye ya da HTTP tarihi olabilir.
    """
    if basliklar.get("retry-after-ms") is not None:
        ms = _saniye(basliklar.get("retry-after-ms"))
        return ms / 1000 if ms is not None else None
    ham = basliklar.get("retry-after")
    if ham is None:
        return None
    try:
        # Sayı ise saniyedir.
        return _saniye(float(ham))
    except (TypeError, ValueError):
        pass
    try:
        an = parsedate_to_datetime(str(ham))
    except (TypeError, ValueError):
        return None
    if an.tzinfo is None:
        an = an.replace(tzinfo=timezone.utc)
    return max(0.0, an.timestamp() - simdi)


def _anthropic_kova_beklemesi(basliklar: dict, simdi: float) -> float | None:
    """Biten kovanın yenilenme anına kadar kalan süre. Yalnız `remaining` değeri 0 olan kovaya bakılır."""
    en_gec = None
    for kova in ("requests", "tokens", "input-tokens", "output-tokens"):
        if str(basliklar.get(f"anthropic-ratelimit-{kova}-remaining", "")).strip() != "0":
            continue
        ham = str(basliklar.get(f"anthropic-ratelimit-{kova}-reset", ""))
        try:
            an = datetime.fromisoformat(ham.replace("Z", "+00:00"))
        except ValueError:
            continue
        if an.tzinfo is None:
            an = an.replace(tzinfo=timezone.utc)
        kalan = an.timestamp() - simdi
        en_gec = kalan if en_gec is None else max(en_gec, kalan)
    return max(0.0, en_gec) if en_gec is not None else None


def _sonraki_ay_basi(simdi: float) -> float:
    an = datetime.fromtimestamp(simdi, tz=timezone.utc)
    yil, ay = (an.year + 1, 1) if an.month == 12 else (an.year, an.month + 1)
    return datetime(yil, ay, 1, tzinfo=timezone.utc).timestamp()


def _sonraki_gemini_yenilenmesi(simdi: float) -> float:
    an = datetime.fromtimestamp(simdi, tz=timezone.utc)
    hedef = an.replace(hour=GEMINI_YENILENME_SAATI, minute=0, second=0, microsecond=0)
    if hedef <= an:
        hedef += timedelta(days=1)
    return hedef.timestamp()


def _sunucu_tarafi(durum: int) -> str:
    """Ortak kural: gövdeden sınıf çıkmadıysa durum koduna bakılır."""
    if durum in (408, 504):
        return h.ZAMAN_ASIMI
    if durum in (502, 503, 529, 498):
        return h.ASIRI_YUK
    return h.SUNUCU_HATASI


def _anthropic(durum: int, basliklar: dict, secret_govde: dict, simdi: float) -> Siniflama:
    secret_hata = _hata_alani(secret_govde)
    tur = _metin(secret_hata.get("type"))
    secret_ileti = _metin(secret_hata.get("message"))
    secret_ayrinti = secret_hata.get("details") if isinstance(secret_hata.get("details"), dict) else {}
    kod = _metin(secret_ayrinti.get("error_code"))

    # Biten bakiyenin durum kodu belgede yazmıyor. Bu yüzden önce iletiye bakılır.
    if "credit balance is too low" in secret_ileti or durum == 402 or tur == "billing_error":
        return Siniflama(h.KOTA_BITTI)
    if secret_ileti.startswith("You have reached your specified"):
        # Kendi koyduğunuz harcama sınırı aylıktır. Yenilenme anı belgede açık yazmıyor: ay başında bir kez yeniden denenir.
        return Siniflama(h.KOTA_BITTI, sifirlanma=_sonraki_ay_basi(simdi))
    if durum == 429:
        if kod in ANTHROPIC_KOTA_KODLARI:
            # Kullanım kademesinin aylık sınırı ayın ilk günü 00.00'da (UTC) yenilenir.
            yenilenme = _sonraki_ay_basi(simdi) if kod == "enforced_spend_limit_reached" else None
            return Siniflama(h.KOTA_BITTI, sifirlanma=yenilenme)
        bekleme = bekleme_oku(basliklar, simdi)
        if bekleme is None:
            bekleme = _anthropic_kova_beklemesi(basliklar, simdi)
        return Siniflama(h.KISA_SINIR, bekleme=bekleme)
    if durum == 401:
        if secret_ileti.startswith("CORS requests are not allowed"):
            return Siniflama(h.ISTEK_HATALI)
        return Siniflama(h.ANAHTAR_GECERSIZ)
    if durum in (403, 404):
        return Siniflama(h.IZIN_YA_DA_MODEL)
    if durum == 413:
        return Siniflama(h.ISTEK_BUYUK)
    if tur == "overloaded_error":
        return Siniflama(h.ASIRI_YUK, bekleme=bekleme_oku(basliklar, simdi))
    if tur == "timeout_error":
        return Siniflama(h.ZAMAN_ASIMI)
    if durum >= 500 or durum in (408, 409):
        return Siniflama(_sunucu_tarafi(durum), bekleme=bekleme_oku(basliklar, simdi))
    if "prompt is too long" in secret_ileti:
        return Siniflama(h.BAGLAM_UZUN)
    return Siniflama(h.ISTEK_HATALI)


def _openai_ailesi(durum: int, basliklar: dict, secret_govde: dict, simdi: float) -> Siniflama:
    secret_hata = _hata_alani(secret_govde)
    # OpenRouter kodu sayı olarak yazar. Sayı kod bu kurallarda kullanılmaz.
    kod = _metin(secret_hata.get("code"))
    tur = _metin(secret_hata.get("type"))
    # Yalnız hata iletisine bakılır. Ham gövde geri yazılmış müşteri metni taşıyabilir.
    secret_ileti = _metin(secret_hata.get("message")).lower()

    if durum == 402:
        return Siniflama(h.KOTA_BITTI)
    if durum == 429:
        kota = kod in OPENAI_KOTA_KODLARI or tur in OPENAI_KOTA_KODLARI or kod.endswith("_spend_limit_exceeded")
        # `x-ratelimit-reset-*` başlıkları okunmaz. OpenAI belgesi bu başlıklarla yeniden deneme planlamayı yasaklar.
        bekleme = bekleme_oku(basliklar, simdi)
        # Sağlayıcı bekleme süresi bildirdiyse sınır kısadır. İletideki sözler o zaman kota sayılmaz.
        if kota or (bekleme is None and any(soz in secret_ileti for soz in BAKIYE_SOZLERI)):
            return Siniflama(h.KOTA_BITTI)
        return Siniflama(h.KISA_SINIR, bekleme=bekleme)
    if durum == 401:
        return Siniflama(h.ANAHTAR_GECERSIZ)
    if durum in (403, 404):
        return Siniflama(h.IZIN_YA_DA_MODEL)
    if durum == 413:
        return Siniflama(h.ISTEK_BUYUK)
    if durum >= 500 or durum in (408, 409, 498):
        sinif = h.ASIRI_YUK if kod == "server_is_overloaded" else _sunucu_tarafi(durum)
        return Siniflama(sinif, bekleme=bekleme_oku(basliklar, simdi))
    if kod == "context_length_exceeded":
        return Siniflama(h.BAGLAM_UZUN)
    if kod == "content_filter":
        return Siniflama(h.ICERIK_ENGELLENDI)
    # xAI yanlış anahtarı 400 ile de bildirir.
    if "api key" in secret_ileti and any(soz in secret_ileti for soz in ("incorrect", "invalid")):
        return Siniflama(h.ANAHTAR_GECERSIZ)
    return Siniflama(h.ISTEK_HATALI)


def _gemini_suresi(metin) -> float | None:
    """`34s` biçimindeki süreyi okur."""
    eslesme = re.fullmatch(r"\s*(\d+(?:\.\d+)?)s\s*", _metin(metin))
    return float(eslesme.group(1)) if eslesme else None


def gemini_kodu(secret_hata: dict) -> str:
    """Gemini'nin iki gövde biçimindeki secret_hata adını küçük harfle döner.

    Yeni biçimde `code` bir addır: `rate_limit_exceeded`. Eski biçimde `code` sayı, `status` addır: `RESOURCE_EXHAUSTED`.
    """
    return (_metin(secret_hata.get("code")) or _metin(secret_hata.get("status"))).lower()


def gemini_kod_sinifi(kod: str) -> str | None:
    """Gövdesinde secret_hata kodu taşıyan başarısız Gemini cevabının sınıfı. Kod tanınmıyorsa `None` döner."""
    if kod in GEMINI_ENGEL_KODLARI:
        return h.ICERIK_ENGELLENDI
    return {
        "rate_limit_exceeded": h.KISA_SINIR,
        "too_many_requests": h.KISA_SINIR,
        "quota_exceeded": h.KOTA_BITTI,
        "payment_required": h.KOTA_BITTI,
        "authentication": h.ANAHTAR_GECERSIZ,
        "permission_denied": h.IZIN_YA_DA_MODEL,
        "model_not_found": h.IZIN_YA_DA_MODEL,
        "not_found": h.IZIN_YA_DA_MODEL,
        "failed_precondition": h.IZIN_YA_DA_MODEL,
        "service_unavailable": h.ASIRI_YUK,
        "deadline_exceeded": h.ZAMAN_ASIMI,
        "api_error": h.SUNUCU_HATASI,
        "invalid_request": h.ISTEK_HATALI,
    }.get(kod)


def _gemini(durum: int, basliklar: dict, secret_govde: dict, simdi: float) -> Siniflama:
    secret_hata = _hata_alani(secret_govde)
    kod = gemini_kodu(secret_hata)
    secret_ileti = _metin(secret_hata.get("message"))
    secret_ayrintilar = [a for a in secret_hata.get("details") if isinstance(a, dict)] if isinstance(secret_hata.get("details"), list) else []
    nedenler = {_metin(a.get("reason")) for a in secret_ayrintilar}

    if kod in GEMINI_ENGEL_KODLARI:
        return Siniflama(h.ICERIK_ENGELLENDI)
    if durum == 401 or kod == "authentication" or "API_KEY_INVALID" in nedenler or "API key not valid" in secret_ileti:
        return Siniflama(h.ANAHTAR_GECERSIZ)
    if durum == 403 and "reported as leaked" in secret_ileti:
        return Siniflama(h.ANAHTAR_GECERSIZ)
    if durum == 402 or kod == "payment_required":
        return Siniflama(h.KOTA_BITTI)
    if durum == 429:
        if kod == "quota_exceeded":
            return Siniflama(h.KOTA_BITTI, sifirlanma=_sonraki_gemini_yenilenmesi(simdi))
        bekleme = bekleme_oku(basliklar, simdi)
        if bekleme is None:
            sureler = [s for s in (_gemini_suresi(a.get("retryDelay")) for a in secret_ayrintilar) if s is not None]
            bekleme = max(sureler) if sureler else None
        return Siniflama(h.KISA_SINIR, bekleme=bekleme)
    if durum in (403, 404) or kod == "failed_precondition":
        return Siniflama(h.IZIN_YA_DA_MODEL)
    if durum == 413:
        return Siniflama(h.ISTEK_BUYUK)
    if durum >= 500 or durum in (408, 409, 499):
        return Siniflama(_sunucu_tarafi(durum), bekleme=bekleme_oku(basliklar, simdi))
    return Siniflama(h.ISTEK_HATALI)


def siniflandir(api: str, durum: int, basliklar: dict, secret_metin: str, simdi: float) -> Siniflama:
    """Başarısız yanıtı sınıflandırır. `basliklar` küçük harfli adlarla verilir."""
    if api not in API_TURLERI:
        raise ValueError(f"Tanınmayan konuşma biçimi: {api}")
    secret_govde = _govde(secret_metin)
    if 300 <= durum < 400:
        # Yönlendirme izlenmez. Yönlendiren adres yanlış ayardır: sıradaki sağlayıcı denenir.
        sonuc = Siniflama(h.IZIN_YA_DA_MODEL)
    elif api == API_ANTHROPIC:
        sonuc = _anthropic(durum, basliklar, secret_govde, simdi)
    elif api == API_GEMINI:
        sonuc = _gemini(durum, basliklar, secret_govde, simdi)
    else:
        sonuc = _openai_ailesi(durum, basliklar, secret_govde, simdi)
    tekrar_yok = str(basliklar.get("x-should-retry", "")).strip().lower() == "false"
    return Siniflama(sonuc.sinif, sonuc.bekleme, sonuc.sifirlanma, tekrar_yok)
