"""Tek sağlayıcıya tek istek: isteği kurar, gönderir, hatayı sınıflandırır ve cevabı çözer.

Bu dosya anahtar seçmez ve durum tutmaz. O işler `havuz.py` dosyasındadır.
Sağlayıcının ham cevabı anahtarı geri yazabilir. Bu yüzden ham cevabı tutan değişkenin adı `secret_` ile başlar.
"""

from __future__ import annotations

import json
from dataclasses import replace

from . import api_anthropic, api_gemini, api_openai, api_uyumlu, hatalar, saglayicilar
from .hatalar import SaglayiciHatasi, Siniflama
from .siniflandir import siniflandir
from .tasima import TasimaHatasi, Tasiyici
from .turler import API_ANTHROPIC, API_GEMINI, API_OPENAI, API_UYUMLU, Istek, SaglayiciAyari, Yanit

BICIMLER = {
    API_ANTHROPIC: api_anthropic,
    API_OPENAI: api_openai,
    API_GEMINI: api_gemini,
    API_UYUMLU: api_uyumlu,
}
ISTEK_KIMLIGI_BASLIKLARI = ("request-id", "x-request-id")
# Belge ve görsel eki kabul eden konuşma biçimleri. Uyumlu biçimde ek gönderilmez.
EK_DESTEKLEYENLER = (API_ANTHROPIC, API_OPENAI, API_GEMINI)


def ek_destekler(api: str) -> bool:
    return api in EK_DESTEKLEYENLER


def cagir(ayar: SaglayiciAyari, model: str, istek: Istek, key_degeri: str, tasiyici: Tasiyici, simdi: float) -> Yanit:
    """İsteği gönderir. Başarısızlıkta `SaglayiciHatasi` verir. Hata yalnız sınıfı taşır."""
    bicim = BICIMLER.get(ayar.api)
    ekli = any(m.ekler for m in istek.mesajlar)
    if bicim is None or saglayicilar.adres_hatasi(ayar.taban_adres) or (ekli and not ek_destekler(ayar.api)):
        # Yanlış ayarla sağlayıcıya istek gitmez: anahtar şifresiz ya da yanlış adrese çıkmaz.
        raise SaglayiciHatasi(Siniflama(hatalar.ISTEK_HATALI))
    adres, secret_basliklar, govde = bicim.istek_kur(ayar, model, istek, key_degeri)
    tasima_turu = None
    secret_ham = None
    try:
        secret_ham = tasiyici.gonder(adres, secret_basliklar, govde, istek.sure_siniri)
    except TasimaHatasi as tasima_hatasi:
        tasima_turu = tasima_hatasi.tur
    if tasima_turu:
        raise SaglayiciHatasi(Siniflama(tasima_turu))
    istek_kimligi = next((secret_ham.basliklar[b] for b in ISTEK_KIMLIGI_BASLIKLARI if secret_ham.basliklar.get(b)), None)
    if not 200 <= secret_ham.durum < 300:
        siniflama = siniflandir(ayar.api, secret_ham.durum, secret_ham.basliklar, secret_ham.metin, simdi)
        raise SaglayiciHatasi(siniflama, durum_kodu=secret_ham.durum, istek_kimligi=istek_kimligi)
    bozuk = False
    yanit = None
    try:
        secret_govde = json.loads(secret_ham.metin)
        if not isinstance(secret_govde, dict):
            raise ValueError("govde nesne degil")
        yanit = bicim.yanit_coz(secret_govde, istek)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        bozuk = True
    if bozuk:
        raise SaglayiciHatasi(Siniflama(hatalar.YANIT_BOZUK), durum_kodu=secret_ham.durum, istek_kimligi=istek_kimligi)
    return replace(yanit, saglayici=ayar.kod, model=model, istek_kimligi=istek_kimligi)
