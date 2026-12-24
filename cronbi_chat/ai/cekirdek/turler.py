"""Çekirdeğin veri türleri. Bu dosya yalnız veri taşır, iş yapmaz.

Hiçbir tür anahtarın kendisini taşımaz. Anahtar yalnız işlev girdisi olarak dolaşır.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Özellik model adı istemez. Özellik bir kademe ister.
KADEMELER = ("hizli", "dengeli", "guclu")

# Sağlayıcıyla konuşma biçimleri. Adlar Frappe'nin `Flow Provider.api` alanındaki değerlerle aynıdır.
API_ANTHROPIC = "anthropic_messages"
API_OPENAI = "responses"
API_GEMINI = "gemini"
API_UYUMLU = "chat_completions"
API_TURLERI = (API_ANTHROPIC, API_OPENAI, API_GEMINI, API_UYUMLU)

ROL_KULLANICI = "kullanici"
ROL_ASISTAN = "asistan"
ROL_ARAC = "arac"

# Cevabın nasıl bittiği.
BITIS_TAMAM = "tamam"
BITIS_ARAC = "arac"
BITIS_KESILDI = "kesildi"
BITIS_REDDEDILDI = "reddedildi"

# Anahtarın durumları.
DURUM_HAZIR = "hazir"
DURUM_BEKLIYOR = "bekliyor"
DURUM_TUKENDI = "tukendi"
DURUM_GECERSIZ = "gecersiz"
DURUMLAR = (DURUM_HAZIR, DURUM_BEKLIYOR, DURUM_TUKENDI, DURUM_GECERSIZ)


@dataclass(frozen=True)
class Arac:
    """Modelin çağırabileceği araç. `sema` bir JSON Schema nesnesidir."""

    ad: str
    aciklama: str
    sema: dict


@dataclass(frozen=True)
class AracCagrisi:
    kimlik: str
    ad: str
    girdi: dict


@dataclass(frozen=True)
class AracSonucu:
    cagri_kimligi: str
    ad: str
    icerik: str
    hata: bool = False


EK_PDF = "pdf"
EK_GORSEL = "gorsel"


@dataclass(frozen=True)
class Ek:
    """Mesaja eklenen dosya: taranmış sayfaların PDF'i ya da bir görsel. Metin çıkarılamayan sayfalar böyle gider."""

    tur: str
    mime: str
    veri: bytes
    ad: str = "belge.pdf"


@dataclass(frozen=True)
class Mesaj:
    """Konuşmanın bir turu.

    `ham`, sağlayıcının kendi biçimindeki asistan çıktısıdır: `{"api": ..., "icerik": ...}`.
    Araç döngüsünde aynı sağlayıcıya bu çıktı değiştirilmeden geri gönderilir.
    Sağlayıcı değişirse `metin` ve `arac_cagrilari` alanlarından yeni biçim kurulur.
    """

    rol: str
    metin: str = ""
    arac_cagrilari: tuple = ()
    arac_sonuclari: tuple = ()
    ham: dict | None = None
    # Yalnız kullanıcı turunda kullanılır.
    ekler: tuple = ()


@dataclass(frozen=True)
class Istek:
    """Modele giden istek. Sağlayıcıdan bağımsızdır."""

    mesajlar: tuple
    sistem: str = ""
    araclar: tuple = ()
    # Yapılı çıktı isteniyorsa JSON Schema nesnesi.
    yapi: dict | None = None
    yapi_adi: str = "cevap"
    # Görünen cevabın sınırı. Düşünme bu sayıya girmez.
    en_cok_belirtec: int = 1024
    # Güncel modeller cevaptan önce düşünür. Sağlayıcı düşünmeyi de çıktı sınırına sayar.
    # Pay eklenmezse kısa sınırlı istekte cevap başlamadan kesilir. Yalnız harcanan belirteç ücretlenir.
    dusunme_payi: int = 3000
    # Düşünme çabası: `low`, `medium` ya da `high`. Kısa işler `low` kalır. Yalnız destekleyen sağlayıcıya gider.
    caba: str = "low"
    # Tek denemenin süre sınırı. Birimi saniyedir.
    sure_siniri: float = 60.0
    # Kullanıcının kişisel bilgi taşımayan izi. Örnek: e-postanın özeti. E-posta ya da ad yazılmaz.
    kullanici_izi: str | None = None
    # Araç yan etki ürettiyse bu istek başka anahtarla yeniden denenmez.
    tekrar_yok: bool = False
    # Sağlayıcının istem önbelleği kullanılsın mı? Sabit ön ek (araçlar, sistem metni) ikinci istekte ucuz okunur.
    onbellek: bool = True

    @property
    def cikti_tavani(self) -> int:
        """Sağlayıcıya giden çıktı sınırı: görünen cevap ve düşünme payı."""
        return self.en_cok_belirtec + self.dusunme_payi


@dataclass(frozen=True)
class Kullanim:
    """Belirteç (token) sayıları. `girdi` önbellekten okunan ve önbelleğe yazılan belirteçleri de içerir."""

    girdi: int = 0
    cikti: int = 0
    onbellek_okuma: int = 0
    onbellek_yazma: int = 0


@dataclass(frozen=True)
class Yanit:
    metin: str
    arac_cagrilari: tuple
    # Yapılı çıktı istendiyse ve cevap tamamlandıysa çözülmüş JSON değeri.
    yapi: object
    bitis: str
    kullanim: Kullanim
    saglayici: str = ""
    model: str = ""
    anahtar_etiketi: str = ""
    istek_kimligi: str | None = None
    ham: dict | None = None
    # Bu cevap gerçek bir modelden geldi. Kural ve örnek cevaplar bu türü hiç kullanmaz.
    canli: bool = True

    def asistan_mesaji(self) -> Mesaj:
        """Cevabı konuşmaya eklenecek asistan turuna çevirir."""
        return Mesaj(rol=ROL_ASISTAN, metin=self.metin, arac_cagrilari=self.arac_cagrilari, ham=self.ham)


@dataclass(frozen=True)
class SaglayiciAyari:
    """Bir sağlayıcının site ayarı. Alanlar Frappe'nin `Flow Provider` kaydıyla uyumludur."""

    kod: str
    api: str
    taban_adres: str
    etkin: bool = True
    sira: int = 0
    # Kademe -> model adı. Örnek: {"hizli": "...", "dengeli": "...", "guclu": "..."}.
    modeller: dict = field(default_factory=dict)
    # Uyumlu sağlayıcıların farkları. Anahtarlar `saglayicilar.py` dosyasında yazılıdır.
    secenekler: dict = field(default_factory=dict)


@dataclass(frozen=True)
class AnahtarDurumu:
    """Anahtarın sunucuda tutulan durumu. Zamanlar saniye cinsinden UTC damgasıdır."""

    durum: str = DURUM_HAZIR
    # `bekliyor` ve `tukendi` durumunun biteceği an. `None` ise durum yönetici açana kadar sürer.
    bitis: float | None = None
    # Art arda gelen geçici hata sayısı: aşırı yük, zaman aşımı, sunucu hatası, bağlantı hatası.
    ardisik_hata: int = 0
    # Devre açıkken anahtar denenmez. Bu an geçince anahtar bir kez denenir.
    devre_bitis: float | None = None
    devre_sayaci: int = 0
    # Bekleme süresi bildirmeyen art arda sınır yanıtlarının sayısı.
    sinir_sayaci: int = 0
    son_kullanim: float | None = None
    son_hata_sinifi: str | None = None


@dataclass(frozen=True)
class AnahtarBilgisi:
    """Bir anahtarın gizli olmayan bilgisi. Anahtarın kendisi bu türde yoktur."""

    kimlik: str
    saglayici: str
    etiket: str
    sira: int = 0
    etkin: bool = True
    # Boşsa anahtar her modelde kullanılır.
    izinli_modeller: tuple = ()
    durum: AnahtarDurumu = field(default_factory=AnahtarDurumu)
    # Anahtar değeri değişince artar. Eski değerle gelen hata yeni değeri geçersiz saymaz.
    sir_surumu: int = 0
    son_dort: str = ""
    # Doluysa anahtarı yalnız bu proje kullanır. Boşsa anahtar sitenin bütün projelerine açıktır.
    proje: str | None = None


@dataclass(frozen=True)
class CagriBaglami:
    """İsteği kimin, hangi proje ve hangi özellik için yaptığı. İçerik taşımaz."""

    proje: str | None
    kullanici: str | None
    ozellik: str


@dataclass(frozen=True)
class GecisKaydi:
    """Bir anahtardan ötekine geçişin kaydı. İstek içeriği yoktur."""

    zaman: float
    proje: str | None
    kullanici: str | None
    ozellik: str
    onceki_saglayici: str
    onceki_anahtar: str
    # Sıradaki aday yoksa iki alan da boştur.
    sonraki_saglayici: str | None
    sonraki_anahtar: str | None
    neden: str
    # Önceki anahtar bu ana kadar denenmez. Süresiz durumda `None` olur.
    bekleme_bitis: float | None = None


@dataclass(frozen=True)
class KullanimKaydi:
    """Bir isteğin kullanım kaydı. İstek ve cevap içeriği yoktur."""

    zaman: float
    proje: str | None
    kullanici: str | None
    ozellik: str
    saglayici: str
    model: str
    anahtar_etiketi: str
    girdi_belirtec: int
    cikti_belirtec: int
    # `tamam` ya da hata sınıfı.
    sonuc: str
    sure_ms: int
    deneme: int
    # Girdi belirteçlerinin önbellekten okunan ve önbelleğe yazılan kısmı.
    onbellek_okuma: int = 0
    onbellek_yazma: int = 0


@dataclass(frozen=True)
class GunlukSinir:
    """Günlük istek sınırları ve bugünkü sayılar. Sınır `0` ise sınır yoktur."""

    proje_siniri: int = 0
    proje_sayisi: int = 0
    kullanici_siniri: int = 0
    kullanici_sayisi: int = 0
