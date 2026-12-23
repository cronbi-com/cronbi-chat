"""Kullanıcıya ve yöneticiye gösterilen Türkçe cümleler.

Cümleler kısadır. Her cümle tek düşünce anlatır. Hitap "siz"dir.
Hiçbir cümle anahtar, istek içeriği ya da sağlayıcının ham iletisini taşımaz.
"""

from __future__ import annotations

from datetime import datetime

from . import hatalar, turler

AYLAR = ("Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık")
GUNLER = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")


def tarih_metni(an: datetime) -> str:
    """Örnek: `13 Kasım 2026 Cuma günü`."""
    return f"{an.day} {AYLAR[an.month - 1]} {an.year} {GUNLER[an.weekday()]} günü"


def saat_metni(an: datetime) -> str:
    """Örnek: `13 Kasım 2026 Cuma günü saat 14.05`."""
    return f"{tarih_metni(an)} saat {an.hour:02d}.{an.minute:02d}"


# --- Çağırana dönen kullanılamama cümleleri ---

KULLANILAMAZ = {
    hatalar.KOD_KAPALI: "Bu sitede yapay zekâ kapalı.",
    hatalar.KOD_AYAR_YOK: "Bu sitede yapay zekâ henüz bağlanmadı.",
    hatalar.KOD_HEPSI_KULLANILAMAZ: "Yapay zekâ şu anda kullanılamıyor.",
    hatalar.KOD_GUNLUK_SINIR_PROJE: "Projenizin bugünkü yapay zekâ sınırı doldu. Sınır yarın yenilenir.",
    hatalar.KOD_GUNLUK_SINIR_KULLANICI: "Bugünkü yapay zekâ sınırınız doldu. Sınır yarın yenilenir.",
}

# --- İsteğin kendisi reddedilince çağırana dönen cümleler ---

ISTEK = {
    hatalar.BAGLAM_UZUN: "Metin bu model için çok uzun. Lütfen daha kısa bir metinle deneyin.",
    hatalar.ISTEK_BUYUK: "İstek çok büyük. Lütfen daha kısa bir metinle deneyin.",
    hatalar.ICERIK_ENGELLENDI: "Sağlayıcı bu içeriği güvenlik kuralı nedeniyle yanıtlamadı.",
    hatalar.ISTEK_HATALI: "Sağlayıcı isteği kabul etmedi. Sistem yöneticisi sağlayıcı ayarını denetlemeli.",
}

# --- Yöneticinin gördüğü hata sınıfı cümleleri: anahtar denemesi ve son hata ---

SINIF = {
    hatalar.KISA_SINIR: "Sağlayıcı kısa süreli sınır bildirdi.",
    hatalar.KOTA_BITTI: "Anahtarın kotası ya da bakiyesi bitti.",
    hatalar.ANAHTAR_GECERSIZ: "Sağlayıcı bu anahtarı kabul etmedi.",
    hatalar.IZIN_YA_DA_MODEL: "Anahtarın bu modeli kullanma izni yok ya da model adı yanlış.",
    hatalar.ASIRI_YUK: "Sağlayıcı şu anda aşırı yoğun.",
    hatalar.SUNUCU_HATASI: "Sağlayıcının sunucusu hata verdi.",
    hatalar.ZAMAN_ASIMI: "Sağlayıcı süresi içinde cevap vermedi.",
    hatalar.BAGLANTI: "Sunucu sağlayıcıya bağlanamadı.",
    hatalar.YANIT_BOZUK: "Sağlayıcının cevabı okunamadı.",
    **ISTEK,
}

DENEME_TAMAM = "Anahtar çalışıyor. Sağlayıcı deneme isteğini yanıtladı."

# --- Geçiş kaydındaki neden cümleleri ---

GECIS_NEDENI = {
    hatalar.KISA_SINIR: "Anahtar kısa süreli sınıra takıldı.",
    hatalar.KOTA_BITTI: "Anahtarın kotası ya da bakiyesi bitti.",
    hatalar.ANAHTAR_GECERSIZ: "Sağlayıcı anahtarı kabul etmedi.",
    hatalar.IZIN_YA_DA_MODEL: "Anahtarın bu modeli kullanma izni yok.",
    hatalar.ASIRI_YUK: "Sağlayıcı aşırı yoğundu.",
    hatalar.SUNUCU_HATASI: "Sağlayıcının sunucusu hata verdi.",
    hatalar.ZAMAN_ASIMI: "Sağlayıcı süresi içinde cevap vermedi.",
    hatalar.BAGLANTI: "Sunucu sağlayıcıya bağlanamadı.",
    hatalar.YANIT_BOZUK: "Sağlayıcının cevabı okunamadı.",
}

# --- Araç döngüsünün cümleleri ---

ARAC_IZINSIZ = "Bu araç bu özellikte kullanılamaz."
ARAC_ONAY_BEKLIYOR = "Bu işlem sizin onayınızı bekliyor. Onay vermeden kayıt değişmez."
ARAC_HATASI = "Araç çalışırken hata oldu."
DONGU_YARIDA = "İşlem yarıda kaldı. Yapılan adımlar aşağıdadır. Kalan adımı yeniden başlatın."
DONGU_UZUN = "İşlem çok adım istedi ve durduruldu."


def anahtar_durumu_cumlesi(
    durum: turler.AnahtarDurumu, etkin: bool, simdi: float, yerel_an=None, devre_acik: bool = False
) -> str:
    """Anahtarın durumunu yöneticiye anlatır.

    `yerel_an`, saniye damgasını sitenin saatindeki `datetime` değerine çeviren işlevdir.
    İşlev verilmezse cümle zamanı yazmaz.
    """
    if not etkin:
        return "Bu anahtar kapalı. Sistem bu anahtarı kullanmaz."
    if durum.durum == turler.DURUM_GECERSIZ:
        return "Sağlayıcı bu anahtarı kabul etmedi. Anahtarı yenileyin ya da silin."
    suresi_bitti = durum.bitis is not None and durum.bitis <= simdi
    if durum.durum == turler.DURUM_TUKENDI and not suresi_bitti:
        if durum.bitis is not None and yerel_an:
            return f"Bu anahtarın kotası bitti. Sistem anahtarı {tarih_metni(yerel_an(durum.bitis))} yeniden dener."
        return "Bu anahtarın kotası ya da bakiyesi bitti. Hesabı doldurun, sonra anahtarı yeniden açın."
    if durum.durum == turler.DURUM_BEKLIYOR and durum.bitis is not None and durum.bitis > simdi:
        if yerel_an:
            return f"Bu anahtar kısa süreli sınıra takıldı. Sistem anahtarı {saat_metni(yerel_an(durum.bitis))} yeniden dener."
        return "Bu anahtar kısa süreli sınıra takıldı. Sistem anahtarı kısa süre sonra yeniden dener."
    if devre_acik:
        return "Bu anahtar art arda hata verdi. Sistem anahtarı kısa süre sonra yeniden dener."
    return "Bu anahtar kullanıma hazır."
