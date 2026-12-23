"""Anahtar durumunun geçiş kuralları. Saf işlevlerdir: girdi eski durum ve şimdiki an, çıktı yeni durumdur.

Süreli durumlar okunurken biter. Durumu değiştiren zamanlanmış iş yoktur.
Geçiş işlevleri depodaki kilit altında çağrılır. Bu yüzden her işlev en son yazılan durumu görür.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Callable

from . import hatalar as h
from .hatalar import Siniflama
from .turler import DURUM_BEKLIYOR, DURUM_GECERSIZ, DURUM_HAZIR, DURUM_TUKENDI, AnahtarDurumu

# Art arda bu kadar geçici hata devreyi açar.
DEVRE_ESIGI = 3
# Devrenin ilk açık kalma süresi. Deneme yine hata verirse süre iki katına çıkar. Birimi saniyedir.
DEVRE_ILK_SURE = 30.0
DEVRE_EN_UZUN_SURE = 300.0
# Sağlayıcı süre bildirmezse kısa sınırın ilk beklemesi. Her yeni sınır yanıtında süre iki katına çıkar.
SINIR_ILK_BEKLEME = 15.0
SINIR_EN_UZUN_BEKLEME = 900.0
# Sağlayıcının bildirdiği süre bu aralığa çekilir.
BEKLEME_EN_AZ = 1.0
BEKLEME_EN_COK = 86400.0
# Sayaçlar yalnız başarıda sıfırlanır. Günlerce süren arızada üs büyür ve sayı taşar. Üs bu değerde durur.
EN_BUYUK_US = 10

# Ağır durum hafif hatayla hafiflemez.
_AGIRLIK = {DURUM_HAZIR: 0, DURUM_BEKLIYOR: 1, DURUM_TUKENDI: 2, DURUM_GECERSIZ: 3}


def gorunen_durum(d: AnahtarDurumu, simdi: float) -> str:
    """Durumun şimdiki adı. Süresi biten `bekliyor` ve `tukendi` durumu `hazir` görünür."""
    if d.durum in (DURUM_BEKLIYOR, DURUM_TUKENDI) and d.bitis is not None and d.bitis <= simdi:
        return DURUM_HAZIR
    if d.durum == DURUM_BEKLIYOR and d.bitis is None:
        return DURUM_HAZIR
    return d.durum


def devre_acik(d: AnahtarDurumu, simdi: float) -> bool:
    return d.devre_bitis is not None and d.devre_bitis > simdi


def kullanilabilir(d: AnahtarDurumu, simdi: float) -> bool:
    return gorunen_durum(d, simdi) == DURUM_HAZIR and not devre_acik(d, simdi)


def en_erken_acilis(d: AnahtarDurumu, simdi: float) -> float | None:
    """Anahtarın yeniden denenebileceği en erken an. Süresiz durumda `None` döner."""
    durum = gorunen_durum(d, simdi)
    if durum == DURUM_GECERSIZ or (durum != DURUM_HAZIR and d.bitis is None):
        return None
    anlar = [simdi]
    if durum != DURUM_HAZIR:
        anlar.append(d.bitis)
    if devre_acik(d, simdi):
        anlar.append(d.devre_bitis)
    return max(anlar)


def _suresi_biteni_temizle(d: AnahtarDurumu, simdi: float) -> AnahtarDurumu:
    if d.durum != DURUM_HAZIR and gorunen_durum(d, simdi) == DURUM_HAZIR:
        return replace(d, durum=DURUM_HAZIR, bitis=None)
    return d


def basari(simdi: float) -> Callable[[AnahtarDurumu], AnahtarDurumu]:
    """Başarılı istekten sonraki durum. Sayaçlar sıfırlanır.

    Geç gelen başarı, o arada yazılan `bekliyor`, `tukendi` ve `gecersiz` durumunu kaldırmaz.
    """

    def degistir(d: AnahtarDurumu) -> AnahtarDurumu:
        d = _suresi_biteni_temizle(d, simdi)
        return replace(d, ardisik_hata=0, devre_bitis=None, devre_sayaci=0, sinir_sayaci=0, son_kullanim=simdi)

    return degistir


def hata(siniflama: Siniflama, simdi: float) -> Callable[[AnahtarDurumu], AnahtarDurumu]:
    """Başarısız istekten sonraki durum."""
    sinif = siniflama.sinif

    def degistir(d: AnahtarDurumu) -> AnahtarDurumu:
        d = replace(_suresi_biteni_temizle(d, simdi), son_hata_sinifi=sinif)
        if sinif == h.KISA_SINIR:
            if siniflama.bekleme is not None:
                bekleme = min(max(siniflama.bekleme, BEKLEME_EN_AZ), BEKLEME_EN_COK)
            else:
                bekleme = min(SINIR_ILK_BEKLEME * 2 ** min(d.sinir_sayaci, EN_BUYUK_US), SINIR_EN_UZUN_BEKLEME)
            d = replace(d, sinir_sayaci=d.sinir_sayaci + 1)
            return _agirlastir(d, DURUM_BEKLIYOR, simdi + bekleme)
        if sinif == h.KOTA_BITTI:
            return _agirlastir(d, DURUM_TUKENDI, siniflama.sifirlanma)
        if sinif == h.ANAHTAR_GECERSIZ:
            return _agirlastir(d, DURUM_GECERSIZ, None)
        if sinif in h.GECICI_SINIFLAR:
            ardisik = d.ardisik_hata + 1
            if ardisik < DEVRE_ESIGI:
                return replace(d, ardisik_hata=ardisik)
            sayac = d.devre_sayaci + 1
            sure = min(DEVRE_ILK_SURE * 2 ** min(sayac - 1, EN_BUYUK_US), DEVRE_EN_UZUN_SURE)
            return replace(d, ardisik_hata=ardisik, devre_sayaci=sayac, devre_bitis=simdi + sure)
        # İzin hatası ve isteğin kendi hatası anahtarın durumunu değiştirmez.
        return d

    return degistir


def _agirlastir(d: AnahtarDurumu, yeni: str, bitis: float | None) -> AnahtarDurumu:
    """Durumu yalnız ağırlaştırır. Aynı durumda geç olan bitiş anı kalır. Süresiz durum süreliye dönmez."""
    if _AGIRLIK[yeni] < _AGIRLIK[d.durum]:
        return d
    if yeni == d.durum:
        if d.bitis is None and d.durum != DURUM_HAZIR:
            return d
        if bitis is None:
            return replace(d, bitis=None)
        return replace(d, bitis=max(bitis, d.bitis or bitis))
    return replace(d, durum=yeni, bitis=bitis)


def yeniden_ac() -> Callable[[AnahtarDurumu], AnahtarDurumu]:
    """Yöneticinin anahtarı yeniden açması. Durum ve sayaçlar sıfırlanır. Son kullanım zamanı kalır."""

    def degistir(d: AnahtarDurumu) -> AnahtarDurumu:
        return AnahtarDurumu(son_kullanim=d.son_kullanim)

    return degistir
