"""Depo arayüzü ve bellekte çalışan depo.

Havuz ayarı, anahtarı ve anahtarın durumunu depodan okur. Havuz depoya dokuz işlevle konuşur.
Her uygulama bu dokuz işlevi kendi veritabanıyla yazar. Çekirdek veritabanını bilmez.

Değişmez kurallar:
- `anahtarlar` anahtarın değerini dönmez. Değeri yalnız `anahtar_degeri` verir.
- `durum_guncelle` atomiktir: okuma, hesap ve yazma tek kilit altında yapılır.
  Aynı anda gelen iki güncelleme birbirinin yazdığını ezmez.
- `durum_guncelle` çağıranın işlemi geri alınsa da kalıcıdır. Aynı kural kayıt ekleyen iki işlevde de geçerlidir.
"""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from typing import Callable, Protocol

from .guvenlik import son_dort
from .turler import AnahtarBilgisi, AnahtarDurumu, CagriBaglami, GecisKaydi, GunlukSinir, KullanimKaydi, SaglayiciAyari


class Depo(Protocol):
    def acik_mi(self) -> bool:
        """Yapay zekâ bu sitede açık mı?"""

    def simdi(self) -> float:
        """Şimdiki an. Saniye cinsinden UTC damgasıdır."""

    def saglayicilar(self) -> list:
        """Sağlayıcılar, sitedeki sırayla. İlk etkin sağlayıcı birincildir. `SaglayiciAyari` listesi döner."""

    def anahtarlar(self, saglayici: str) -> list:
        """Sağlayıcının anahtarları, sırayla ve güncel durumlarıyla. `AnahtarBilgisi` listesi döner."""

    def anahtar_degeri(self, anahtar_kimligi: str) -> str:
        """Anahtarın gizli değeri. Dönen değer yalnız `key_` ile başlayan değişkende tutulur."""

    def durum_guncelle(
        self, anahtar_kimligi: str, degistir: Callable[[AnahtarDurumu], AnahtarDurumu], sir_surumu: int | None = None
    ) -> AnahtarDurumu:
        """Durumu kilit altında okur, `degistir` ile hesaplar ve yazar. Yeni durumu döner.

        `sir_surumu` verildiyse ve anahtarın değeri o sürümden sonra değiştiyse durum değişmez.
        """

    def gecis_yaz(self, kayit: GecisKaydi) -> None:
        """Geçiş kaydını ekler."""

    def kullanim_yaz(self, kayit: KullanimKaydi) -> None:
        """Kullanım kaydını ekler."""

    def gunluk_sinir(self, baglam: CagriBaglami) -> GunlukSinir:
        """Projenin ve kullanıcının günlük sınırını ve bugünkü istek sayısını döner."""


class BellekDeposu:
    """Bellekte çalışan depo. Testler ve örnek kip kullanır. İş parçacıkları arasında güvenlidir."""

    def __init__(self, saat: Callable[[], float] | None = None, acik: bool = True):
        self._saat = saat or time.time
        self._kilit = threading.Lock()
        self._saglayicilar: list = []
        self._anahtarlar: dict = {}
        self._key_degerleri: dict = {}
        self.acik = acik
        self.gecisler: list = []
        self.kullanimlar: list = []
        self.sinir = GunlukSinir()

    # --- Kurulum işlevleri: arayüzün parçası değildir. ---

    def saglayici_ekle(self, ayar: SaglayiciAyari) -> None:
        with self._kilit:
            self._saglayicilar = [s for s in self._saglayicilar if s.kod != ayar.kod] + [ayar]

    def anahtar_ekle(
        self,
        saglayici: str,
        etiket: str,
        key_degeri: str,
        sira: int = 0,
        etkin: bool = True,
        izinli_modeller: tuple = (),
        proje: str | None = None,
    ) -> str:
        kimlik = f"{saglayici}:{etiket}"
        with self._kilit:
            self._anahtarlar[kimlik] = AnahtarBilgisi(
                kimlik=kimlik,
                saglayici=saglayici,
                etiket=etiket,
                sira=sira,
                etkin=etkin,
                izinli_modeller=tuple(izinli_modeller),
                son_dort=son_dort(key_degeri),
                proje=proje,
            )
            self._key_degerleri[kimlik] = key_degeri
        return kimlik

    def anahtar_degistir(self, anahtar_kimligi: str, key_degeri: str) -> None:
        """Anahtarın değerini yeniler. Sürüm artar ve durum sıfırlanır."""
        with self._kilit:
            eski = self._anahtarlar[anahtar_kimligi]
            self._anahtarlar[anahtar_kimligi] = replace(
                eski, sir_surumu=eski.sir_surumu + 1, durum=AnahtarDurumu(), son_dort=son_dort(key_degeri)
            )
            self._key_degerleri[anahtar_kimligi] = key_degeri

    def anahtar(self, anahtar_kimligi: str) -> AnahtarBilgisi:
        with self._kilit:
            return self._anahtarlar[anahtar_kimligi]

    # --- Arayüz ---

    def acik_mi(self) -> bool:
        return self.acik

    def simdi(self) -> float:
        return self._saat()

    def saglayicilar(self) -> list:
        with self._kilit:
            return sorted(self._saglayicilar, key=lambda s: (s.sira, s.kod))

    def anahtarlar(self, saglayici: str) -> list:
        with self._kilit:
            return sorted(
                (a for a in self._anahtarlar.values() if a.saglayici == saglayici), key=lambda a: (a.sira, a.etiket)
            )

    def anahtar_degeri(self, anahtar_kimligi: str) -> str:
        with self._kilit:
            return self._key_degerleri[anahtar_kimligi]

    def durum_guncelle(
        self, anahtar_kimligi: str, degistir: Callable[[AnahtarDurumu], AnahtarDurumu], sir_surumu: int | None = None
    ) -> AnahtarDurumu:
        with self._kilit:
            eski = self._anahtarlar[anahtar_kimligi]
            if sir_surumu is not None and sir_surumu != eski.sir_surumu:
                return eski.durum
            yeni = degistir(eski.durum)
            self._anahtarlar[anahtar_kimligi] = replace(eski, durum=yeni)
            return yeni

    def gecis_yaz(self, kayit: GecisKaydi) -> None:
        with self._kilit:
            self.gecisler.append(kayit)

    def kullanim_yaz(self, kayit: KullanimKaydi) -> None:
        with self._kilit:
            self.kullanimlar.append(kayit)

    def gunluk_sinir(self, baglam: CagriBaglami) -> GunlukSinir:
        with self._kilit:
            tamamlar = [k for k in self.kullanimlar if k.sonuc == "tamam"]
            return replace(
                self.sinir,
                proje_sayisi=sum(1 for k in tamamlar if k.proje == baglam.proje),
                kullanici_sayisi=sum(1 for k in tamamlar if k.kullanici == baglam.kullanici),
            )
