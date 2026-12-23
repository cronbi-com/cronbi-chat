"""Model metninin saf denetimleri: uydurma sayı, dayanak ve kişisel bilgi maskesi.

Model yalnız kendisine verilen veriyle yazar. Metinde veride olmayan bir sayı varsa metin atılır.
Böylece model bir tutarı, bir tarihi ya da bir sayımı uyduramaz.
"""

from __future__ import annotations

import json
import re

_SAYI = re.compile(r"\d+(?:[.,]\d+)*")
_RAKAM_DIZISI = re.compile(r"\d+")
_EPOSTA = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# En az 10 rakam taşıyan dizi: telefon, kimlik ya da hesap numarası olabilir. Ayraçlar boşluk, tire, nokta ve parantezdir.
_UZUN_NUMARA = re.compile(r"\+?\d[\d\s().\-]{8,}\d")
_TARIHE_BENZER = re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{4}")
EPOSTA_MASKESI = "[e-posta]"
NUMARA_MASKESI = "[numara]"
# Tek rakam serbesttir: "2 fırsat" gibi küçük sayımlar veride ayrı bir sayı olarak durmayabilir.
SERBEST_SINIR = 9


class MetinGecersiz(ValueError):
    """Modelin metni denetimden geçmedi. `kod` nedenini söyler."""

    def __init__(self, kod: str):
        super().__init__(kod)
        self.kod = kod


def kisisel_maskele(metin):
    """Serbest metindeki e-posta adresini ve uzun numarayı maskeler. Metin olmayan değer aynen döner."""
    if not isinstance(metin, str):
        return metin
    metin = _EPOSTA.sub(EPOSTA_MASKESI, metin)

    def numara(eslesme):
        parca = eslesme.group(0)
        # Tarih de rakam dizisidir. Tarih maskelenmez: açıklama tarihe dayanır.
        if _TARIHE_BENZER.search(parca) or len(re.sub(r"\D", "", parca)) < 10:
            return parca
        return NUMARA_MASKESI

    return _UZUN_NUMARA.sub(numara, metin)


def _sifirsiz(rakamlar: str) -> str:
    return rakamlar.lstrip("0") or "0"


def veri_sayilari(veri) -> set:
    """Verideki bütün sayıların karşılaştırma biçimleri. Metinlerin içindeki rakam dizileri de sayılır."""
    bulunan: set = set()

    def ekle_sayi(deger) -> None:
        if isinstance(deger, bool):
            return
        if isinstance(deger, int):
            bulunan.add(str(abs(deger)))
            return
        tam = round(abs(deger))
        if abs(abs(deger) - tam) < 1e-9:
            bulunan.add(str(tam))
            return
        for basamak in (1, 2):
            yazim = f"{abs(deger):.{basamak}f}"
            bulunan.add(yazim)
            bulunan.add(yazim.rstrip("0").rstrip("."))
        # Oran yüzde olarak da yazılabilir: 0,25 için 25.
        if abs(deger) <= 1:
            yuzde = abs(deger) * 100
            bulunan.add(str(round(yuzde)) if abs(yuzde - round(yuzde)) < 1e-9 else f"{yuzde:.1f}")

    def gez(deger) -> None:
        if isinstance(deger, dict):
            for anahtar, alt in deger.items():
                gez(anahtar)
                gez(alt)
        elif isinstance(deger, (list, tuple)):
            for alt in deger:
                gez(alt)
        elif isinstance(deger, (int, float)):
            ekle_sayi(deger)
        elif isinstance(deger, str):
            for dizi in _RAKAM_DIZISI.findall(deger):
                bulunan.add(_sifirsiz(dizi))
            for sayi in _SAYI.findall(deger):
                bulunan.add(sayi.replace(",", "."))

    gez(veri)
    return bulunan


def uydurma_sayilar(metin: str, veri) -> list:
    """Metindeki, veride karşılığı olmayan sayılar. Liste boşsa metin bu denetimden geçer."""
    bilinen = veri_sayilari(veri)
    uydurma = []
    for sayi in _SAYI.findall(metin or ""):
        parcalar = [_sifirsiz(p) for p in _RAKAM_DIZISI.findall(sayi)]
        birlesik = _sifirsiz("".join(_RAKAM_DIZISI.findall(sayi)))
        if len(birlesik) == 1 and int(birlesik) <= SERBEST_SINIR:
            continue
        adaylar = {sayi.replace(",", "."), birlesik}
        # "12.500,50" yazımı: nokta binlik, virgül ondalık ayracıdır.
        if "," in sayi:
            tam, _, kesir = sayi.rpartition(",")
            adaylar.add(f"{_sifirsiz(tam.replace('.', ''))}.{kesir}")
            adaylar.add(f"{_sifirsiz(tam.replace('.', ''))}.{kesir}".rstrip("0").rstrip("."))
        if adaylar & bilinen:
            continue
        # "23.12.2026" gibi yazımda her parça ayrı bir sayıdır.
        if len(parcalar) > 1 and all(p in bilinen or (len(p) == 1) for p in parcalar):
            continue
        uydurma.append(sayi)
    return uydurma


def metni_dogrula(metin, veri, en_cok_harf: int, cok_satir: bool = True) -> str:
    """Modelin metnini denetler: dolu, sınırın içinde ve uydurma sayısız olmalı. Temiz metni döner."""
    if not isinstance(metin, str) or not metin.strip():
        raise MetinGecersiz("bos")
    metin = metin.strip() if cok_satir else " ".join(metin.split())
    if len(metin) > en_cok_harf:
        raise MetinGecersiz("uzun")
    if "<veri" in metin or "</veri>" in metin:
        raise MetinGecersiz("bicim")
    if uydurma_sayilar(metin, veri):
        raise MetinGecersiz("uydurma-sayi")
    return metin


def dayanagi_dogrula(dayanak, adim_sayisi: int) -> list:
    """Modelin gösterdiği adım numaralarını denetler. Liste dolu olmalı ve her numara izde bulunmalı."""
    if not isinstance(dayanak, list) or not dayanak:
        raise MetinGecersiz("dayanak-yok")
    temiz = []
    for no in dayanak:
        if isinstance(no, bool) or not isinstance(no, int) or not 1 <= no <= adim_sayisi:
            raise MetinGecersiz("dayanak-gecersiz")
        if no not in temiz:
            temiz.append(no)
    return temiz


def veri_metni(veri) -> str:
    return json.dumps(veri, ensure_ascii=False, sort_keys=True, default=str)
