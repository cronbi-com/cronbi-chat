"""Anahtar durumunun geçiş kuralları. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_durum`

Kurallar proje sahibinin isteğinden gelir:
- Kısa sınırda yalnız o anahtar, sağlayıcının bildirdiği ana kadar bekler.
- Biten kota, yenilenme anına ya da yöneticinin açmasına kadar sürer.
- Geçersiz anahtar yönetici düzeltene kadar kullanılmaz.
- Tek geçici hata anahtarı kapatmaz. Art arda üç hata devreyi kısa süre açar.
- Süreli durumlar okunurken biter. Zamanlanmış iş yoktur.
"""

from __future__ import annotations

import unittest

from . import durum as d
from . import hatalar as h
from .hatalar import Siniflama
from .sinama import ag_kilidini_kur
from .turler import DURUM_BEKLIYOR, DURUM_GECERSIZ, DURUM_HAZIR, DURUM_TUKENDI, AnahtarDurumu

ag_kilidini_kur()

T = 1_800_000_000.0


def uygula(baslangic: AnahtarDurumu, *adimlar) -> AnahtarDurumu:
    sonuc = baslangic
    for adim in adimlar:
        sonuc = adim(sonuc)
    return sonuc


class KisaSinir(unittest.TestCase):
    def test_yeni_anahtar_hazirdir(self):
        yeni = AnahtarDurumu()
        self.assertTrue(d.kullanilabilir(yeni, T))
        self.assertEqual(d.gorunen_durum(yeni, T), DURUM_HAZIR)

    def test_bildirilen_sure_kadar_bekler_sonra_kendiliginden_acilir(self):
        s = uygula(AnahtarDurumu(), d.hata(Siniflama(h.KISA_SINIR, bekleme=20), T))
        self.assertEqual((s.durum, s.bitis, s.son_hata_sinifi), (DURUM_BEKLIYOR, T + 20, h.KISA_SINIR))
        self.assertFalse(d.kullanilabilir(s, T + 19.9))
        self.assertEqual(d.gorunen_durum(s, T + 19.9), DURUM_BEKLIYOR)
        self.assertTrue(d.kullanilabilir(s, T + 20))
        self.assertEqual(d.gorunen_durum(s, T + 20), DURUM_HAZIR)

    def test_sure_bildirilmezse_bekleme_katlanarak_artar_ve_sinirda_durur(self):
        s = AnahtarDurumu()
        sureler = []
        an = T
        for _ in range(9):
            s = d.hata(Siniflama(h.KISA_SINIR), an)(s)
            sureler.append(s.bitis - an)
            an = s.bitis
        self.assertEqual(sureler, [15, 30, 60, 120, 240, 480, 900, 900, 900])

    def test_basari_katlanmayi_sifirlar(self):
        s = uygula(AnahtarDurumu(), d.hata(Siniflama(h.KISA_SINIR), T), d.hata(Siniflama(h.KISA_SINIR), T + 15))
        s = d.basari(T + 100)(s)
        s = d.hata(Siniflama(h.KISA_SINIR), T + 200)(s)
        self.assertEqual(s.bitis, T + 215)

    def test_bildirilen_sure_alt_ve_ust_sinira_cekilir(self):
        self.assertEqual(d.hata(Siniflama(h.KISA_SINIR, bekleme=0.2), T)(AnahtarDurumu()).bitis, T + 1)
        self.assertEqual(d.hata(Siniflama(h.KISA_SINIR, bekleme=10**9), T)(AnahtarDurumu()).bitis, T + 86400)

    def test_ayni_anda_gelen_iki_sinirda_uzun_bekleme_kalir(self):
        s = uygula(AnahtarDurumu(), d.hata(Siniflama(h.KISA_SINIR, bekleme=100), T), d.hata(Siniflama(h.KISA_SINIR, bekleme=10), T + 1))
        self.assertEqual(s.bitis, T + 100)


class KotaVeGecersizlik(unittest.TestCase):
    def test_yenilenme_ani_bilinen_kota_o_anda_acilir(self):
        s = d.hata(Siniflama(h.KOTA_BITTI, sifirlanma=T + 5000), T)(AnahtarDurumu())
        self.assertEqual((s.durum, s.bitis), (DURUM_TUKENDI, T + 5000))
        self.assertFalse(d.kullanilabilir(s, T + 4999))
        self.assertTrue(d.kullanilabilir(s, T + 5000))

    def test_yenilenme_ani_bilinmeyen_kota_yonetici_acana_kadar_surer(self):
        s = d.hata(Siniflama(h.KOTA_BITTI), T)(AnahtarDurumu())
        self.assertEqual((s.durum, s.bitis), (DURUM_TUKENDI, None))
        self.assertFalse(d.kullanilabilir(s, T + 10**8))
        self.assertTrue(d.kullanilabilir(d.yeniden_ac()(s), T + 1))

    def test_gecersiz_anahtar_zamanla_acilmaz(self):
        s = d.hata(Siniflama(h.ANAHTAR_GECERSIZ), T)(AnahtarDurumu())
        self.assertEqual(s.durum, DURUM_GECERSIZ)
        self.assertFalse(d.kullanilabilir(s, T + 10**8))
        acik = d.yeniden_ac()(s)
        self.assertEqual((acik.durum, acik.bitis, acik.ardisik_hata, acik.devre_bitis), (DURUM_HAZIR, None, 0, None))

    def test_agir_durum_hafif_hatayla_hafiflemez(self):
        gecersiz = d.hata(Siniflama(h.ANAHTAR_GECERSIZ), T)(AnahtarDurumu())
        for sinif in (h.KISA_SINIR, h.KOTA_BITTI, h.ASIRI_YUK):
            self.assertEqual(d.hata(Siniflama(sinif, bekleme=5, sifirlanma=T + 50), T + 1)(gecersiz).durum, DURUM_GECERSIZ, sinif)
        tukendi = d.hata(Siniflama(h.KOTA_BITTI), T)(AnahtarDurumu())
        sonra = d.hata(Siniflama(h.KISA_SINIR, bekleme=5), T + 1)(tukendi)
        self.assertEqual((sonra.durum, sonra.bitis), (DURUM_TUKENDI, None))

    def test_suresi_biten_durumun_ustune_yeni_durum_yazilir(self):
        tukendi = d.hata(Siniflama(h.KOTA_BITTI, sifirlanma=T + 100), T)(AnahtarDurumu())
        sonra = d.hata(Siniflama(h.KISA_SINIR, bekleme=5), T + 200)(tukendi)
        self.assertEqual((sonra.durum, sonra.bitis), (DURUM_BEKLIYOR, T + 205))

    def test_gec_gelen_basari_agir_durumu_kaldirmaz(self):
        for sinif in (h.KISA_SINIR, h.KOTA_BITTI, h.ANAHTAR_GECERSIZ):
            isaretli = d.hata(Siniflama(sinif, bekleme=60), T)(AnahtarDurumu())
            sonra = d.basari(T + 1)(isaretli)
            self.assertEqual(sonra.durum, isaretli.durum, sinif)
            self.assertFalse(d.kullanilabilir(sonra, T + 2), sinif)
            self.assertEqual(sonra.son_kullanim, T + 1)

    def test_izin_hatasi_durumu_degistirmez(self):
        s = d.hata(Siniflama(h.IZIN_YA_DA_MODEL), T)(AnahtarDurumu())
        self.assertEqual((s.durum, s.ardisik_hata, s.son_hata_sinifi), (DURUM_HAZIR, 0, h.IZIN_YA_DA_MODEL))
        self.assertTrue(d.kullanilabilir(s, T))


class Devre(unittest.TestCase):
    def test_tek_gecici_hata_anahtari_kapatmaz(self):
        for sinif in h.GECICI_SINIFLAR:
            s = d.hata(Siniflama(sinif), T)(AnahtarDurumu())
            self.assertEqual((s.durum, s.ardisik_hata), (DURUM_HAZIR, 1), sinif)
            self.assertTrue(d.kullanilabilir(s, T), sinif)

    def test_art_arda_ucuncu_hata_devreyi_otuz_saniye_acar(self):
        gecici = Siniflama(h.SUNUCU_HATASI)
        s = uygula(AnahtarDurumu(), d.hata(gecici, T), d.hata(gecici, T + 1))
        self.assertTrue(d.kullanilabilir(s, T + 1))
        s = d.hata(gecici, T + 2)(s)
        self.assertEqual((s.ardisik_hata, s.devre_bitis), (3, T + 32))
        self.assertTrue(d.devre_acik(s, T + 31))
        self.assertFalse(d.kullanilabilir(s, T + 31))
        # Durum adı değişmez: anahtar suçlanmadı, yalnız kısa süre denenmiyor.
        self.assertEqual(d.gorunen_durum(s, T + 31), DURUM_HAZIR)
        self.assertFalse(d.devre_acik(s, T + 32))
        self.assertTrue(d.kullanilabilir(s, T + 32))

    def test_deneme_yine_hata_verirse_devre_iki_kat_sure_acilir_ve_bes_dakikada_durur(self):
        gecici = Siniflama(h.ZAMAN_ASIMI)
        s = uygula(AnahtarDurumu(), d.hata(gecici, T), d.hata(gecici, T), d.hata(gecici, T))
        sureler = [s.devre_bitis - T]
        an = s.devre_bitis
        for _ in range(4):
            s = d.hata(gecici, an)(s)
            sureler.append(s.devre_bitis - an)
            an = s.devre_bitis
        self.assertEqual(sureler, [30, 60, 120, 240, 300])

    def test_basari_devreyi_ve_sayaclari_sifirlar(self):
        gecici = Siniflama(h.ASIRI_YUK)
        s = uygula(AnahtarDurumu(), d.hata(gecici, T), d.hata(gecici, T), d.hata(gecici, T))
        s = d.basari(T + 40)(s)
        self.assertEqual((s.ardisik_hata, s.devre_bitis, s.devre_sayaci, s.son_kullanim), (0, None, 0, T + 40))
        s = d.hata(gecici, T + 41)(s)
        self.assertTrue(d.kullanilabilir(s, T + 41))

    def test_istek_hatalari_devreyi_saymaz(self):
        s = AnahtarDurumu()
        for sinif in h.ISTEK_SINIFLARI:
            s = d.hata(Siniflama(sinif), T)(s)
        self.assertEqual((s.durum, s.ardisik_hata, s.devre_bitis), (DURUM_HAZIR, 0, None))


class EnErkenAcilis(unittest.TestCase):
    def test_hazir_anahtar_simdi_acik(self):
        self.assertEqual(d.en_erken_acilis(AnahtarDurumu(), T), T)

    def test_bekleyen_anahtar_bitis_aninda_acilir(self):
        s = d.hata(Siniflama(h.KISA_SINIR, bekleme=40), T)(AnahtarDurumu())
        self.assertEqual(d.en_erken_acilis(s, T + 1), T + 40)

    def test_devre_de_hesaba_girer(self):
        gecici = Siniflama(h.BAGLANTI)
        s = uygula(AnahtarDurumu(), d.hata(gecici, T), d.hata(gecici, T), d.hata(gecici, T))
        self.assertEqual(d.en_erken_acilis(s, T + 1), T + 30)

    def test_suresiz_durumun_acilis_ani_yoktur(self):
        self.assertIsNone(d.en_erken_acilis(d.hata(Siniflama(h.ANAHTAR_GECERSIZ), T)(AnahtarDurumu()), T))
        self.assertIsNone(d.en_erken_acilis(d.hata(Siniflama(h.KOTA_BITTI), T)(AnahtarDurumu()), T))


class BuyukSayaclar(unittest.TestCase):
    def test_gunlerce_suren_ariza_sayaclari_tasirmaz(self):
        # Sayaç yalnız başarıda sıfırlanır. Günlerce süren arızada sayaç binleri geçer.
        yorgun = AnahtarDurumu(ardisik_hata=5000, devre_sayaci=5000, sinir_sayaci=5000)
        devre = d.hata(Siniflama(h.SUNUCU_HATASI), T)(yorgun)
        self.assertEqual(devre.devre_bitis, T + 300)
        sinir = d.hata(Siniflama(h.KISA_SINIR), T)(yorgun)
        self.assertEqual(sinir.bitis, T + 900)


if __name__ == "__main__":
    unittest.main()
