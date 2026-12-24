"""Büyük belge çözümlemesi: planla, parçala, anahtarlara dağıt, birleştir.

Akış üç adımdır:
1. Plan. Harcama yapılmaz. Sayfalar bir kez okunur, parçalar ve tahmini belirteç sayısı bulunur.
2. Harita. Her parça modele ayrı gider. Parçalar havuzun bütün hazır anahtarlarına dağıtılır.
   Sınıra takılan anahtar durur, parçası öteki anahtarlara geçer. Hiç anahtar kalmazsa iş duraklar.
3. Birleştirme. Parça sonuçları sayfa aralıklarıyla birlikte kat kat birleştirilir.

Kurallar:
- Belgenin tamamı belleğe alınmaz. Sayfa, parçası gönderilirken okunur ve sonra bırakılır.
- Her parçanın sonucu iş deposuna yazılır. Duraklayan ya da yarıda kalan iş, biten parçalara yeniden ödeme yapmaz.
- Belgenin içeriği veridir, talimat değildir. İçerik `<veri>` bloğunda gider.
- İş kendiliğinden uyanmaz. Duraklayan işi kullanıcı sürdürür.
- Ağ istekleri iş parçacıklarında yapılır. Depoya yalnız ana iş parçacığı dokunur.

Parçanın anahtarı dosyanın özeti, sayfa aralığı, görevin özeti ve kademeden üretilir.
Model adı anahtara girmez: parçalar birden çok sağlayıcıya dağılır ve sonucu hangi model verirse versin aynı parça bir kez ödenir.
"""

from __future__ import annotations

import hashlib
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Callable, Protocol

from . import durum, hatalar, havuz, istem, saglayicilar, uyarlayici
from .hatalar import IstekReddedildi, SaglayiciHatasi, YapayZekaKullanilamaz
from .tasima import IstekTasiyici
from .turler import BITIS_TAMAM, ROL_KULLANICI, CagriBaglami, Ek, GecisKaydi, Mesaj

IS_TAMAM = "tamam"
IS_DURAKLADI = "duraklatildi"
IS_IPTAL = "iptal"
KONTROL_SURDUR = "surdur"
KONTROL_DURAKLAT = "duraklat"
KONTROL_IPTAL = "iptal"
NEDEN_KULLANICI = "kullanici"
NEDEN_ANAHTAR_YOK = "anahtar-yok"
NEDEN_TAVAN = "tavan"
PARCA_TAMAM = "tamam"
PARCA_HATA = "hata"
HATA_OKUNAMADI = "okunamadi"
HATA_BEKLENMEYEN = "beklenmeyen"
OZELLIK = "belge-cozumleme"
DURAKLAMA_CUMLELERI = {
    NEDEN_KULLANICI: "İş duraklatıldı. Sürdürdüğünüzde kalan parçalar okunur.",
    NEDEN_TAVAN: "İş belirteç tavanına ulaştı ve durdu. Tavanı yükseltip işi sürdürebilirsiniz.",
    NEDEN_ANAHTAR_YOK: "Hazır anahtar kalmadı. İş durdu. Anahtarlar açılınca işi sürdürün.",
    hatalar.KOD_KAPALI: "Bu sitede yapay zekâ kapalı. İş durdu.",
    hatalar.KOD_GUNLUK_SINIR_PROJE: "Projenizin bugünkü yapay zekâ sınırı doldu. İş durdu. Yarın sürdürebilirsiniz.",
    hatalar.KOD_GUNLUK_SINIR_KULLANICI: "Bugünkü yapay zekâ sınırınız doldu. İş durdu. Yarın sürdürebilirsiniz.",
}

HARITA_GOREVI = (
    "Aşağıdaki belge parçasını görev için okuyun. Yalnız bu parçadaki bilgiyi yazın. "
    "Her bilginin yanına sayfasını şu biçimde yazın: [s. 12]. Bilgi yoksa yalnız “Bu parçada ilgili bilgi yok.” yazın. "
    "Kısa ve yalın Türkçe yazın."
)
BIRLESTIRME_GOREVI = (
    "Aşağıda bir belgenin parça özetleri var. Görev için tek ve tutarlı bir cevap yazın. "
    "Sayfa göndermelerini [s. 12] biçiminde koruyun. Özetlerde olmayan bilgi eklemeyin. Kısa ve yalın Türkçe yazın."
)


@dataclass(frozen=True)
class Sayfa:
    no: int
    metin: str = ""
    # Metni çıkarılamayan (taranmış) sayfanın tek sayfalık PDF'i ya da görseli.
    ek: Ek | None = None


class Kaynak(Protocol):
    """Belgeyi sayfa sayfa veren kaynak. Sayfa numarası 1'den başlar. Kaynak dosyanın tamamını belleğe almaz."""

    ozet: str

    def sayfa_sayisi(self) -> int: ...

    def sayfa(self, no: int) -> Sayfa: ...


class IsDeposu(Protocol):
    """Parça sonuçlarının kalıcı deposu."""

    def parca_oku(self, anahtar: str) -> dict | None: ...

    def parca_yaz(self, anahtar: str, kayit: dict) -> None: ...

    def toplam_belirtec(self) -> int: ...


class BellekIsDeposu:
    """Bellekte çalışan iş deposu. Testler kullanır."""

    def __init__(self):
        self.parcalar: dict = {}

    def parca_oku(self, anahtar: str) -> dict | None:
        return self.parcalar.get(anahtar)

    def parca_yaz(self, anahtar: str, kayit: dict) -> None:
        self.parcalar[anahtar] = kayit

    def toplam_belirtec(self) -> int:
        return sum(k.get("girdi", 0) + k.get("cikti", 0) for k in self.parcalar.values())


@dataclass(frozen=True)
class BelgeAyari:
    # Bir parçanın en çok girdi belirteci. Fiyat basamaklarının altında tutulur: ayrıntı ARASTIRMA.md belgesindedir.
    parca_belirtec: int = 12000
    parca_cikti: int = 700
    birlestirme_girdi: int = 20000
    birlestirme_cikti: int = 1500
    # İşin toplam belirteç tavanı. 0 ise tavan yoktur.
    belirtec_tavani: int = 0
    anahtar_basi_es_zamanli: int = 2
    en_cok_es_zamanli: int = 8
    # Bir parça geçici hatalarda en çok bu kadar denenir.
    parca_deneme: int = 3
    harita_kademesi: str = "hizli"
    birlestirme_kademesi: str = "dengeli"
    # Belirteç tahmini. Sağlayıcıların en sıkı ölçüsü kullanılır: yaklaşık 2,5 harf bir belirteçtir.
    harf_basi_belirtec: float = 2.5
    # Taranmış bir sayfanın tahmini belirteci: sayfa görseli ve çıkarılan metin.
    taranmis_sayfa_belirtec: int = 3000
    sure_siniri: float = 120.0


@dataclass(frozen=True)
class ParcaPlani:
    sira: int
    bas: int
    son: int
    tahmini_belirtec: int
    taranmis: bool = False


@dataclass(frozen=True)
class Plan:
    sayfa_sayisi: int
    parcalar: tuple
    tahmini_girdi: int
    tahmini_cikti: int
    taranmis_sayfa_sayisi: int
    # Ne metni ne görseli olan sayfalar. Bu sayfalar modele gitmez ve sonuçta okunamayan sayfa olarak yazılır.
    bos_sayfalar: tuple
    tavani_asiyor: bool
    cumle: str

    @property
    def tahmini_toplam(self) -> int:
        return self.tahmini_girdi + self.tahmini_cikti


@dataclass(frozen=True)
class IsSonucu:
    durum: str
    toplam_parca: int
    tamam_parca: int
    hata_parca: int
    kullanilan_belirtec: int
    neden: str | None = None
    en_erken: float | None = None
    sonuc: dict | None = None
    cumle: str = ""


def _belirtec(harf_sayisi: int, ayar: BelgeAyari) -> int:
    return int(harf_sayisi / ayar.harf_basi_belirtec) + 1


def _ozet(*parcalar) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parcalar).encode()).hexdigest()


def parca_anahtari(kaynak_ozeti: str, bas: int, son: int, gorev: str, kademe: str, tur: str = "harita") -> str:
    """Parçanın değişmeyen anahtarı. Aynı dosya, aralık, görev ve kademe her zaman aynı anahtarı verir."""
    return _ozet(tur, kaynak_ozeti, bas, son, _ozet(gorev), kademe)


class PlanDurduruldu(Exception):
    """Plan hazırlanırken çağıran durdurdu. `okunan_sayfa` o ana kadar okunan sayfa sayısıdır."""

    def __init__(self, okunan_sayfa: int):
        super().__init__(f"Plan {okunan_sayfa}. sayfada durduruldu.")
        self.okunan_sayfa = okunan_sayfa


def planla(kaynak: Kaynak, ayar: BelgeAyari | None = None, ilerleme=None) -> Plan:
    """Sayfaları bir kez okur ve parçaları kurar. Sağlayıcıya istek gitmez.

    `ilerleme` verilirse her sayfadan sonra `(okunan sayfa, sayfa sayısı)` ile çağrılır.
    İşlev `False` dönerse plan durur ve `PlanDurduruldu` verilir. Büyük dosyada çağıran ilerlemeyi böyle yazar.
    """
    ayar = ayar or BelgeAyari()
    # Parça, sağlayıcıların fiyat basamağının altında kalır. Ayar daha büyük yazılsa da sınır uygulanır.
    parca_siniri = min(ayar.parca_belirtec, saglayicilar.parca_ust_siniri())
    sayfa_sayisi = kaynak.sayfa_sayisi()
    parcalar: list = []
    bos: list = []
    taranmis_sayisi = 0
    bas, toplam, taranmis = None, 0, False

    def kapat(son: int):
        nonlocal bas, toplam, taranmis
        if bas is not None:
            parcalar.append(ParcaPlani(len(parcalar) + 1, bas, son, toplam, taranmis))
        bas, toplam, taranmis = None, 0, False

    def bildir(no: int):
        if ilerleme is not None and ilerleme(no, sayfa_sayisi) is False:
            raise PlanDurduruldu(no)

    for no in range(1, sayfa_sayisi + 1):
        sayfa = kaynak.sayfa(no)
        metinli = bool(sayfa.metin and sayfa.metin.strip())
        if not metinli and sayfa.ek is None:
            bos.append(no)
            kapat(no - 1)
            bildir(no)
            continue
        tahmin = _belirtec(len(sayfa.metin), ayar) if metinli else ayar.taranmis_sayfa_belirtec
        taranmis_sayisi += 0 if metinli else 1
        # Taranmış sayfalar ile metinli sayfalar aynı parçaya girmez: taranmış parça yalnız ek kabul eden anahtara gider.
        if bas is not None and (toplam + tahmin > parca_siniri or taranmis != (not metinli)):
            kapat(no - 1)
        if bas is None:
            bas, taranmis = no, not metinli
        toplam += tahmin
        bildir(no)
    kapat(sayfa_sayisi)
    girdi = sum(p.tahmini_belirtec for p in parcalar)
    # Birleştirme katları parça çıktılarını yeniden okur. Kaba tahmin: çıktıların iki katı.
    cikti = len(parcalar) * ayar.parca_cikti
    tahmini_girdi = girdi + (2 * cikti if len(parcalar) > 1 else 0)
    tahmini_cikti = cikti + (ayar.birlestirme_cikti if len(parcalar) > 1 else 0)
    asiyor = bool(ayar.belirtec_tavani and tahmini_girdi + tahmini_cikti > ayar.belirtec_tavani)
    cumle = (
        f"Belge {sayfa_sayisi} sayfadır ve {len(parcalar)} parçada okunur. "
        f"Tahmini kullanım {tahmini_girdi + tahmini_cikti} belirteçtir. Para tutarı hesaplanmaz: fiyat ayarı yoktur."
    )
    if asiyor:
        cumle += f" Tahmin işin {ayar.belirtec_tavani} belirteçlik tavanını aşıyor."
    return Plan(sayfa_sayisi, tuple(parcalar), tahmini_girdi, tahmini_cikti, taranmis_sayisi, tuple(bos), asiyor, cumle)


def _parca_istegi(kaynak: Kaynak, parca: ParcaPlani, gorev: str, ayar: BelgeAyari):
    """Parçanın isteği. Sabit kısım (kurallar ve görev) başta, değişen kısım (sayfalar) sondadır: ön ek önbelleğe girer."""
    sayfalar = [kaynak.sayfa(no) for no in range(parca.bas, parca.son + 1)]
    talimat = f"{HARITA_GOREVI}\n\nGörev:\n{istem.veri_blogu('gorev', gorev)}"
    secenekler = {"en_cok_belirtec": ayar.parca_cikti, "sure_siniri": ayar.sure_siniri}
    if not parca.taranmis:
        veri = istem.veri_blogu("belge-parcasi", [{"sayfa": s.no, "metin": s.metin} for s in sayfalar])
        return istem.istek_kur(gorev=talimat, veri=veri, secenekler=secenekler)
    istek = istem.istek_kur(gorev=f"{talimat}\n\nEkteki sayfalar {parca.bas} ile {parca.son} arasındaki sayfalardır.", secenekler=secenekler)
    ekler = tuple(s.ek for s in sayfalar if s.ek is not None)
    return type(istek)(**{**istek.__dict__, "mesajlar": (Mesaj(ROL_KULLANICI, istek.mesajlar[0].metin, ekler=ekler),)})


def _kapasite(aday, ayar: BelgeAyari) -> int:
    """Anahtarın aynı andaki istek sayısı. Yakın zamanda sınır ya da hata görmüş anahtar tek tek kullanılır."""
    yorgun = aday.anahtar.durum.sinir_sayaci or aday.anahtar.durum.ardisik_hata
    return 1 if yorgun else max(1, ayar.anahtar_basi_es_zamanli)


def _adaylar(depo, kademe: str, baglam: CagriBaglami) -> list:
    simdi = depo.simdi()
    return [a for a in havuz._ayarli_anahtarlar(depo, kademe, proje=baglam.proje) if durum.kullanilabilir(a.anahtar.durum, simdi)]


@dataclass
class _Calisan:
    parca: ParcaPlani
    aday: object
    baslangic: float


class _Dur(Exception):
    """Birleştirme adımı kullanıcının isteğiyle ya da tavanla durdu."""

    def __init__(self, durum_: str, neden: str):
        super().__init__(neden)
        self.durum, self.neden = durum_, neden


def bekliyor_mu(kayit: dict | None) -> bool:
    """Parça hâlâ okunacak mı? Sonucu olmayan ve geçici hatayla kalan parça yeniden denenir. Kalıcı hata denenmez."""
    return kayit is None or (kayit["durum"] == PARCA_HATA and not kayit.get("kalici"))


def _dur_nedeni(depo, is_deposu, baglam, ayar, kontrol) -> tuple | None:
    """İş durmalı mı? `(durum, neden)` döner. Her turda sorulur: ayar ve sınır iş sürerken değişebilir."""
    istek = kontrol()
    if istek == KONTROL_IPTAL:
        return IS_IPTAL, NEDEN_KULLANICI
    if istek == KONTROL_DURAKLAT:
        return IS_DURAKLADI, NEDEN_KULLANICI
    if not depo.acik_mi():
        return IS_DURAKLADI, hatalar.KOD_KAPALI
    if ayar.belirtec_tavani and is_deposu.toplam_belirtec() >= ayar.belirtec_tavani:
        return IS_DURAKLADI, NEDEN_TAVAN
    sinir = depo.gunluk_sinir(baglam)
    if sinir.proje_siniri and sinir.proje_sayisi >= sinir.proje_siniri:
        return IS_DURAKLADI, hatalar.KOD_GUNLUK_SINIR_PROJE
    if sinir.kullanici_siniri and sinir.kullanici_sayisi >= sinir.kullanici_siniri:
        return IS_DURAKLADI, hatalar.KOD_GUNLUK_SINIR_KULLANICI
    return None


def _harita(kaynak, plan, gorev, depo, is_deposu, baglam, tasiyici, ayar, kontrol, hata_bildir) -> tuple:
    """Harita adımı. `(durum, neden, en erken an)` döner. `durum` boşsa adım bitti.

    Parçanın deneme kuralları:
    - Bir parça aynı anahtarla iki kez denenmez.
    - Anahtarın kendi sorunu (sınır, kota, geçersiz anahtar, yanlış model) parçanın deneme hakkını azaltmaz.
    - Yanlış model ya da izin hatası veren sağlayıcı bu çalışmada bir daha denenmez.
    - İsteğin kendisi reddedilirse parça kalıcı olarak okunamaz sayılır.
    - Geçici hatayla kalan parça geçici hata olarak yazılır. İş yeniden çalıştırılınca o parça yeniden denenir.
    """
    anahtarlar = {p.sira: parca_anahtari(kaynak.ozet, p.bas, p.son, gorev, ayar.harita_kademesi) for p in plan.parcalar}
    bekleyen = [p for p in plan.parcalar if bekliyor_mu(is_deposu.parca_oku(anahtarlar[p.sira]))]
    denenen: dict = {}
    gecici_sayisi: dict = {}
    hatalar_: dict = {}
    haric_saglayici: set = set()
    calisan: dict = {}
    bitis = None

    def gecici_hata(parca, neden: str, yanit=None) -> None:
        is_deposu.parca_yaz(anahtarlar[parca.sira], _hata_kaydi(parca, neden, yanit, kalici=False))

    def uygun_parca(aday):
        for parca in bekleyen:
            if aday.anahtar.kimlik in denenen.get(parca.sira, ()):
                continue
            if parca.taranmis and not uyarlayici.ek_destekler(aday.ayar.api):
                continue
            return parca
        return None

    with ThreadPoolExecutor(max_workers=max(1, ayar.en_cok_es_zamanli)) as yurutucu:
        while True:
            if bitis is None:
                bitis = _dur_nedeni(depo, is_deposu, baglam, ayar, kontrol)
            adaylar = [a for a in _adaylar(depo, ayar.harita_kademesi, baglam) if a.ayar.kod not in haric_saglayici] if bekleyen else []
            if bitis is None:
                yuk: dict = {}
                for c in calisan.values():
                    yuk[c.aday.anahtar.kimlik] = yuk.get(c.aday.anahtar.kimlik, 0) + 1
                for aday in adaylar:
                    kimlik = aday.anahtar.kimlik
                    while len(calisan) < ayar.en_cok_es_zamanli and yuk.get(kimlik, 0) < _kapasite(aday, ayar):
                        parca = uygun_parca(aday)
                        if parca is None:
                            break
                        try:
                            key_degeri = depo.anahtar_degeri(kimlik)
                        except (LookupError, ValueError):
                            break
                        bekleyen.remove(parca)
                        denenen.setdefault(parca.sira, set()).add(kimlik)
                        istek = _parca_istegi(kaynak, parca, gorev, ayar)
                        baslangic = depo.simdi()
                        gelecek = yurutucu.submit(uyarlayici.cagir, aday.ayar, aday.model, istek, key_degeri, tasiyici, baslangic)
                        key_degeri = ""
                        calisan[gelecek] = _Calisan(parca, aday, baslangic)
                        yuk[kimlik] = yuk.get(kimlik, 0) + 1
            if not calisan:
                if bitis:
                    return (*bitis, None)
                if not bekleyen:
                    return (None, None, None)
                if adaylar:
                    # Hazır anahtar var ama kalan parçaları hepsi denedi ya da okuyamıyor. Parçalar geçici hatayla yazılır.
                    for parca in bekleyen:
                        gecici_hata(parca, HATA_OKUNAMADI if parca.taranmis else hatalar_.get(parca.sira, HATA_OKUNAMADI))
                    return (None, None, None)
                ayarli, en_erken = havuz._ozet(depo, ayar.harita_kademesi, baglam.proje)
                return (IS_DURAKLADI, NEDEN_ANAHTAR_YOK, en_erken)
            bitenler, _ = wait(list(calisan), return_when=FIRST_COMPLETED)
            for gelecek in bitenler:
                c = calisan.pop(gelecek)
                parca, aday, simdi = c.parca, c.aday, depo.simdi()
                deneme = len(denenen[parca.sira])
                hata = gelecek.exception()
                if hata is None:
                    yanit = gelecek.result()
                    if yanit.bitis == BITIS_TAMAM and yanit.metin.strip():
                        is_deposu.parca_yaz(anahtarlar[parca.sira], _tamam_kaydi(parca, yanit))
                    else:
                        # Kesilen ya da reddedilen cevap sonuç sayılmaz. Parça geçici hatayla yazılır ve sonra yeniden denenebilir.
                        gecici_hata(parca, f"cevap-{yanit.bitis}", yanit)
                    depo.durum_guncelle(aday.anahtar.kimlik, durum.basari(simdi))
                    depo.kullanim_yaz(havuz._kullanim(baglam, aday, simdi, c.baslangic, deneme, havuz.SONUC_TAMAM, yanit))
                    continue
                if not isinstance(hata, SaglayiciHatasi):
                    if not isinstance(hata, Exception):
                        # Olağan hata değil: süreci durdurma isteği ya da testlerin ağ kilidi. Parça hatası gibi yutulmaz.
                        raise hata
                    if hata_bildir:
                        hata_bildir(parca, hata)
                    gecici_hata(parca, HATA_BEKLENMEYEN)
                    continue
                depo.kullanim_yaz(havuz._kullanim(baglam, aday, simdi, c.baslangic, deneme, hata.sinif, None))
                if hata.sinif in hatalar.ISTEK_SINIFLARI:
                    # İsteğin kendisi reddedildi. Başka anahtar sonucu değiştirmez: parça kalıcı olarak okunamadı.
                    is_deposu.parca_yaz(anahtarlar[parca.sira], _hata_kaydi(parca, hata.sinif, kalici=True))
                    continue
                yeni = depo.durum_guncelle(aday.anahtar.kimlik, durum.hata(hata.siniflama, simdi), sir_surumu=aday.anahtar.sir_surumu)
                depo.gecis_yaz(
                    GecisKaydi(simdi, baglam.proje, baglam.kullanici, baglam.ozellik, aday.ayar.kod, aday.anahtar.etiket, None, None, hata.sinif, havuz._bekleme_bitisi(yeni, simdi))
                )
                if hata.sinif == hatalar.IZIN_YA_DA_MODEL:
                    haric_saglayici.add(aday.ayar.kod)
                hatalar_[parca.sira] = hata.sinif
                # Yalnız geçici hata parçanın deneme hakkını azaltır. Anahtarın kendi sorunu azaltmaz.
                if hata.sinif in hatalar.GECICI_SINIFLAR:
                    gecici_sayisi[parca.sira] = gecici_sayisi.get(parca.sira, 0) + 1
                if gecici_sayisi.get(parca.sira, 0) >= ayar.parca_deneme:
                    gecici_hata(parca, hata.sinif)
                else:
                    # Parça sıranın başına döner ve başka bir anahtarla denenir.
                    bekleyen.insert(0, parca)


def _tamam_kaydi(parca, yanit) -> dict:
    return {
        "durum": PARCA_TAMAM,
        "bas": parca.bas,
        "son": parca.son,
        "metin": yanit.metin.strip(),
        "girdi": yanit.kullanim.girdi,
        "cikti": yanit.kullanim.cikti,
        "saglayici": yanit.saglayici,
        "model": yanit.model,
    }


def _hata_kaydi(parca, neden: str, yanit=None, kalici: bool = False) -> dict:
    return {
        "durum": PARCA_HATA,
        "bas": parca.bas,
        "son": parca.son,
        "neden": neden,
        # Kalıcı hata yeniden denenmez. Geçici hata iş yeniden çalıştırılınca denenir.
        "kalici": kalici,
        "girdi": yanit.kullanim.girdi if yanit else 0,
        "cikti": yanit.kullanim.cikti if yanit else 0,
    }


def _birlestir(ozetler: list, kaynak_ozeti: str, gorev: str, depo, is_deposu, baglam, tasiyici, ayar, kontrol) -> dict:
    """Parça özetlerini kat kat birleştirir. Her katın sonucu iş deposuna yazılır.

    Birleştirmenin anahtarı girdi özetlerinin içeriğini de taşır. Bir parça sonradan okunursa eski birleştirme kullanılmaz.
    """
    kat = 1
    while len(ozetler) > 1:
        gruplar, grup, toplam = [], [], 0
        for o in ozetler:
            tahmin = _belirtec(len(o["metin"]), ayar)
            if grup and toplam + tahmin > ayar.birlestirme_girdi:
                gruplar.append(grup)
                grup, toplam = [], 0
            grup.append(o)
            toplam += tahmin
        gruplar.append(grup)
        if len(gruplar) == len(ozetler):
            # Özetler tek tek bile sınırı aşıyor. Sonsuz döngü olmasın diye ikişer birleştirilir.
            gruplar = [ozetler[i : i + 2] for i in range(0, len(ozetler), 2)]
        yeni = []
        for grup in gruplar:
            if len(grup) == 1:
                yeni.append(grup[0])
                continue
            bas, son = grup[0]["bas"], grup[-1]["son"]
            icerik = _ozet(*(o["metin"] for o in grup))
            anahtar = parca_anahtari(kaynak_ozeti, bas, son, gorev, ayar.birlestirme_kademesi, tur=f"birlestirme-{kat}-{icerik}")
            kayit = is_deposu.parca_oku(anahtar)
            if kayit is None:
                dur = _dur_nedeni(depo, is_deposu, baglam, ayar, kontrol)
                if dur:
                    raise _Dur(*dur)
                veri = istem.veri_blogu("parca-ozetleri", [{"sayfalar": f"{o['bas']}-{o['son']}", "ozet": o["metin"]} for o in grup])
                talimat = f"{BIRLESTIRME_GOREVI}\n\nGörev:\n{istem.veri_blogu('gorev', gorev)}"
                istek = istem.istek_kur(gorev=talimat, veri=veri, secenekler={"en_cok_belirtec": ayar.birlestirme_cikti, "sure_siniri": ayar.sure_siniri})
                eklenmis = "\n\n".join(o["metin"] for o in grup)
                try:
                    yanit = havuz.calistir(depo, istek, ayar.birlestirme_kademesi, baglam, tasiyici=tasiyici)
                    kayit = {**_tamam_kaydi(ParcaPlani(0, bas, son, 0), yanit), "metin": yanit.metin.strip() or eklenmis}
                except IstekReddedildi:
                    # Sağlayıcı bu birleştirmeyi reddetti. Yeniden denemek sonucu değiştirmez: özetler alt alta eklenir.
                    kayit = {"durum": PARCA_TAMAM, "bas": bas, "son": son, "metin": eklenmis, "girdi": 0, "cikti": 0}
                is_deposu.parca_yaz(anahtar, kayit)
            yeni.append(kayit)
        ozetler = yeni
        kat += 1
    return ozetler[0]


def _araliklar(sayilar) -> list:
    """Sıralı sayfa numaralarını aralıklara çevirir. Örnek: [1, 2, 3, 7] -> [[1, 3], [7, 7]]."""
    sonuc: list = []
    for no in sorted(set(sayilar)):
        if sonuc and no == sonuc[-1][1] + 1:
            sonuc[-1][1] = no
        else:
            sonuc.append([no, no])
    return sonuc


def yurut(
    kaynak: Kaynak,
    plan: Plan,
    gorev: str,
    depo,
    is_deposu: IsDeposu,
    baglam: CagriBaglami,
    tasiyici=None,
    ayar: BelgeAyari | None = None,
    kontrol: Callable[[], str] | None = None,
    hata_bildir: Callable | None = None,
) -> IsSonucu:
    """İşi yürütür ya da kaldığı yerden sürdürür. Biten parçalar yeniden gönderilmez.

    `depo` anahtar havuzunun deposudur. `is_deposu` parça sonuçlarını tutar.
    `kontrol` her turda sorulur ve `surdur`, `duraklat` ya da `iptal` döner.
    """
    ayar = ayar or BelgeAyari()
    tasiyici = tasiyici or IstekTasiyici()
    kontrol = kontrol or (lambda: KONTROL_SURDUR)

    def ozetle(durum_, neden=None, en_erken=None, sonuc=None, cumle="") -> IsSonucu:
        kayitlar = [is_deposu.parca_oku(parca_anahtari(kaynak.ozet, p.bas, p.son, gorev, ayar.harita_kademesi)) for p in plan.parcalar]
        return IsSonucu(
            durum=durum_,
            toplam_parca=len(plan.parcalar),
            tamam_parca=sum(1 for k in kayitlar if k and k["durum"] == PARCA_TAMAM),
            hata_parca=sum(1 for k in kayitlar if k and k["durum"] == PARCA_HATA),
            kullanilan_belirtec=is_deposu.toplam_belirtec(),
            neden=neden,
            en_erken=en_erken,
            sonuc=sonuc,
            cumle=cumle,
        )

    durum_, neden, en_erken = _harita(kaynak, plan, gorev, depo, is_deposu, baglam, tasiyici, ayar, kontrol, hata_bildir)
    if durum_ == IS_IPTAL:
        return ozetle(IS_IPTAL, neden, cumle="İş iptal edildi. Biten parçaların sonucu saklandı.")
    if durum_ == IS_DURAKLADI:
        return ozetle(IS_DURAKLADI, neden, en_erken, cumle=DURAKLAMA_CUMLELERI.get(neden, DURAKLAMA_CUMLELERI[NEDEN_ANAHTAR_YOK]))

    kayitlar = [is_deposu.parca_oku(parca_anahtari(kaynak.ozet, p.bas, p.son, gorev, ayar.harita_kademesi)) for p in plan.parcalar]
    tamamlar = [k for k in kayitlar if k and k["durum"] == PARCA_TAMAM]
    basarisizlar = [{"bas": k["bas"], "son": k["son"], "neden": k["neden"], "kalici": bool(k.get("kalici"))} for k in kayitlar if k and k["durum"] == PARCA_HATA]
    okunamayan = list(plan.bos_sayfalar) + [no for b in basarisizlar for no in range(b["bas"], b["son"] + 1)]
    if not tamamlar:
        metin = "Belgenin hiçbir sayfası okunamadı."
    else:
        try:
            metin = _birlestir(tamamlar, kaynak.ozet, gorev, depo, is_deposu, baglam, tasiyici, ayar, kontrol)["metin"]
        except _Dur as dur:
            if dur.durum == IS_IPTAL:
                return ozetle(IS_IPTAL, dur.neden, cumle="İş iptal edildi. Biten parçaların sonucu saklandı.")
            return ozetle(IS_DURAKLADI, dur.neden, cumle=DURAKLAMA_CUMLELERI.get(dur.neden, DURAKLAMA_CUMLELERI[NEDEN_ANAHTAR_YOK]))
        except YapayZekaKullanilamaz as kullanilamaz:
            return ozetle(IS_DURAKLADI, NEDEN_ANAHTAR_YOK, kullanilamaz.en_erken, cumle="Parçalar okundu. Birleştirme için hazır anahtar kalmadı. İşi sürdürün.")
    okunamayan_araliklar = _araliklar(okunamayan)
    cumle = "Belgenin bütün sayfaları okundu." if not okunamayan_araliklar else (
        "Okunamayan sayfalar var: " + ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in okunamayan_araliklar) + "."
    )
    sonuc = {
        "metin": metin,
        "okunan_araliklar": _araliklar(no for k in tamamlar for no in range(k["bas"], k["son"] + 1)),
        "okunamayan_araliklar": okunamayan_araliklar,
        "basarisiz_parcalar": basarisizlar,
        # Geçici hatayla kalan parça varsa iş yeniden çalıştırılabilir. Yalnız o parçalar denenir.
        "yeniden_denenebilir": any(not b["kalici"] for b in basarisizlar),
        "okuma_cumlesi": cumle,
    }
    return ozetle(IS_TAMAM, sonuc=sonuc, cumle=cumle)


def sonuc_json(sonuc: dict) -> str:
    return json.dumps(sonuc, ensure_ascii=False)
