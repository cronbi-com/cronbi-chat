"""Ağ kilidinin testleri: hiçbir test gerçek sağlayıcıya gidemez. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_ag_kilidi`

Ağ kilidi ikinci güvenlik ağıdır. Birinci ağ, testin verdiği sahte taşıyıcıdır.
Test sahte taşıyıcıyı unutursa istek gerçek taşıyıcıya düşer. Kilit o isteği ağa çıkmadan durdurur.

Bu dosyadaki hiçbir test gerçek istek göndermez. Kilidin çalıştığı, korunan işlevin hata vermesiyle kanıtlanır.
Kilit bozulsa bile istek çıkmaz: testler `requests` kitaplığının yerine sahte modül koyar ve çağrıyı sayar.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from . import belge, havuz, saglayicilar, sinama, tasima
from .depo import BellekDeposu
from .sinama import SahteSaat, SahteTasiyici, yanit
from .test_belge import SahteKaynak
from .turler import ROL_KULLANICI, CagriBaglami, Istek, Mesaj

sinama.ag_kilidini_kur()

KEY = "sk-ant-AG-KILIDI-TEST-ANAHTARI-0123456789"
ADRES = "https://api.anthropic.com/v1/messages"
SORU = Istek(mesajlar=(Mesaj(ROL_KULLANICI, "Merhaba"),))
BAGLAM = CagriBaglami(proje="istoc", kullanici="murat@ornek.test", ozellik="test")
TAMAM = {"content": [{"type": "text", "text": "a"}], "stop_reason": "end_turn", "usage": {}}
PAKET = __package__
# Paketin kökü: paket adındaki her parça için bir üst klasör. Klasör başka uygulamaya kopyalanınca da doğru çıkar.
KOK = Path(__file__).resolve().parents[len(PAKET.split("."))]


def sayan_kitaplik(gorulen: list):
    """`requests` kitaplığının yerine konan sahte modül. Çağrıyı yazar, ağa çıkmaz."""
    modul = types.ModuleType("requests")
    modul.RequestException = type("RequestException", (Exception,), {})
    modul.Timeout = type("Timeout", (modul.RequestException,), {})

    def post(adres, **secenekler):
        gorulen.append(adres)
        return types.SimpleNamespace(status_code=200, headers={}, text="{}", content=b"{}")

    modul.post = post
    return modul


def temiz_surec(kod: str) -> subprocess.CompletedProcess:
    """Kodu yeni bir Python sürecinde çalıştırır. O süreçte hiçbir test dosyası yüklü değildir."""
    return subprocess.run([sys.executable, "-c", kod], cwd=KOK, capture_output=True, text=True, timeout=60)


class Kilit(unittest.TestCase):
    def setUp(self):
        self.gorulen: list = []
        yama = patch.dict(sys.modules, {"requests": sayan_kitaplik(self.gorulen)})
        yama.start()
        self.addCleanup(yama.stop)

    def depo(self) -> BellekDeposu:
        depo = BellekDeposu(saat=SahteSaat())
        depo.saglayici_ekle(saglayicilar.varsayilan_ayar("anthropic", sira=1))
        self.kimlik = depo.anahtar_ekle("anthropic", "Ana anahtar", KEY, sira=1)
        return depo

    def test_kilit_kuruludur(self):
        self.assertTrue(sinama.ag_kilidi_kurulu())

    def test_gercek_tasiyici_istek_gondermeden_hata_verir(self):
        with self.assertRaises(sinama.GercekSaglayiciYasak) as yakalanan:
            tasima.IstekTasiyici().gonder(ADRES, {"x-api-key": KEY}, {"a": 1}, 5.0)
        # Kitaplığa hiç gidilmedi: hata bağlantı açılmadan önce verildi.
        self.assertEqual(self.gorulen, [])
        ileti = str(yakalanan.exception)
        self.assertIn("gerçek sağlayıcıya", ileti)
        self.assertIn("SahteTasiyici", ileti)
        # Hatanın iletisi anahtarı ve adresi taşımaz.
        self.assertNotIn(KEY, ileti)
        self.assertNotIn(ADRES, ileti)

    def test_tasiyici_verilmeyen_havuz_cagrisi_istek_gondermeden_hata_verir(self):
        """Test sahte taşıyıcıyı unutursa havuz gerçek taşıyıcıyı seçer. Kilit o çağrıyı durdurur."""
        depo = self.depo()
        with self.assertRaises(sinama.GercekSaglayiciYasak):
            havuz.calistir(depo, SORU, "dengeli", BAGLAM)
        with self.assertRaises(sinama.GercekSaglayiciYasak):
            havuz.anahtar_dene(depo, self.kimlik)
        self.assertEqual(self.gorulen, [])

    def test_belge_cozumlemesi_tasiyici_verilmezse_istek_gondermeden_hata_verir(self):
        """Belge parçaları iş parçacıklarında gönderilir. Kilidin hatası parça hatası gibi yutulmaz: iş açık hatayla kalır."""
        kaynak = SahteKaynak(4)
        ayar = belge.BelgeAyari(parca_belirtec=600)
        plan = belge.planla(kaynak, ayar)
        is_deposu = belge.BellekIsDeposu()
        with self.assertRaises(sinama.GercekSaglayiciYasak):
            belge.yurut(kaynak, plan, "Belgeyi özetleyin.", self.depo(), is_deposu, BAGLAM, ayar=ayar)
        self.assertEqual(self.gorulen, [])
        # Hata parça sonucu olarak saklanmadı.
        self.assertEqual(is_deposu.toplam_belirtec(), 0)

    def test_hata_genis_yakalamadan_kacar(self):
        """Katman beklenmeyen hatayı `except Exception` ile yutar ve kurallı cevap verir. Bu hata yutulmamalıdır."""
        self.assertFalse(issubclass(sinama.GercekSaglayiciYasak, Exception))
        try:
            tasima.IstekTasiyici().gonder(ADRES, {}, {}, 1.0)
        except Exception:  # noqa: BLE001 - testin konusu: geniş yakalama bu hatayı tutmamalı
            self.fail("Geniş yakalama hatayı yuttu.")
        except sinama.GercekSaglayiciYasak:
            pass

    def test_sahte_tasiyici_calismaya_devam_eder(self):
        tasiyici = SahteTasiyici(yanit(200, TAMAM))
        cevap = havuz.calistir(self.depo(), SORU, "dengeli", BAGLAM, tasiyici=tasiyici)
        self.assertEqual((cevap.metin, len(tasiyici.cagrilar)), ("a", 1))
        self.assertEqual(self.gorulen, [])

    def test_kilit_ikinci_kez_kurulunca_degismez(self):
        sinama.ag_kilidini_kur()
        sinama.ag_kilidini_kur()
        self.assertTrue(sinama.ag_kilidi_kurulu())
        with self.assertRaises(sinama.GercekSaglayiciYasak):
            tasima.IstekTasiyici().gonder(ADRES, {}, {}, 1.0)

    def test_asil_tasiyici_yalniz_sahte_kitaplikla_acilir(self):
        """Gerçek taşıyıcının kendi testi asıl işlevi sahte kitaplıkla çalıştırır. Gerçek kitaplıkla açılmaz."""
        gorulen: list = []
        with sinama.asil_tasiyici(sayan_kitaplik(gorulen)):
            ham = tasima.IstekTasiyici().gonder(ADRES, {"x-api-key": KEY}, {"a": 1}, 5.0)
        self.assertEqual((ham.durum, gorulen), (200, [ADRES]))
        # Blok bitince kilit yeniden kuruludur.
        self.assertTrue(sinama.ag_kilidi_kurulu())
        with self.assertRaises(sinama.GercekSaglayiciYasak):
            tasima.IstekTasiyici().gonder(ADRES, {}, {}, 1.0)
        # Diskten yüklenen modül gerçek kitaplık olabilir: yardımcı onu kabul etmez.
        for gercek in (types, "requests", None):
            with self.assertRaises(ValueError):
                with sinama.asil_tasiyici(gercek):
                    self.fail("Gerçek kitaplıkla blok açıldı.")
            self.assertTrue(sinama.ag_kilidi_kurulu())

    def test_asil_tasiyici_blogu_hata_verse_de_kilit_geri_kurulur(self):
        with self.assertRaises(RuntimeError):
            with sinama.asil_tasiyici(sayan_kitaplik([])):
                raise RuntimeError("test")
        self.assertTrue(sinama.ag_kilidi_kurulu())


class TestDisinda(unittest.TestCase):
    def test_kilit_test_disinda_kurulu_degildir(self):
        """Uygulamanın kullandığı dosyalar yüklenince kilit kurulmaz ve test yardımcısı yüklenmez."""
        kod = (
            "import sys\n"
            f"from {PAKET} import belge, havuz, tasima, uyarlayici\n"
            "islev = tasima.IstekTasiyici.__dict__['gonder']\n"
            "assert islev.__module__ == tasima.__name__, islev.__module__\n"
            "assert islev.__qualname__.startswith('IstekTasiyici.'), islev.__qualname__\n"
            f"assert '{PAKET}.sinama' not in sys.modules, 'test yardımcısı yüklendi'\n"
            "print('kilit yok')\n"
        )
        sonuc = temiz_surec(kod)
        self.assertEqual((sonuc.returncode, sonuc.stdout.strip()), (0, "kilit yok"), sonuc.stderr[-800:])

    def test_yardimciyi_yuklemek_kilidi_kurmaz(self):
        """Ölçüm betiği test yardımcısından sahte yanıt alır. Yardımcıyı yüklemek kilidi kendiliğinden kurmaz."""
        kod = (
            f"from {PAKET} import sinama, tasima\n"
            "assert not sinama.ag_kilidi_kurulu()\n"
            "assert tasima.IstekTasiyici.__dict__['gonder'].__module__ == tasima.__name__\n"
            "sinama.ag_kilidini_kur()\n"
            "assert sinama.ag_kilidi_kurulu()\n"
            "print('elle kurulur')\n"
        )
        sonuc = temiz_surec(kod)
        self.assertEqual((sonuc.returncode, sonuc.stdout.strip()), (0, "elle kurulur"), sonuc.stderr[-800:])

    def test_paket_kancasi_kilidi_kurar(self):
        """`python -m unittest discover` paketi yüklerken `load_tests` işlevini çağırır. Kanca kilidi kurar."""
        kod = (
            "import unittest\n"
            f"import {PAKET} as paket\n"
            f"from {PAKET} import sinama\n"
            "assert not sinama.ag_kilidi_kurulu()\n"
            "yukleyici = unittest.TestLoader()\n"
            "takim = paket.load_tests(yukleyici, unittest.TestSuite(), 'test_kopya.py')\n"
            "assert sinama.ag_kilidi_kurulu()\n"
            # Kanca doğrudan çağrılınca da testleri paket adıyla yükler: yükleme hatası yoktur.
            "assert takim.countTestCases() >= 2, takim.countTestCases()\n"
            "assert not yukleyici.errors, yukleyici.errors\n"
            "print('kanca kurar')\n"
        )
        sonuc = temiz_surec(kod)
        self.assertEqual((sonuc.returncode, sonuc.stdout.strip()), (0, "kanca kurar"), sonuc.stderr[-800:])

    def test_kesif_butun_testleri_kancadan_gecirerek_yukler(self):
        """Kanca testleri eksiltmez: keşif yine bu klasördeki bütün test dosyalarını yükler."""
        klasor = Path(__file__).resolve().parent
        kod = (
            "import unittest\n"
            f"from {PAKET} import sinama\n"
            f"takim = unittest.TestLoader().discover({str(klasor)!r}, pattern='test_kopya.py', top_level_dir={str(KOK)!r})\n"
            "assert sinama.ag_kilidi_kurulu()\n"
            "print(takim.countTestCases())\n"
        )
        sonuc = temiz_surec(kod)
        self.assertEqual(sonuc.returncode, 0, sonuc.stderr[-800:])
        self.assertGreaterEqual(int(sonuc.stdout.strip()), 2)


class Denetim(unittest.TestCase):
    """Bir test dosyası kilidi atlarsa bu testler kalır."""

    def test_bu_klasordeki_her_test_dosyasi_kilidi_kurar(self):
        self.assertEqual(sinama.ag_kilidi_ihlalleri(Path(__file__).resolve().parent), [])

    def ihlaller(self, kaynak: str, ad: str = "test_ornek.py", **ek) -> list:
        with tempfile.TemporaryDirectory() as gecici:
            Path(gecici, ad).write_text(kaynak, encoding="utf-8")
            return sinama.ag_kilidi_ihlalleri(Path(gecici), **ek)

    def test_denetim_kilidi_kurmayan_dosyayi_yakalar(self):
        self.assertEqual(self.ihlaller("from . import sinama\n\nsinama.ag_kilidini_kur()\n"), [])
        self.assertEqual(self.ihlaller("from .sinama import ag_kilidini_kur\n\nag_kilidini_kur()\n"), [])
        eksik = self.ihlaller("import unittest\n")
        self.assertEqual(len(eksik), 1)
        self.assertIn("test_ornek.py", eksik[0])
        self.assertIn("ag_kilidini_kur", eksik[0])
        # Çağrı bir işlevin içindeyse dosya yüklenince çalışmaz: sayılmaz.
        self.assertEqual(len(self.ihlaller("from . import sinama\n\ndef kur():\n    sinama.ag_kilidini_kur()\n")), 1)
        # Test dosyası olmayan dosya denetlenmez.
        self.assertEqual(self.ihlaller("import unittest\n", ad="yardimci.py"), [])

    def test_denetim_kilidi_soken_dosyayi_yakalar(self):
        bas = "from . import sinama, tasima\n\nsinama.ag_kilidini_kur()\n"
        sokenler = (
            "tasima.IstekTasiyici.gonder = lambda *a: None\n",
            "from unittest.mock import patch\npatch.object(tasima.IstekTasiyici, 'gon' 'der', None)\n",
            "from unittest.mock import patch\npatch('x.tasima.IstekTasiyici.gon' 'der')\n",
            "setattr(tasima.IstekTasiyici, 'gon' 'der', None)\n",
            "asil = sinama._ASIL_GONDER\n",
            "del tasima.IstekTasiyici.gonder\n",
        )
        for soken in sokenler:
            bulunan = self.ihlaller(bas + soken)
            self.assertEqual(len(bulunan), 1, soken)
            self.assertIn("test_ornek.py", bulunan[0])
        # Sahte taşıyıcının kendi `gonder` işlevi ihlal değildir.
        self.assertEqual(self.ihlaller(bas + "class Sahte:\n    def gonder(self, *a):\n        return None\n"), [])

    def test_denetim_ag_kitapligi_kullanan_dosyayi_yakalar(self):
        bas = "from . import sinama\n\nsinama.ag_kilidini_kur()\n"
        for satir in ("import requests\n", "from urllib.request import urlopen\n", "from urllib import request\n", "import http.client\n", "import socket\n", "import httpx\n", "from urllib3 import PoolManager\n"):
            bulunan = self.ihlaller(bas + satir)
            self.assertEqual(len(bulunan), 1, satir)
            self.assertIn("ağ kitaplığı", bulunan[0])
        # Çalışan sunucuya istek atan test dosyası adıyla izin alır. O dosya anahtar deneme ucunu çağıramaz.
        self.assertEqual(self.ihlaller(bas + "import requests\n", http_dosyalari=("test_ornek.py",)), [])
        for yol in ("YOL = 'yapay-zeka/anahtarlar/1/dene'\n", "kimlik = 1\nYOL = f'yapay-zeka/anahtarlar/{kimlik}/dene'\n"):
            denemeli = self.ihlaller(bas + "import requests\n" + yol, http_dosyalari=("test_ornek.py",))
            self.assertEqual(len(denemeli), 1, yol)
            self.assertIn("dene", denemeli[0])
        # Denetim kaydı ucunun yolu deneme ucu değildir.
        self.assertEqual(self.ihlaller(bas + "import requests\nYOL = 'crm/denetim-kaydi'\n", http_dosyalari=("test_ornek.py",)), [])


if __name__ == "__main__":
    unittest.main()
