"""Gizlilik yardımcıları.

Adlandırma kuralı: anahtarı ya da anahtar içerebilen metni tutan her değişkenin adı `key_` ya da `secret_` ile başlar.
Frappe hata kaydında bu adlardaki değişkenlerin değerini gizler.
"""

from __future__ import annotations

import hashlib
import re

# Bu uzunluktan kısa değerde son dört harf gösterilmez.
SON_DORT_EN_AZ_UZUNLUK = 12
TEMIZ_METIN_EN_COK = 300
_ANAHTARA_BENZEYEN = re.compile(r"[A-Za-z0-9_\-\.]{20,}")


def son_dort(key_degeri: str) -> str:
    """Anahtarın ekranda gösterilen son dört harfi. Kısa değerde boş metin döner."""
    if not isinstance(key_degeri, str) or len(key_degeri) < SON_DORT_EN_AZ_UZUNLUK:
        return ""
    return key_degeri[-4:]


def temizle(secret_metin: str, key_degeri: str | None) -> str:
    """Metinden anahtarı ve anahtara benzeyen uzun dizileri siler. Sonucu kısaltır.

    Sağlayıcılar hata iletisinde anahtarın bir kısmını geri yazabilir.
    """
    temiz = secret_metin if isinstance(secret_metin, str) else ""
    if key_degeri:
        temiz = temiz.replace(key_degeri, "***")
    temiz = _ANAHTARA_BENZEYEN.sub("***", temiz)
    return temiz[:TEMIZ_METIN_EN_COK]


def kullanici_izi(kullanici: str | None, tuz: str) -> str | None:
    """Sağlayıcıya giden, kişiyi tanıtmayan kullanıcı izi. E-posta ya da ad sağlayıcıya gitmez."""
    if not kullanici:
        return None
    return hashlib.sha256(f"{tuz}:{kullanici}".encode()).hexdigest()[:32]
