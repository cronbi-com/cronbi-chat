"""HTTP taşıyıcısı.

Çekirdek sağlayıcıya yalnız bu arayüzle gider. Testler sahte taşıyıcı verir, ağa çıkmaz.

Gizlilik kuralı: başlıkları taşıyan değişkenin adı `secret_` ile başlar.
Frappe hata kaydında adı `secret`, `key`, `token` ya da `password` içeren değişkenin değerini gizler.
`requests` kitaplığının hatası dışarı çıkmaz. O hatanın izinde başlıklar açık durur.
Bu yüzden hata önce yakalanır, sonra `except` bloğunun dışında yeni ve içeriksiz bir hata verilir.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from . import hatalar

# Bağlantı kurma süresinin sınırı. Birimi saniyedir.
BAGLANTI_SURESI = 10.0
# Okunacak en büyük yanıt. Daha büyük yanıt bozuk sayılır.
EN_BUYUK_YANIT = 8 * 1024 * 1024


@dataclass(frozen=True)
class HamYanit:
    durum: int
    # Başlık adları küçük harflidir.
    basliklar: dict
    metin: str


class TasimaHatasi(Exception):
    """Yanıt alınamadı. `tur` değeri `zaman-asimi` ya da `baglanti` olur. İleti başka bilgi taşımaz."""

    def __init__(self, tur: str):
        super().__init__(tur)
        self.tur = tur


class Tasiyici(Protocol):
    def gonder(self, adres: str, secret_basliklar: dict, govde: dict, sure_siniri: float) -> HamYanit:
        """JSON gövdeli bir POST isteği gönderir. Yanıt alınamazsa `TasimaHatasi` verir."""


class IstekTasiyici:
    """`requests` ile çalışan taşıyıcı. Yönlendirmeyi izlemez: anahtar başka adrese gitmez."""

    def gonder(self, adres: str, secret_basliklar: dict, govde: dict, sure_siniri: float) -> HamYanit:
        import requests

        hata_turu = None
        yanit = None
        try:
            yanit = requests.post(
                adres,
                headers=secret_basliklar,
                data=json.dumps(govde, ensure_ascii=False).encode("utf-8"),
                timeout=(BAGLANTI_SURESI, sure_siniri),
                allow_redirects=False,
            )
        except requests.Timeout:
            hata_turu = hatalar.ZAMAN_ASIMI
        except Exception:  # noqa: BLE001
            # Bilerek geniş yakalanır: kitaplığın hiçbir hatası dışarı çıkmamalı.
            # Kitaplığın çerçevelerinde başlıklar iç içe sözlüklerde durur ve Frappe onları gizlemez.
            hata_turu = hatalar.BAGLANTI
        if hata_turu:
            # Yeni hata `except` bloğunun dışında verilir. Böylece önceki hatanın izi yeni hataya bağlanmaz.
            raise TasimaHatasi(hata_turu)
        secret_metin = yanit.text if len(yanit.content) <= EN_BUYUK_YANIT else ""
        return HamYanit(
            durum=yanit.status_code,
            basliklar={ad.lower(): deger for ad, deger in yanit.headers.items()},
            metin=secret_metin,
        )
