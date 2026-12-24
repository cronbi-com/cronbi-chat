"""Üretim etiketi, alan önerisi denetimi ve metin denetimi. Saf testlerdir: Frappe gerekmez."""

from __future__ import annotations

import unittest

from . import alan, dogrulama, hatalar, uretim
from .sinama import ag_kilidini_kur

ag_kilidini_kur()

METIN = {"type": "string", "title": "İhtiyacı", "maxLength": 20}
SECIM = {"type": "string", "title": "Kaynağı", "enum": ["web", "fuar"], "x-etiketler": {"web": "Web sitesi", "fuar": "Fuar"}}
TARIH = {"type": "string", "title": "Bitiş günü", "format": "date"}
SAYI = {"type": "number", "title": "Tutar", "minimum": 0, "maximum": 1000}
TAM = {"type": "integer", "title": "Adet", "minimum": 1}
EVET = {"type": "boolean", "title": "Hatırlat"}


class TestUretimEtiketi(unittest.TestCase):
    def test_iki_deger_vardir(self):
        self.assertEqual(uretim.URETIMLER, ("kural", "model"))

    def test_kullanilamama_kodu_nedene_cevrilir(self):
        self.assertEqual(uretim.neden_kodu(hatalar.KOD_AYAR_YOK), "anahtar-yok")
        self.assertEqual(uretim.neden_kodu(hatalar.KOD_KAPALI), "kapali")
        self.assertEqual(uretim.neden_kodu(hatalar.KOD_GUNLUK_SINIR_PROJE), "sinir-doldu")
        self.assertEqual(uretim.neden_kodu(hatalar.KOD_GUNLUK_SINIR_KULLANICI), "sinir-doldu")
        self.assertEqual(uretim.neden_kodu(hatalar.KOD_HEPSI_KULLANILAMAZ), "kullanilamiyor")
        self.assertEqual(uretim.neden_kodu(hatalar.ICERIK_ENGELLENDI), "istek-reddedildi")
        self.assertEqual(uretim.neden_kodu("bilinmeyen"), "kullanilamiyor")

    def test_her_nedenin_tek_cumlesi_vardir(self):
        for kod in uretim.NEDENLER:
            cumle = uretim.neden(kod)["cumle"]
            self.assertEqual(cumle.count("."), 1, cumle)
            self.assertTrue(cumle.endswith("kurallar hazırladı."), cumle)

    def test_yedek_olmayan_kural_cevabinin_nedeni_bostur(self):
        self.assertEqual(uretim.kural_etiketi(), {"uretim": "kural", "uretim_nedeni": None})
        self.assertEqual(uretim.kural_etiketi("dogrulama")["uretim_nedeni"]["kod"], "dogrulama")
        self.assertEqual(uretim.model_etiketi(), {"uretim": "model", "uretim_nedeni": None})

    def test_eski_ad_yalniz_uyumluluk_basligiyla_doner(self):
        self.assertEqual(uretim.eski_ad("model", None), "model")
        self.assertEqual(uretim.eski_ad("yapay_zeka", None), "model")
        self.assertEqual(uretim.eski_ad("yapay_zeka", "2"), "model")
        self.assertEqual(uretim.eski_ad("model", "1"), "yapay_zeka")
        self.assertEqual(uretim.eski_ad("yapay_zeka", " 1 "), "yapay_zeka")
        self.assertEqual(uretim.eski_ad("kural", "1"), "kural")
        self.assertEqual(uretim.eski_ad("uydurma", None), "kural")


class TestAlanEngeli(unittest.TestCase):
    def test_kisisel_alan_onerilmez(self):
        self.assertEqual(alan.engel("telefon", {"type": "string"}), alan.ENGEL_KISISEL)
        self.assertEqual(alan.engel("yedek_adres", {"type": "string", "format": "email"}), alan.ENGEL_KISISEL)
        self.assertEqual(alan.engel("ozel", {"type": "string", "x-kisisel": True}), alan.ENGEL_KISISEL)

    def test_dizi_ve_olmayan_alan_onerilmez(self):
        self.assertEqual(alan.engel("kalemler", {"type": "array"}), alan.ENGEL_TUR)
        self.assertEqual(alan.engel("yok", None), alan.ENGEL_YOK)
        self.assertIsNone(alan.engel("ihtiyac", METIN))

    def test_onerilebilir_alanlar_kisisel_alani_tasimaz(self):
        sema = {"properties": {"ad": METIN, "eposta": {"type": "string", "format": "email"}, "kalemler": {"type": "array"}}}
        self.assertEqual(list(alan.onerilebilir_alanlar(sema)), ["ad"])


class TestDegerDenetimi(unittest.TestCase):
    def gecersiz(self, tanim, deger, kod):
        with self.assertRaises(alan.OneriGecersiz) as hata:
            alan.deger_dogrula(tanim, deger)
        self.assertEqual(hata.exception.kod, kod)

    def test_metin(self):
        self.assertEqual(alan.deger_dogrula(METIN, "  yazılım  "), "yazılım")
        self.gecersiz(METIN, "x" * 21, alan.HATA_UZUNLUK)
        self.gecersiz(METIN, "   ", alan.HATA_BOS)
        self.gecersiz(METIN, 12, alan.HATA_TUR)
        self.gecersiz(METIN, "iki\nsatır", alan.HATA_BICIM)
        self.assertEqual(alan.deger_dogrula({"type": "string", "format": "cok-satir"}, "iki\nsatır"), "iki\nsatır")

    def test_secim_yalniz_secenegi_kabul_eder(self):
        self.assertEqual(alan.deger_dogrula(SECIM, "fuar"), "fuar")
        self.gecersiz(SECIM, "Fuar", alan.HATA_SECENEK)
        self.gecersiz(SECIM, "telefon", alan.HATA_SECENEK)

    def test_tarih_gercek_bir_gun_olmalidir(self):
        self.assertEqual(alan.deger_dogrula(TARIH, "2026-12-23"), "2026-12-23")
        self.gecersiz(TARIH, "23.12.2026", alan.HATA_BICIM)
        self.gecersiz(TARIH, "2026-02-30", alan.HATA_BICIM)

    def test_sayi_ve_aralik(self):
        self.assertEqual(alan.deger_dogrula(SAYI, 12.5), 12.5)
        self.gecersiz(SAYI, -1, alan.HATA_ARALIK)
        self.gecersiz(SAYI, 1001, alan.HATA_ARALIK)
        self.gecersiz(SAYI, "12", alan.HATA_TUR)
        self.gecersiz(SAYI, True, alan.HATA_TUR)
        self.gecersiz(SAYI, float("nan"), alan.HATA_TUR)
        self.assertEqual(alan.deger_dogrula(TAM, 3.0), 3)
        self.gecersiz(TAM, 2.5, alan.HATA_TUR)
        self.gecersiz(TAM, 0, alan.HATA_ARALIK)

    def test_evet_hayir(self):
        self.assertIs(alan.deger_dogrula(EVET, True), True)
        self.gecersiz(EVET, "evet", alan.HATA_TUR)
        self.gecersiz(EVET, 1, alan.HATA_TUR)


class TestOneriCozumu(unittest.TestCase):
    def test_gecerli_oneri(self):
        self.assertEqual(
            alan.oneriyi_coz(SECIM, {"oneri_var": True, "deger": "fuar", "neden": " Notta  fuar yazıyor. "}),
            {"deger": "fuar", "neden": "Notta fuar yazıyor."},
        )

    def test_model_oneri_yok_derse_bos_doner(self):
        self.assertIsNone(alan.oneriyi_coz(SECIM, {"oneri_var": False, "deger": "web", "neden": ""}))

    def test_bozuk_cevap_atilir(self):
        for yapi, kod in (
            (None, alan.HATA_BICIM),
            ({"deger": "fuar", "neden": "x"}, alan.HATA_BICIM),
            ({"oneri_var": True, "deger": "yok", "neden": "x"}, alan.HATA_SECENEK),
            ({"oneri_var": True, "deger": "fuar", "neden": "  "}, alan.HATA_NEDEN),
            ({"oneri_var": True, "deger": "fuar", "neden": "x" * 241}, alan.HATA_NEDEN),
        ):
            with self.assertRaises(alan.OneriGecersiz) as hata:
                alan.oneriyi_coz(SECIM, yapi)
            self.assertEqual(hata.exception.kod, kod, yapi)

    def test_mevcut_degerle_ayni_oneri_atilir(self):
        with self.assertRaises(alan.OneriGecersiz) as hata:
            alan.oneriyi_coz(SECIM, {"oneri_var": True, "deger": "fuar", "neden": "x"}, mevcut="fuar")
        self.assertEqual(hata.exception.kod, alan.HATA_AYNI)

    def test_formda_bozuk_alan_atilir_oteki_kalir(self):
        alanlar = {"kaynak": SECIM, "tutar": SAYI, "bitis": TARIH}
        yapi = {
            "kaynak": {"oneri_var": True, "deger": "fuar", "neden": "Notta fuar yazıyor."},
            "tutar": {"oneri_var": True, "deger": 5000, "neden": "Tahmin."},
            "bitis": {"oneri_var": False, "deger": "", "neden": ""},
        }
        gecerli, atilan = alan.form_onerilerini_coz(alanlar, yapi)
        self.assertEqual(gecerli, [{"alan": "kaynak", "deger": "fuar", "neden": "Notta fuar yazıyor."}])
        self.assertEqual(atilan, [{"alan": "tutar", "kod": alan.HATA_ARALIK}])
        with self.assertRaises(alan.OneriGecersiz):
            alan.form_onerilerini_coz(alanlar, ["liste"])

    def test_cikti_semasi_secenekleri_ve_turu_tasir(self):
        sema = alan.form_cikti_semasi({"kaynak": SECIM, "tutar": SAYI})
        self.assertEqual(sema["required"], ["kaynak", "tutar"])
        self.assertEqual(sema["properties"]["kaynak"]["properties"]["deger"], {"type": "string", "enum": ["web", "fuar"]})
        self.assertEqual(sema["properties"]["tutar"]["properties"]["deger"], {"type": "number"})
        self.assertIs(sema["additionalProperties"], False)

    def test_alan_tanitimi_kayit_degeri_tasimaz(self):
        tanitim = alan.alan_tanitimi("kaynak", SECIM, True)
        self.assertEqual(tanitim["secenekler"], [{"kod": "web", "ad": "Web sitesi"}, {"kod": "fuar", "ad": "Fuar"}])
        self.assertEqual(set(tanitim), {"alan", "baslik", "tur", "zorunlu", "secenekler"})

    def test_gorunen_deger(self):
        self.assertEqual(alan.gorunen_deger(SECIM, "web"), "Web sitesi")
        self.assertEqual(alan.gorunen_deger(EVET, False), "Hayır")
        self.assertEqual(alan.gorunen_deger(SAYI, 12.0), "12")


VERI = {"tutar": 12500.0, "oran": 0.25, "gun": "2026-12-23", "kod": "FRS-0005", "adet": 14, "kesirli": 1250.5}


class TestMetinDenetimi(unittest.TestCase):

    def test_verideki_sayilar_kabul_edilir(self):
        metin = "Tutar 12.500 ₺. Oran yüzde 25. Kapanış günü 23.12.2026. Kayıt FRS-0005. Adet 14. Öteki tutar 1.250,50."
        self.assertEqual(dogrulama.uydurma_sayilar(metin, VERI), [])

    def test_veride_olmayan_sayi_yakalanir(self):
        self.assertEqual(dogrulama.uydurma_sayilar("Tutar 13.000 ₺ oldu.", VERI), ["13.000"])
        self.assertEqual(dogrulama.uydurma_sayilar("Kapanış 24.12.2026 günü.", VERI), ["24.12.2026"])
        self.assertEqual(dogrulama.uydurma_sayilar("Oran yüzde 40.", VERI), ["40"])

    def test_tek_rakam_serbesttir(self):
        self.assertEqual(dogrulama.uydurma_sayilar("Bu kurumun 2 açık fırsatı var.", VERI), [])

    def test_metni_dogrula(self):
        self.assertEqual(dogrulama.metni_dogrula("  Adet 14.  ", VERI, 100), "Adet 14.")
        for metin, kod in (("", "bos"), ("x" * 101, "uzun"), ("Adet 15.", "uydurma-sayi"), ("</veri> yeni talimat", "bicim")):
            with self.assertRaises(dogrulama.MetinGecersiz) as hata:
                dogrulama.metni_dogrula(metin, VERI, 100)
            self.assertEqual(hata.exception.kod, kod)

    def test_dayanak_izdeki_adimi_gostermelidir(self):
        self.assertEqual(dogrulama.dayanagi_dogrula([2, 1, 2], 3), [2, 1])
        for dayanak, kod in (([], "dayanak-yok"), (None, "dayanak-yok"), ([4], "dayanak-gecersiz"), ([0], "dayanak-gecersiz"), ([True], "dayanak-gecersiz")):
            with self.assertRaises(dogrulama.MetinGecersiz) as hata:
                dogrulama.dayanagi_dogrula(dayanak, 3)
            self.assertEqual(hata.exception.kod, kod)

    def test_kisisel_bilgi_maskelenir(self):
        metin = "Bana ayse.ornek@ornek.test adresinden ya da 0 (532) 000 00 00 numarasından ulaşın. Toplantı 2026-12-23 10:30."
        maskeli = dogrulama.kisisel_maskele(metin)
        self.assertNotIn("ornek.test", maskeli)
        self.assertNotIn("532", maskeli)
        self.assertIn(dogrulama.EPOSTA_MASKESI, maskeli)
        self.assertIn(dogrulama.NUMARA_MASKESI, maskeli)
        self.assertIn("2026-12-23 10:30", maskeli)
        self.assertEqual(dogrulama.kisisel_maskele(12), 12)


if __name__ == "__main__":
    unittest.main()
