"""Hata sınıfları ve hata türleri.

Hiçbir hata nesnesi anahtarı ya da sağlayıcının ham cevabını taşımaz.
Hata yalnız sınıf adını, bekleme bilgisini ve sağlayıcının istek kimliğini taşır.
"""

from __future__ import annotations

from dataclasses import dataclass

# --- Anahtarı ya da sağlayıcıyı ilgilendiren sınıflar: havuz sıradaki adaya geçer. ---
KISA_SINIR = "kisa-sinir"
KOTA_BITTI = "kota-bitti"
ANAHTAR_GECERSIZ = "anahtar-gecersiz"
IZIN_YA_DA_MODEL = "izin-ya-da-model"
ASIRI_YUK = "asiri-yuk"
SUNUCU_HATASI = "sunucu-hatasi"
ZAMAN_ASIMI = "zaman-asimi"
BAGLANTI = "baglanti"
YANIT_BOZUK = "yanit-bozuk"
# --- İsteği ilgilendiren sınıflar: başka anahtar sonucu değiştirmez, havuz geçiş yapmaz. ---
BAGLAM_UZUN = "baglam-uzun"
ISTEK_BUYUK = "istek-buyuk"
ICERIK_ENGELLENDI = "icerik-engellendi"
ISTEK_HATALI = "istek-hatali"

# Okunamayan cevap da geçici sayılır: bozuk bir ara sunucu yüzünden sağlıklı sağlayıcı denenmeden bırakılmaz.
GECICI_SINIFLAR = (ASIRI_YUK, SUNUCU_HATASI, ZAMAN_ASIMI, BAGLANTI, YANIT_BOZUK)
GECIS_SINIFLARI = (KISA_SINIR, KOTA_BITTI, ANAHTAR_GECERSIZ, IZIN_YA_DA_MODEL, *GECICI_SINIFLAR)
ISTEK_SINIFLARI = (BAGLAM_UZUN, ISTEK_BUYUK, ICERIK_ENGELLENDI, ISTEK_HATALI)
BUTUN_SINIFLAR = (*GECIS_SINIFLARI, *ISTEK_SINIFLARI)

# --- Çağırana dönen kullanılamama kodları. ---
KOD_KAPALI = "kapali"
KOD_AYAR_YOK = "ayar-yok"
KOD_HEPSI_KULLANILAMAZ = "hepsi-kullanilamaz"
KOD_GUNLUK_SINIR_PROJE = "gunluk-sinir-proje"
KOD_GUNLUK_SINIR_KULLANICI = "gunluk-sinir-kullanici"


@dataclass(frozen=True)
class Siniflama:
    """Sağlayıcı hatasının anlamı."""

    sinif: str
    # Kısa sınırda sağlayıcının bildirdiği bekleme. Birimi saniyedir. Bildirim yoksa `None` olur.
    bekleme: float | None = None
    # Kotanın yenileneceği an. Bilinmiyorsa `None` olur.
    sifirlanma: float | None = None
    # Sağlayıcı aynı isteğin kendisine yeniden gönderilmesini istemiyor.
    saglayici_tekrar_istemiyor: bool = False


class SaglayiciHatasi(Exception):
    """Sağlayıcı isteği yanıtlayamadı. İleti yalnız sınıf adıdır."""

    def __init__(self, siniflama: Siniflama, durum_kodu: int | None = None, istek_kimligi: str | None = None):
        super().__init__(siniflama.sinif)
        self.siniflama = siniflama
        self.durum_kodu = durum_kodu
        self.istek_kimligi = istek_kimligi

    @property
    def sinif(self) -> str:
        return self.siniflama.sinif


class YapayZekaKullanilamaz(Exception):
    """Hiçbir anahtar bu isteği yanıtlayamıyor. Özellik etiketli kural ya da örnek davranışına döner.

    `cumle` çağırana gösterilecek tek cümledir. `en_erken` beklemenin biteceği en yakın andır.
    """

    def __init__(self, kod: str, cumle: str, en_erken: float | None = None):
        super().__init__(kod)
        self.kod = kod
        self.cumle = cumle
        self.en_erken = en_erken


class IstekReddedildi(Exception):
    """Sağlayıcı isteğin kendisini kabul etmedi. Başka anahtar sonucu değiştirmez."""

    def __init__(self, sinif: str, cumle: str, saglayici: str = "", model: str = ""):
        super().__init__(sinif)
        self.sinif = sinif
        self.cumle = cumle
        self.saglayici = saglayici
        self.model = model
