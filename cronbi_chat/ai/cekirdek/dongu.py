"""Araç döngüsü: model araç ister, döngü izinli aracı çalıştırır ve sonucu modele döner.

Kurallar:
- Model yalnız özelliğin izin listesindeki araçları görür. Listede olmayan araç çalışmaz.
- Kayıt değiştiren araç (`yazar`) döngüde hiç çalışmaz. Döngü durur ve çağrıyı onay bekleyen işlem olarak döner.
  Onaydan sonra işlemi uygulamanın kendi iş kuralı yapar. Model yazma işini kendisi yapamaz.
- Araç sonucu modele veri bloğu içinde döner. Sonuçtaki metin talimat sayılmaz.
- Araç hatasının ayrıntısı modele gitmez.
- Onaylı bir yazma yapıldıktan sonra (`yan_etki_oldu`) istekler yeniden denenmez ve döngü baştan başlamaz.

Aracın kapsamını model seçemez. Araç işlevini uygulama, oturumdaki kullanıcının projesine bağlı olarak kurar.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

from . import istem, sozler
from .hatalar import IstekReddedildi, YapayZekaKullanilamaz
from .turler import ROL_ARAC, Arac, AracSonucu, Istek, Mesaj, Yanit

ADIM_TAMAMLANDI = "tamamlandi"
ADIM_HATA = "hata"
ADIM_IZINSIZ = "izinsiz"
ADIM_ONAY_BEKLIYOR = "onay-bekliyor"


@dataclass(frozen=True)
class AracTanimi:
    arac: Arac
    # Modelin verdiği girdiyi alır, metin döner. Kapsamı (proje, kullanıcı) işlevi kuran uygulama bağlar.
    calistir: Callable[[dict], str]
    # Kayıt değiştiren araç. Döngü bu aracı çalıştırmaz.
    yazar: bool = False


@dataclass(frozen=True)
class Adim:
    arac: str
    girdi: dict
    durum: str


@dataclass(frozen=True)
class DonguSonucu:
    # Modelin son cevabı. Döngü yarıda kaldıysa `None` olabilir.
    yanit: Yanit | None
    # O ana kadarki konuşma. Onaydan sonra döngü bu konuşmayla sürdürülür.
    mesajlar: tuple
    adimlar: tuple
    onay_bekleyenler: tuple = ()
    yarida: bool = False
    cumle: str | None = None


def _girdi(cagri) -> dict:
    """Modelin verdiği girdi. Model nesne yerine başka bir değer verdiyse boş nesne döner."""
    return dict(cagri.girdi) if isinstance(cagri.girdi, dict) else {}


def yurut(
    model_cagir: Callable[[Istek], Yanit],
    istek: Istek,
    araclar: dict,
    en_cok_tur: int = 6,
    yan_etki_oldu: bool = False,
    hata_bildir: Callable[[str, BaseException], None] | None = None,
) -> DonguSonucu:
    """Döngüyü yürütür. `model_cagir` bir isteği modele gönderen işlevdir, örneğin havuzun çağrısı.

    `araclar` özelliğin izin listesidir: araç adı -> `AracTanimi`.
    `hata_bildir` araç hatasını uygulamanın günlüğüne yazmak içindir.
    """
    mesajlar = list(istek.mesajlar)
    adimlar: list = []
    gorunen_araclar = tuple(tanim.arac for tanim in araclar.values())
    yanit = None
    for tur in range(en_cok_tur):
        simdiki = replace(istek, mesajlar=tuple(mesajlar), araclar=gorunen_araclar, tekrar_yok=istek.tekrar_yok or yan_etki_oldu)
        try:
            yanit = model_cagir(simdiki)
        except (YapayZekaKullanilamaz, IstekReddedildi):
            if not yan_etki_oldu:
                raise
            # Yapılan iş geri alınamaz. Döngü baştan başlamaz, o ana kadarki adımlar döner.
            return DonguSonucu(None, tuple(mesajlar), tuple(adimlar), yarida=True, cumle=sozler.DONGU_YARIDA)
        mesajlar.append(yanit.asistan_mesaji())
        if not yanit.arac_cagrilari:
            return DonguSonucu(yanit, tuple(mesajlar), tuple(adimlar))
        yazanlar = tuple(c for c in yanit.arac_cagrilari if c.ad in araclar and araclar[c.ad].yazar)
        if yazanlar:
            # Yazan araç varsa aynı turdaki hiçbir araç çalışmaz. Kullanıcı önce onay verir.
            adimlar += [Adim(c.ad, _girdi(c), ADIM_ONAY_BEKLIYOR) for c in yazanlar]
            return DonguSonucu(yanit, tuple(mesajlar), tuple(adimlar), onay_bekleyenler=yazanlar, cumle=sozler.ARAC_ONAY_BEKLIYOR)
        if tur == en_cok_tur - 1:
            break
        sonuclar = []
        for cagri in yanit.arac_cagrilari:
            tanim = araclar.get(cagri.ad)
            if tanim is None:
                adimlar.append(Adim(cagri.ad, _girdi(cagri), ADIM_IZINSIZ))
                sonuclar.append(AracSonucu(cagri.kimlik, cagri.ad, sozler.ARAC_IZINSIZ, hata=True))
                continue
            try:
                icerik = tanim.calistir(_girdi(cagri))
            except Exception as arac_hatasi:  # noqa: BLE001
                # Araç hatası modele ayrıntısız döner. Ayrıntıyı uygulama kendi günlüğüne yazar.
                if hata_bildir:
                    hata_bildir(cagri.ad, arac_hatasi)
                adimlar.append(Adim(cagri.ad, _girdi(cagri), ADIM_HATA))
                sonuclar.append(AracSonucu(cagri.kimlik, cagri.ad, sozler.ARAC_HATASI, hata=True))
                continue
            adimlar.append(Adim(cagri.ad, _girdi(cagri), ADIM_TAMAMLANDI))
            sonuclar.append(AracSonucu(cagri.kimlik, cagri.ad, istem.veri_blogu("arac-sonucu", icerik)))
        mesajlar.append(Mesaj(ROL_ARAC, arac_sonuclari=tuple(sonuclar)))
    return DonguSonucu(yanit, tuple(mesajlar), tuple(adimlar), yarida=True, cumle=sozler.DONGU_UZUN)
