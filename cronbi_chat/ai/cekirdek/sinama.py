"""Testlerin ortak yardımcıları: sahte taşıyıcı, sahte saat ve ağ kilidi. Ağa çıkılmaz.

Ağ kilidi testlerin ikinci güvenlik ağıdır. Birinci ağ, testin verdiği sahte taşıyıcıdır.
Test sahte taşıyıcıyı unutursa istek gerçek taşıyıcıya düşer. Kilit o isteği bağlantı açılmadan durdurur.

Kural: yapay zekâ paketlerindeki her test dosyası yüklenirken `ag_kilidini_kur()` çağırır.
Kuralı `ag_kilidi_ihlalleri` denetler. Denetimin testi `test_ag_kilidi.py` dosyasındadır.
Bu dosyayı yüklemek kilidi kurmaz. Uygulama kodu kilidi hiç kurmaz: kilit yalnız testlerde vardır.
"""

from __future__ import annotations

import ast
import json
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

from . import tasima
from .tasima import HamYanit

YASAK_CUMLESI = (
    "Test gerçek sağlayıcıya istek göndermeye çalıştı. İstek gönderilmedi. "
    "Testte sahte taşıyıcı kullanın: `SahteTasiyici`."
)
KILIT_ISLEVI = "ag_kilidini_kur"
# Test dosyası bu kitaplıkları yüklerse ağa kendisi çıkabilir. Çalışan sunucuya istek atan dosya adıyla izin alır.
AG_KITAPLIKLARI = ("requests", "urllib3", "httpx", "aiohttp", "socket", "http", "urllib.request")
# Anahtar deneme ucu sağlayıcıya gerçek istek gönderir. Çalışan sunucuda ağ kilidi yoktur. Ucun yolu bu parçayla biter.
YASAK_YOL_SONU = "/dene"


class GercekSaglayiciYasak(BaseException):
    """Test gerçek sağlayıcıya gitmeye çalıştı.

    Tür bilerek `Exception` değildir. Katman beklenmeyen hatayı `except Exception` ile tutar ve kurallı cevap verir.
    Bu hata o yakalamadan kaçar: test sessizce geçmez, açık bir hatayla kalır.
    """


# Asıl işlev, kilit kurulmadan önce alınır. Test dosyaları bu ada uzanamaz: `ag_kilidi_ihlalleri` yakalar.
_ASIL_GONDER = tasima.IstekTasiyici.__dict__["gonder"]


def _yasak_gonder(self, adres: str, secret_basliklar: dict, govde: dict, sure_siniri: float) -> HamYanit:
    # İleti adresi, başlıkları ve gövdeyi taşımaz.
    raise GercekSaglayiciYasak(YASAK_CUMLESI)


def ag_kilidini_kur() -> None:
    """Gerçek taşıyıcının `gonder` işlevini kilitler. İkinci çağrı bir şey değiştirmez. Kilidi kaldıran işlev yoktur."""
    if not ag_kilidi_kurulu():
        tasima.IstekTasiyici.gonder = _yasak_gonder


def ag_kilidi_kurulu() -> bool:
    return tasima.IstekTasiyici.__dict__.get("gonder") is _yasak_gonder


@contextmanager
def asil_tasiyici(sahte_kitaplik):
    """Gerçek taşıyıcının asıl `gonder` işlevini yalnız sahte `requests` modülüyle açar. Blok bitince kilit geri kurulur.

    Gerçek taşıyıcının kendi testleri bu bloğu kullanır. `sahte_kitaplik` testin elle kurduğu modüldür.
    Diskten yüklenen modül kabul edilmez: o modül gerçek kitaplık olabilir.
    """
    elle_kurulmus = isinstance(sahte_kitaplik, type(sys)) and getattr(sahte_kitaplik, "__spec__", None) is None
    if not elle_kurulmus or hasattr(sahte_kitaplik, "__file__"):
        raise ValueError("Asıl taşıyıcı yalnız testin elle kurduğu sahte `requests` modülüyle açılır.")
    onceki_kitaplik = sys.modules.get("requests")
    onceki_islev = tasima.IstekTasiyici.__dict__["gonder"]
    sys.modules["requests"] = sahte_kitaplik
    tasima.IstekTasiyici.gonder = _ASIL_GONDER
    try:
        yield
    finally:
        tasima.IstekTasiyici.gonder = onceki_islev
        if onceki_kitaplik is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = onceki_kitaplik


def _kilidi_kurar(agac: ast.Module) -> bool:
    """Dosya yüklenirken kilidi kuruyor mu? Yalnız dosyanın en üst düzeyindeki çağrı sayılır."""
    for dugum in agac.body:
        if isinstance(dugum, ast.Expr) and isinstance(dugum.value, ast.Call):
            islev = dugum.value.func
            if getattr(islev, "id", None) == KILIT_ISLEVI or getattr(islev, "attr", None) == KILIT_ISLEVI:
                return True
    return False


def _kilidi_soker(agac: ast.Module) -> bool:
    """Dosya gerçek taşıyıcının `gonder` işlevini değiştiriyor ya da asıl işleve uzanıyor mu?"""
    for dugum in ast.walk(agac):
        if isinstance(dugum, (ast.Name, ast.Attribute)) and "_ASIL_GONDER" in (getattr(dugum, "id", ""), getattr(dugum, "attr", "")):
            return True
        # `patch.object(..., "gonder")`, `patch("....gonder")` ve `setattr(..., "gonder", ...)`.
        if isinstance(dugum, ast.Constant) and isinstance(dugum.value, str) and (dugum.value == "gonder" or dugum.value.endswith(".gonder") or dugum.value == "_ASIL_GONDER"):
            return True
        hedefler = []
        if isinstance(dugum, (ast.Assign, ast.Delete)):
            hedefler = dugum.targets
        elif isinstance(dugum, (ast.AugAssign, ast.AnnAssign)):
            hedefler = [dugum.target]
        if any(isinstance(h, ast.Attribute) and h.attr == "gonder" for h in hedefler):
            return True
    return False


def _ag_kitapliklari(agac: ast.Module) -> list:
    bulunan = []
    for dugum in ast.walk(agac):
        adlar = []
        if isinstance(dugum, ast.Import):
            adlar = [takma.name for takma in dugum.names]
        elif isinstance(dugum, ast.ImportFrom) and dugum.module and not dugum.level:
            # `from urllib import request` de yakalanır: modülün adı içe aktarılan adla birlikte denenir.
            adlar = [dugum.module, *(f"{dugum.module}.{takma.name}" for takma in dugum.names)]
        for ad in adlar:
            if ad in AG_KITAPLIKLARI or ad.split(".")[0] in AG_KITAPLIKLARI:
                bulunan.append(ad)
    return bulunan


def ag_kilidi_ihlalleri(klasor: Path, http_dosyalari: tuple = ()) -> list:
    """Klasördeki test dosyalarının ağ kilidi ihlalleri. Liste boşsa hiçbir dosya kilidi atlamıyor.

    Üç kural denetlenir:
    1. Her test dosyası yüklenirken `ag_kilidini_kur()` çağırır.
    2. Hiçbir test dosyası gerçek taşıyıcının `gonder` işlevini değiştirmez ve asıl işleve uzanmaz.
    3. Hiçbir test dosyası ağ kitaplığı yüklemez. `http_dosyalari` içindeki dosya çalışan sunucuya istek atar ve izinlidir.
       O dosya anahtar deneme ucunu çağıramaz: çalışan sunucuda ağ kilidi yoktur.

    Denetim dosyanın metnine bakar, çalışan koda bakmaz. Çalışırken kurulan ad ve `importlib` ile yüklenen kitaplık görülmez.
    Asıl koruma kilidin kendisidir: kilit kuruluyken gerçek taşıyıcı hiçbir yoldan istek gönderemez.
    """
    ihlaller = []
    for dosya in sorted(Path(klasor).glob("test_*.py")):
        agac = ast.parse(dosya.read_text(encoding="utf-8"), filename=str(dosya))
        if not _kilidi_kurar(agac):
            ihlaller.append(f"{dosya.name}: ağ kilidini kurmuyor. Dosya yüklenirken `{KILIT_ISLEVI}()` çağırmalı.")
        if _kilidi_soker(agac):
            ihlaller.append(f"{dosya.name}: gerçek taşıyıcının `gonder` işlevini değiştiriyor ya da asıl işleve uzanıyor.")
        kitapliklar = _ag_kitapliklari(agac)
        if kitapliklar and dosya.name not in http_dosyalari:
            ihlaller.append(f"{dosya.name}: ağ kitaplığı yüklüyor: {', '.join(sorted(set(kitapliklar)))}.")
        if dosya.name in http_dosyalari:
            metinler = [d.value for d in ast.walk(agac) if isinstance(d, ast.Constant) and isinstance(d.value, str)]
            # Yol metni ucun yoluyla biter. Biçimli metinde son parça da öyle biter: `f"anahtarlar/{kimlik}/dene"`.
            if any(m.rstrip("/").endswith(YASAK_YOL_SONU) for m in metinler):
                ihlaller.append(f"{dosya.name}: anahtar deneme ucunu çağırıyor (`{YASAK_YOL_SONU}`). Çalışan sunucuda ağ kilidi yoktur.")
    return ihlaller


def yanit(durum: int = 200, govde=None, basliklar: dict | None = None) -> HamYanit:
    metin = govde if isinstance(govde, str) else json.dumps(govde if govde is not None else {})
    return HamYanit(durum=durum, basliklar={a.lower(): d for a, d in (basliklar or {}).items()}, metin=metin)


class SahteTasiyici:
    """Sıradaki hazır yanıtı döner. Yanıt bir hata nesnesiyse hatayı verir. Yanıt bir işlevse işlevi çağırır.

    `cagrilar` her isteğin adresini, başlıklarını ve gövdesini tutar. Yalnız testte kullanılır.
    """

    def __init__(self, *yanitlar):
        self._yanitlar = list(yanitlar)
        self._kilit = threading.Lock()
        self.cagrilar: list = []

    def gonder(self, adres: str, secret_basliklar: dict, govde: dict, sure_siniri: float) -> HamYanit:
        with self._kilit:
            self.cagrilar.append({"adres": adres, "basliklar": dict(secret_basliklar), "govde": govde, "sure": sure_siniri})
            if not self._yanitlar:
                raise AssertionError("Sahte taşıyıcıda hazır yanıt kalmadı.")
            siradaki = self._yanitlar.pop(0)
        if isinstance(siradaki, BaseException):
            raise siradaki
        if callable(siradaki):
            return siradaki(adres, secret_basliklar, govde)
        return siradaki


class SahteSaat:
    def __init__(self, an: float = 1_800_000_000.0):
        self.an = an

    def __call__(self) -> float:
        return self.an

    def ilerle(self, saniye: float) -> None:
        self.an += saniye
