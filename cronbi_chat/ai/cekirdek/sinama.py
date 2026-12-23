"""Testlerin ortak yardımcıları: sahte taşıyıcı ve sahte saat. Ağa çıkılmaz."""

from __future__ import annotations

import json
import threading

from .tasima import HamYanit


def yanit(durum: int = 200, govde=None, basliklar: dict | None = None) -> HamYanit:
    metin = govde if isinstance(govde, str) else json.dumps(govde if govde is not None else {})
    return HamYanit(durum=durum, basliklar={a.lower(): d for a, d in (basliklar or {}).items()}, metin=metin)


class SahteTasiyici:
    """Sıradaki hazır yanıtı döner. Yanıt bir hata nesnesiyse hatayı verir. Yanıt bir işlevse işlevi çağırır.

    `cagrilar` her isteğin adresini, başlıklarını ve gövdesini tutar. Yalnız testte kullanılır.
    """

    def __init__(self, *yanitlar):
        self._yanitlar = list(yanitlar)
        self._kilit = threading.Lock()
        self.cagrilar: list = []

    def gonder(self, adres: str, secret_basliklar: dict, govde: dict, sure_siniri: float) -> HamYanit:
        with self._kilit:
            self.cagrilar.append({"adres": adres, "basliklar": dict(secret_basliklar), "govde": govde, "sure": sure_siniri})
            if not self._yanitlar:
                raise AssertionError("Sahte taşıyıcıda hazır yanıt kalmadı.")
            siradaki = self._yanitlar.pop(0)
        if isinstance(siradaki, BaseException):
            raise siradaki
        if callable(siradaki):
            return siradaki(adres, secret_basliklar, govde)
        return siradaki


class SahteSaat:
    def __init__(self, an: float = 1_800_000_000.0):
        self.an = an

    def __call__(self) -> float:
        return self.an

    def ilerle(self, saniye: float) -> None:
        self.an += saniye
