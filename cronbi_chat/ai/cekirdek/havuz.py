"""Anahtar havuzu: sağlayıcıyı ve anahtarı seçer, hata olunca sıradaki adaya geçer.

Kurallar:
- Sağlayıcılar sitedeki sırayla denenir. İlk etkin sağlayıcı birincildir.
- Her sağlayıcının anahtarları sırayla denenir. Yalnız hazır anahtar denenir.
- Kısa sınırda, biten kotada ve geçersiz anahtarda o anahtar işaretlenir. İstek sıradaki anahtara geçer.
- Aşırı yükte ve izin ya da model hatasında aynı sağlayıcının öteki anahtarı denenmez. İstek sıradaki sağlayıcıya geçer.
- Zaman aşımında, bağlantı hatasında ve sunucu hatasında sıradaki anahtar denenir. Tek hata anahtarı kapatmaz.
- İsteğin kendisi reddedilirse geçiş yapılmaz. Başka anahtar sonucu değiştirmez.
- `tekrar_yok` isteği yalnız bir kez denenir.
- Her geçiş ve her deneme kaydedilir. Kayıtlarda istek içeriği ve anahtar yoktur.

Çağıran, bekleyen yazısı olmayan bir işlemde çağırmalıdır. Depo durum yazılarını kalıcı yazar.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import durum, hatalar, saglayicilar, sozler, uyarlayici
from .depo import Depo
from .hatalar import IstekReddedildi, SaglayiciHatasi, YapayZekaKullanilamaz
from .tasima import IstekTasiyici
from .turler import (
    DURUM_HAZIR,
    KADEMELER,
    ROL_KULLANICI,
    AnahtarBilgisi,
    AnahtarDurumu,
    CagriBaglami,
    GecisKaydi,
    Istek,
    KullanimKaydi,
    Mesaj,
    SaglayiciAyari,
    Yanit,
)

SONUC_TAMAM = "tamam"
DENEME_OZELLIGI = "anahtar-denemesi"
DENEME_CIKTI_SINIRI = 32
DENEME_SURE_SINIRI = 20.0
HAZIR_CUMLESI = "Yapay zekâ kullanıma hazır."
MODEL_YOK_CUMLESI = "Bu sağlayıcıda model yazılı değil. Önce kademe modelini yazın."


@dataclass(frozen=True)
class HavuzAyari:
    # Bir istekte sağlayıcılara gönderilen en çok deneme.
    en_cok_deneme: int = 4
    # Hiçbir anahtar hazır değilse en yakın açılış bu süre içindeyse bir kez beklenir. Birimi saniyedir.
    # Beklemek için `uyu` işlevi de verilmelidir. Web isteğinde 0 kalır, arka plan işinde büyütülebilir.
    bekleme_butcesi: float = 0.0
    # Bütün denemelerin toplam süre sınırı. Birimi saniyedir. 0 ise sınır yoktur.
    # Web isteğinde yazılmalıdır: yavaş bir sağlayıcı web işçisini süresinden uzun tutmamalı.
    toplam_sure: float = 0.0


@dataclass(frozen=True)
class Aday:
    ayar: SaglayiciAyari
    model: str
    anahtar: AnahtarBilgisi


@dataclass(frozen=True)
class Kullanilabilirlik:
    kullanilabilir: bool
    kod: str | None
    cumle: str
    saglayici: str | None = None
    model: str | None = None
    en_erken: float | None = None


@dataclass(frozen=True)
class DenemeSonucu:
    tamam: bool
    sinif: str | None
    cumle: str
    saglayici: str
    model: str | None
    sure_ms: int
    istek_kimligi: str | None
    durum: AnahtarDurumu


VARSAYILAN = object()


def _ayarli_anahtarlar(depo: Depo, kademe: str, haric_saglayici: frozenset | set = frozenset(), proje=VARSAYILAN):
    """Bu kademede kullanılabilecek bütün anahtarları sırayla verir. Durumlarına bakmaz.

    `proje` verildiyse başka projeye ayrılmış anahtar listeye girmez.
    """
    for ayar in depo.saglayicilar():
        if not ayar.etkin or ayar.kod in haric_saglayici:
            continue
        model = saglayicilar.model_coz(ayar, kademe)
        if not model:
            continue
        for anahtar in depo.anahtarlar(ayar.kod):
            if anahtar.etkin and (not anahtar.izinli_modeller or model in anahtar.izinli_modeller):
                if proje is VARSAYILAN or not anahtar.proje or anahtar.proje == proje:
                    yield Aday(ayar=ayar, model=model, anahtar=anahtar)


def _siradaki(depo: Depo, kademe: str, haric_anahtar: set, haric_saglayici: set, proje=VARSAYILAN) -> Aday | None:
    """Sıradaki hazır adayı döner. Durum her çağrıda depodan yeniden okunur."""
    simdi = depo.simdi()
    for aday in _ayarli_anahtarlar(depo, kademe, haric_saglayici, proje):
        if aday.anahtar.kimlik not in haric_anahtar and durum.kullanilabilir(aday.anahtar.durum, simdi):
            return aday
    return None


def _ozet(depo: Depo, kademe: str, proje=VARSAYILAN) -> tuple:
    """`(ayarlı anahtar var mı, en erken açılış anı)` döner."""
    simdi = depo.simdi()
    ayarli, en_erken = False, None
    for aday in _ayarli_anahtarlar(depo, kademe, proje=proje):
        ayarli = True
        acilis = durum.en_erken_acilis(aday.anahtar.durum, simdi)
        if acilis is not None and (en_erken is None or acilis < en_erken):
            en_erken = acilis
    return ayarli, en_erken


def _kullanilamaz(kod: str, en_erken: float | None = None) -> YapayZekaKullanilamaz:
    return YapayZekaKullanilamaz(kod, sozler.KULLANILAMAZ[kod], en_erken)


def _gunluk_siniri_denetle(depo: Depo, baglam: CagriBaglami) -> None:
    sinir = depo.gunluk_sinir(baglam)
    if sinir.proje_siniri and sinir.proje_sayisi >= sinir.proje_siniri:
        raise _kullanilamaz(hatalar.KOD_GUNLUK_SINIR_PROJE)
    if sinir.kullanici_siniri and sinir.kullanici_sayisi >= sinir.kullanici_siniri:
        raise _kullanilamaz(hatalar.KOD_GUNLUK_SINIR_KULLANICI)


def _kullanim(baglam: CagriBaglami, aday: Aday, simdi: float, baslangic: float, deneme: int, sonuc: str, yanit: Yanit | None):
    return KullanimKaydi(
        zaman=simdi,
        proje=baglam.proje,
        kullanici=baglam.kullanici,
        ozellik=baglam.ozellik,
        saglayici=aday.ayar.kod,
        model=aday.model,
        anahtar_etiketi=aday.anahtar.etiket,
        girdi_belirtec=yanit.kullanim.girdi if yanit else 0,
        cikti_belirtec=yanit.kullanim.cikti if yanit else 0,
        sonuc=sonuc,
        sure_ms=max(0, int((simdi - baslangic) * 1000)),
        deneme=deneme,
        onbellek_okuma=yanit.kullanim.onbellek_okuma if yanit else 0,
        onbellek_yazma=yanit.kullanim.onbellek_yazma if yanit else 0,
    )


def _bekleme_bitisi(yeni: AnahtarDurumu, simdi: float) -> float | None:
    if durum.gorunen_durum(yeni, simdi) != DURUM_HAZIR:
        return yeni.bitis
    return yeni.devre_bitis if durum.devre_acik(yeni, simdi) else None


def calistir(
    depo: Depo,
    istek: Istek,
    kademe: str,
    baglam: CagriBaglami,
    tasiyici=None,
    uyu=None,
    ayar: HavuzAyari | None = None,
) -> Yanit:
    """İsteği hazır bir anahtarla çalıştırır ve cevabı döner.

    Cevap sağlayıcıyı, modeli ve anahtarın etiketini taşır. Anahtarın kendisini taşımaz.
    Hiçbir anahtar yanıt veremezse `YapayZekaKullanilamaz` verir.
    İsteğin kendisi reddedilirse `IstekReddedildi` verir.
    """
    if kademe not in KADEMELER:
        raise ValueError(f"Tanınmayan kademe: {kademe}")
    ayar = ayar or HavuzAyari()
    if not depo.acik_mi():
        raise _kullanilamaz(hatalar.KOD_KAPALI)
    _gunluk_siniri_denetle(depo, baglam)
    tasiyici = tasiyici or IstekTasiyici()
    haric_anahtar: set = set()
    haric_saglayici: set = set()
    deneme = 0
    beklendi = False
    baslama = depo.simdi()
    aday = _siradaki(depo, kademe, haric_anahtar, haric_saglayici, baglam.proje)
    while True:
        if aday is None:
            ayarli, en_erken = _ozet(depo, kademe, baglam.proje)
            if not ayarli:
                raise _kullanilamaz(hatalar.KOD_AYAR_YOK)
            kalan = (en_erken - depo.simdi()) if en_erken is not None else None
            denenebilir = deneme < ayar.en_cok_deneme and not (istek.tekrar_yok and deneme)
            if uyu and not beklendi and denenebilir and kalan is not None and 0 < kalan <= ayar.bekleme_butcesi:
                uyu(kalan)
                beklendi = True
                haric_anahtar.clear()
                haric_saglayici.clear()
                aday = _siradaki(depo, kademe, haric_anahtar, haric_saglayici, baglam.proje)
                if aday is not None:
                    continue
            raise _kullanilamaz(hatalar.KOD_HEPSI_KULLANILAMAZ, en_erken)

        baslangic = depo.simdi()
        denenen = istek
        if ayar.toplam_sure:
            kalan_sure = ayar.toplam_sure - (baslangic - baslama)
            if kalan_sure <= 0:
                raise _kullanilamaz(hatalar.KOD_HEPSI_KULLANILAMAZ, _ozet(depo, kademe, baglam.proje)[1])
            denenen = replace(istek, sure_siniri=min(istek.sure_siniri, kalan_sure))
        okunamadi = False
        key_degeri = ""
        try:
            key_degeri = depo.anahtar_degeri(aday.anahtar.kimlik)
        except (LookupError, ValueError):
            # Anahtar bu arada silindi ya da değeri okunamıyor. Bu anahtar atlanır, deneme sayılmaz.
            okunamadi = True
        if okunamadi:
            haric_anahtar.add(aday.anahtar.kimlik)
            aday = _siradaki(depo, kademe, haric_anahtar, haric_saglayici, baglam.proje)
            continue
        deneme += 1
        hata = None
        yanit = None
        try:
            yanit = uyarlayici.cagir(aday.ayar, aday.model, denenen, key_degeri, tasiyici, baslangic)
        except SaglayiciHatasi as saglayici_hatasi:
            # Hata `except` bloğunun dışında işlenir. Böylece sonraki bir hata bu hatanın izine bağlanmaz.
            hata = saglayici_hatasi
        key_degeri = ""
        simdi = depo.simdi()

        if hata is None:
            depo.durum_guncelle(aday.anahtar.kimlik, durum.basari(simdi))
            depo.kullanim_yaz(_kullanim(baglam, aday, simdi, baslangic, deneme, SONUC_TAMAM, yanit))
            return replace(yanit, anahtar_etiketi=aday.anahtar.etiket)

        sinif = hata.sinif
        depo.kullanim_yaz(_kullanim(baglam, aday, simdi, baslangic, deneme, sinif, None))
        if sinif in hatalar.ISTEK_SINIFLARI:
            raise IstekReddedildi(sinif, sozler.ISTEK[sinif], aday.ayar.kod, aday.model)

        yeni = depo.durum_guncelle(aday.anahtar.kimlik, durum.hata(hata.siniflama, simdi), sir_surumu=aday.anahtar.sir_surumu)
        haric_anahtar.add(aday.anahtar.kimlik)
        gecici = sinif in hatalar.GECICI_SINIFLAR
        # Aşırı yük ve yanlış model sağlayıcının bütün anahtarlarında aynıdır: öteki anahtarlar denenmez.
        saglayici_sorunu = sinif in (hatalar.ASIRI_YUK, hatalar.IZIN_YA_DA_MODEL)
        if saglayici_sorunu or (gecici and hata.siniflama.saglayici_tekrar_istemiyor):
            haric_saglayici.add(aday.ayar.kod)
        onceki = aday
        aday = None
        if not istek.tekrar_yok and deneme < ayar.en_cok_deneme:
            aday = _siradaki(depo, kademe, haric_anahtar, haric_saglayici, baglam.proje)
        depo.gecis_yaz(
            GecisKaydi(
                zaman=simdi,
                proje=baglam.proje,
                kullanici=baglam.kullanici,
                ozellik=baglam.ozellik,
                onceki_saglayici=onceki.ayar.kod,
                onceki_anahtar=onceki.anahtar.etiket,
                sonraki_saglayici=aday.ayar.kod if aday else None,
                sonraki_anahtar=aday.anahtar.etiket if aday else None,
                neden=sinif,
                bekleme_bitis=_bekleme_bitisi(yeni, simdi),
            )
        )


def kullanilabilirlik(depo: Depo, kademe: str = "dengeli") -> Kullanilabilirlik:
    """Yapay zekânın şu anda kullanılıp kullanılamayacağını söyler. Sağlayıcıya istek göndermez."""
    if not depo.acik_mi():
        return Kullanilabilirlik(False, hatalar.KOD_KAPALI, sozler.KULLANILAMAZ[hatalar.KOD_KAPALI])
    aday = _siradaki(depo, kademe, set(), set())
    if aday:
        return Kullanilabilirlik(True, None, HAZIR_CUMLESI, aday.ayar.kod, aday.model)
    ayarli, en_erken = _ozet(depo, kademe)
    kod = hatalar.KOD_HEPSI_KULLANILAMAZ if ayarli else hatalar.KOD_AYAR_YOK
    return Kullanilabilirlik(False, kod, sozler.KULLANILAMAZ[kod], en_erken=en_erken)


def _anahtari_bul(depo: Depo, anahtar_kimligi: str) -> tuple:
    for ayar in depo.saglayicilar():
        for anahtar in depo.anahtarlar(ayar.kod):
            if anahtar.kimlik == anahtar_kimligi:
                return ayar, anahtar
    raise ValueError("Anahtar bulunamadı.")


def _deneme_modeli(ayar: SaglayiciAyari, anahtar: AnahtarBilgisi, kademe: str) -> str | None:
    """Denemede kullanılacak model: istenen kademe, yoksa yazılı ilk kademe. İzin listesi varsa listeden seçilir."""
    modeller = [m for m in (saglayicilar.model_coz(ayar, k) for k in (kademe, *KADEMELER)) if m]
    if anahtar.izinli_modeller:
        modeller = [m for m in modeller if m in anahtar.izinli_modeller] or list(anahtar.izinli_modeller)
    return modeller[0] if modeller else None


def anahtar_dene(depo: Depo, anahtar_kimligi: str, tasiyici=None, kademe: str = "hizli", baglam: CagriBaglami | None = None) -> DenemeSonucu:
    """Anahtarı küçük bir canlı istekle dener ve sonucu sınıflandırır.

    Deneme anahtarın durumuna bakmaz: yönetici kapalı, bekleyen ya da geçersiz anahtarı da deneyebilir.
    Başarılı deneme anahtarı yeniden açar. Başarısız deneme anahtarı sınıfına göre işaretler.
    """
    ayar, anahtar = _anahtari_bul(depo, anahtar_kimligi)
    baglam = baglam or CagriBaglami(proje=None, kullanici=None, ozellik=DENEME_OZELLIGI)
    model = _deneme_modeli(ayar, anahtar, kademe)
    if not model:
        return DenemeSonucu(False, hatalar.ISTEK_HATALI, MODEL_YOK_CUMLESI, ayar.kod, None, 0, None, anahtar.durum)
    aday = Aday(ayar=ayar, model=model, anahtar=anahtar)
    istek = Istek(
        mesajlar=(Mesaj(ROL_KULLANICI, "Yalnız şu kelimeyi yazın: tamam"),),
        en_cok_belirtec=DENEME_CIKTI_SINIRI,
        # Deneme yalnız anahtarı sınar. Cevabın bitmesi gerekmez.
        dusunme_payi=0,
        sure_siniri=DENEME_SURE_SINIRI,
    )
    baslangic = depo.simdi()
    key_degeri = depo.anahtar_degeri(anahtar_kimligi)
    hata = None
    yanit = None
    try:
        yanit = uyarlayici.cagir(ayar, model, istek, key_degeri, tasiyici or IstekTasiyici(), baslangic)
    except SaglayiciHatasi as saglayici_hatasi:
        hata = saglayici_hatasi
    key_degeri = ""
    simdi = depo.simdi()
    sure_ms = max(0, int((simdi - baslangic) * 1000))
    if hata is None:
        yeni = depo.durum_guncelle(anahtar_kimligi, lambda d: durum.basari(simdi)(durum.yeniden_ac()(d)))
        depo.kullanim_yaz(_kullanim(baglam, aday, simdi, baslangic, 1, SONUC_TAMAM, yanit))
        return DenemeSonucu(True, None, sozler.DENEME_TAMAM, ayar.kod, model, sure_ms, yanit.istek_kimligi, yeni)
    depo.kullanim_yaz(_kullanim(baglam, aday, simdi, baslangic, 1, hata.sinif, None))
    yeni = anahtar.durum
    if hata.sinif in hatalar.GECIS_SINIFLARI:
        yeni = depo.durum_guncelle(anahtar_kimligi, durum.hata(hata.siniflama, simdi), sir_surumu=anahtar.sir_surumu)
    return DenemeSonucu(False, hata.sinif, sozler.SINIF[hata.sinif], ayar.kod, model, sure_ms, hata.istek_kimligi, yeni)
