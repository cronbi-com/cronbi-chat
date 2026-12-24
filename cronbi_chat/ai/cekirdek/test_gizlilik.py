"""Anahtarın hiçbir yere sızmadığının testleri. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_gizlilik`

Frappe hata kaydına hatanın izindeki bütün yerel değişkenleri yazar.
Frappe yalnız adı `password`, `passwd`, `secret`, `token`, `key` ya da `pwd` olan değişkeni gizler.
Bu test daha sıkı kuralı dener: anahtar yalnız adı bu sözlerden biriyle BAŞLAYAN değişkende durabilir.
Gerçek hata kaydı testi Frappe tarafındadır: `yapay_zeka/test_frappe_tarafi.py`, `TestHataKaydi`.
"""

from __future__ import annotations

import json
import types
import unittest
from unittest.mock import patch

from . import api_anthropic, guvenlik, hatalar, havuz, saglayicilar, tasima
from .depo import BellekDeposu
from .sinama import SahteTasiyici, ag_kilidini_kur, asil_tasiyici, yanit
from .turler import ROL_KULLANICI, CagriBaglami, Istek, Mesaj

ag_kilidini_kur()

KEY = "sk-ant-COK-GIZLI-ANAHTAR-0123456789"
GIZLENEN_ADLAR = ("password", "passwd", "secret", "token", "key", "pwd")
SORU = Istek(mesajlar=(Mesaj(ROL_KULLANICI, "Merhaba"),))
BAGLAM = CagriBaglami(proje="istoc", kullanici="murat@ornek.test", ozellik="test")
TAMAM = {"content": [{"type": "text", "text": "a"}], "stop_reason": "end_turn", "usage": {}}


def acik_sizintilar(hata: BaseException, test_cerceveleri: bool = False) -> list:
    """Hatanın izindeki, adı gizlenmeyen ve anahtarı içeren yerel değişkenleri bulur. Zincirdeki hatalara da bakar.

    Bu test dosyasının kendi çerçeveleri atlanır: testin hazırladığı sahte yanıtlar anahtarı bilerek taşır.
    Uygulama kodunun bütün çerçeveleri denetlenir.
    """
    bulunan, gorulen = [], set()
    while hata is not None and id(hata) not in gorulen:
        gorulen.add(id(hata))
        for parca in (str(hata), repr(hata), repr(getattr(hata, "args", ())), repr(vars(hata))):
            if KEY in parca:
                bulunan.append(("hata", type(hata).__name__))
        iz = hata.__traceback__
        while iz is not None:
            if iz.tb_frame.f_code.co_filename == __file__ and not test_cerceveleri:
                iz = iz.tb_next
                continue
            for ad, deger in iz.tb_frame.f_locals.items():
                if ad.startswith(GIZLENEN_ADLAR):
                    continue
                try:
                    metin = repr(deger)
                except Exception:  # noqa: BLE001
                    metin = ""
                if KEY in metin:
                    bulunan.append((iz.tb_frame.f_code.co_name, ad))
            iz = iz.tb_next
        hata = hata.__cause__ or hata.__context__
    return bulunan


def depo_kur() -> tuple:
    depo = BellekDeposu()
    depo.saglayici_ekle(saglayicilar.varsayilan_ayar("anthropic"))
    kimlik = depo.anahtar_ekle("anthropic", "Ana anahtar", KEY)
    return depo, kimlik


class HataIzi(unittest.TestCase):
    def yakala(self, is_) -> BaseException:
        try:
            is_()
        except Exception as hata:  # noqa: BLE001
            return hata
        self.fail("Hata bekleniyordu.")

    def test_denetleyici_acik_duran_anahtari_yakalar(self):
        # Denetleyicinin kendisi çalışıyor mu? Anahtar adı gizlenmeyen bir değişkende durursa bulunmalı.
        def sizdir():
            basliklar = {"Authorization": f"Bearer {KEY}"}
            raise RuntimeError(len(basliklar))

        self.assertEqual(acik_sizintilar(self.yakala(sizdir), test_cerceveleri=True), [("sizdir", "basliklar")])

    def test_tasiyicidaki_beklenmeyen_hata(self):
        depo, _ = depo_kur()
        hata = self.yakala(lambda: havuz.calistir(depo, SORU, "hizli", BAGLAM, tasiyici=SahteTasiyici(RuntimeError("beklenmeyen"))))
        self.assertIsInstance(hata, RuntimeError)
        self.assertEqual(acik_sizintilar(hata), [])

    def test_yanit_cozerken_beklenmeyen_hata(self):
        depo, _ = depo_kur()
        with patch.object(api_anthropic, "yanit_coz", side_effect=RuntimeError("beklenmeyen")):
            hata = self.yakala(lambda: havuz.calistir(depo, SORU, "hizli", BAGLAM, tasiyici=SahteTasiyici(yanit(200, TAMAM))))
        self.assertIsInstance(hata, RuntimeError)
        self.assertEqual(acik_sizintilar(hata), [])

    def test_depo_yazarken_beklenmeyen_hata(self):
        for islev in ("kullanim_yaz", "durum_guncelle", "gecis_yaz"):
            depo, _ = depo_kur()
            depo.anahtar_ekle("anthropic", "Yedek", KEY + "-2", sira=2)
            hazir = yanit(429, {"type": "error", "error": {"type": "rate_limit_error", "message": KEY}}, {"retry-after": "5"})
            with patch.object(depo, islev, side_effect=RuntimeError("beklenmeyen")):
                hata = self.yakala(lambda: havuz.calistir(depo, SORU, "hizli", BAGLAM, tasiyici=SahteTasiyici(hazir, yanit(200, TAMAM))))
            self.assertIsInstance(hata, RuntimeError, islev)
            self.assertEqual(acik_sizintilar(hata), [], islev)

    def test_saglayici_anahtari_hata_iletisinde_geri_yazsa_da_hata_nesnesi_tasimaz(self):
        depo, kimlik = depo_kur()
        govde = {"type": "error", "error": {"type": "authentication_error", "message": f"invalid x-api-key: {KEY}"}}
        hata = self.yakala(lambda: havuz.calistir(depo, SORU, "hizli", BAGLAM, tasiyici=SahteTasiyici(yanit(401, govde))))
        self.assertIsInstance(hata, hatalar.YapayZekaKullanilamaz)
        self.assertEqual(acik_sizintilar(hata), [])
        self.assertNotIn(KEY, repr(depo.gecisler) + repr(depo.kullanimlar) + repr(depo.anahtar(kimlik)))
        deneme = havuz.anahtar_dene(depo, kimlik, tasiyici=SahteTasiyici(yanit(401, govde)))
        self.assertNotIn(KEY, repr(deneme))


class PatlayanBasliklar(dict):
    """Belirli bir başlık okunurken hata verir. Böylece hata, sağlayıcının cevabı bellekteyken çıkar."""

    patlayan = ""

    def get(self, ad, varsayilan=None):
        if ad == self.patlayan:
            raise RuntimeError("beklenmeyen")
        return super().get(ad, varsayilan)


class CevapBellekteyken(unittest.TestCase):
    """Sağlayıcı hata iletisinde anahtarı geri yazdı ve tam o anda beklenmeyen bir hata çıktı."""

    def test_siniflandirma_sirasinda_cikan_hata_anahtari_aciga_cikarmaz(self):
        # İlk başlık en içteki çerçevede, ikincisi sınıflandırmanın sonunda okunur.
        for baslik in ("retry-after-ms", "x-should-retry"):
            depo, _ = depo_kur()
            basliklar = PatlayanBasliklar()
            basliklar.patlayan = baslik
            secret_govde = json.dumps({"type": "error", "error": {"type": "rate_limit_error", "message": f"invalid x-api-key: {KEY}"}})
            secret_yanit = tasima.HamYanit(durum=429, basliklar=basliklar, metin=secret_govde)
            try:
                havuz.calistir(depo, SORU, "hizli", BAGLAM, tasiyici=SahteTasiyici(secret_yanit))
                self.fail("Hata bekleniyordu.")
            except RuntimeError as hata:
                cerceveler = []
                iz = hata.__traceback__
                while iz is not None:
                    cerceveler.append(iz.tb_frame.f_code.co_name)
                    iz = iz.tb_next
                # Hata gerçekten sınıflandırmanın içinde çıktı mı?
                self.assertIn("siniflandir", cerceveler, baslik)
                self.assertEqual(acik_sizintilar(hata), [], baslik)


class GercekTasiyici(unittest.TestCase):
    """`requests` kitaplığının yerine sahte modül konur. Ağa çıkılmaz.

    Testlerde gerçek taşıyıcı kilitlidir. Asıl işlev yalnız `asil_tasiyici` bloğunda ve sahte modülle çalışır.
    """

    def sahte_requests(self, post):
        modul = types.ModuleType("requests")
        modul.RequestException = type("RequestException", (Exception,), {})
        modul.Timeout = type("Timeout", (modul.RequestException,), {})
        modul.post = post
        return modul

    def test_kitapligin_hatasi_disari_cikmaz(self):
        secret_basliklar = {"Authorization": f"Bearer {KEY}"}
        # Son satır kitaplığın kendi türünden olmayan bir hatadır. O da dışarı çıkmamalıdır.
        for sinif_adi, beklenen in (("Timeout", hatalar.ZAMAN_ASIMI), ("RequestException", hatalar.BAGLANTI), ("ValueError", hatalar.BAGLANTI)):
            modul = self.sahte_requests(None)
            modul.ValueError = ValueError

            def post(adres, headers=None, **_):
                # Gerçek kitaplıkta bu çerçevede başlıklar açık durur.
                raise getattr(modul, sinif_adi)(f"baglanti koptu, basliklar: {headers}")

            modul.post = post
            with asil_tasiyici(modul):
                try:
                    tasima.IstekTasiyici().gonder("https://ornek.test/v1", secret_basliklar, {"a": 1}, 5)
                    self.fail("Hata bekleniyordu.")
                except tasima.TasimaHatasi as hata:
                    self.assertEqual(hata.tur, beklenen)
                    # Kitaplığın hatası yeni hataya bağlı değildir. İzinde kitaplığın çerçevesi yoktur.
                    self.assertIsNone(hata.__cause__)
                    self.assertIsNone(hata.__context__)
                    self.assertEqual(acik_sizintilar(hata), [])

    def test_istek_yonlendirme_izlemeden_ve_sure_siniriyla_gider(self):
        gorulen = {}

        def post(adres, **secenekler):
            gorulen.update(secenekler, adres=adres)
            return types.SimpleNamespace(status_code=429, headers={"Retry-After": "7"}, text='{"a": 1}', content=b'{"a": 1}')

        with asil_tasiyici(self.sahte_requests(post)):
            ham = tasima.IstekTasiyici().gonder("https://ornek.test/v1", {"x-api-key": KEY}, {"soru": "ğ"}, 12.5)
        self.assertEqual((ham.durum, ham.basliklar, ham.metin), (429, {"retry-after": "7"}, '{"a": 1}'))
        self.assertIs(gorulen["allow_redirects"], False)
        self.assertEqual(gorulen["timeout"], (tasima.BAGLANTI_SURESI, 12.5))
        self.assertEqual(gorulen["data"], '{"soru": "ğ"}'.encode())


class Yardimcilar(unittest.TestCase):
    def test_son_dort(self):
        self.assertEqual(guvenlik.son_dort("sk-ant-abcdef-1234"), "1234")
        # Kısa değerde son dört harf anahtarın büyük kısmını açardı.
        self.assertEqual(guvenlik.son_dort("kisa123"), "")
        self.assertEqual(guvenlik.son_dort(""), "")

    def test_temizle_anahtari_ve_anahtara_benzeyen_dizileri_siler(self):
        metin = f"Incorrect API key provided: {KEY}. Ayrıca sk-proj-AbCdEfGhIjKlMnOpQrStUvWx0123 geçersiz."
        temiz = guvenlik.temizle(metin, KEY)
        self.assertNotIn(KEY, temiz)
        self.assertNotIn("AbCdEfGhIjKlMnOpQrStUvWx0123", temiz)
        self.assertIn("Incorrect API key provided", temiz)
        self.assertLessEqual(len(guvenlik.temizle("a" * 5000 + " b", None)), 300)

    def test_kullanici_izi_kisisel_bilgi_tasimaz(self):
        iz = guvenlik.kullanici_izi("murat@ornek.test", "site-tuzu")
        self.assertRegex(iz, r"^[0-9a-f]{32}$")
        self.assertEqual(iz, guvenlik.kullanici_izi("murat@ornek.test", "site-tuzu"))
        self.assertNotEqual(iz, guvenlik.kullanici_izi("murat@ornek.test", "baska-tuz"))
        self.assertNotEqual(iz, guvenlik.kullanici_izi("seda@ornek.test", "site-tuzu"))
        self.assertIsNone(guvenlik.kullanici_izi(None, "site-tuzu"))


if __name__ == "__main__":
    unittest.main()
