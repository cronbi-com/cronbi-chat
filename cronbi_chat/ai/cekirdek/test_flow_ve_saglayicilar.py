"""Frappe'nin kendi sağlayıcı ayarının eşlenmesi ve sağlayıcı tablosu. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_flow_ve_saglayicilar`

Frappe 16.60.0 sürümünden beri yapay zekâ ayarını `Flow Provider` kaydında tutar.
`api` ve özel sağlayıcı 16.68.0 sürümünde geldi. Alan adları `docs/yapay-zeka/ARASTIRMA.md` dosyasındadır.
Testteki satırlar o kaydın alanlarıyla yazıldı. Bu sitede Frappe 15 çalışır ve bu kayıt yoktur.
"""

from __future__ import annotations

import unittest

from . import flow_esleme, saglayicilar
from .sinama import ag_kilidini_kur
from .turler import API_ANTHROPIC, API_GEMINI, API_OPENAI, API_UYUMLU, KADEMELER, SaglayiciAyari

ag_kilidini_kur()


def satir(provider, enabled=1, api="", base_url=None):
    return {"name": provider, "provider": provider, "enabled": enabled, "api": api, "base_url": base_url}


class FlowEsleme(unittest.TestCase):
    def test_bilinen_saglayici_kendi_bicimi_ve_adresiyle_eslenir(self):
        sonuc = flow_esleme.flow_saglayicilari([satir("anthropic"), satir("openai"), satir("gemini"), satir("groq")])
        self.assertEqual(sonuc.atlananlar, [])
        self.assertEqual(
            [(s.kod, s.api, s.taban_adres, s.etkin) for s in sonuc.saglayicilar],
            [
                ("anthropic", API_ANTHROPIC, "https://api.anthropic.com", True),
                ("openai", API_OPENAI, "https://api.openai.com/v1", True),
                ("gemini", API_GEMINI, "https://generativelanguage.googleapis.com/v1beta", True),
                ("groq", API_UYUMLU, "https://api.groq.com/openai/v1", True),
            ],
        )
        self.assertEqual(sonuc.saglayicilar[0].modeller["dengeli"], "claude-sonnet-5-6")

    def test_ozel_saglayici_api_ve_adres_alanindan_kurulur(self):
        sonuc = flow_esleme.flow_saglayicilari([satir("sirket-ici", api="chat_completions", base_url="https://yz.ornek.test/v1")])
        (ozel,) = sonuc.saglayicilar
        self.assertEqual((ozel.kod, ozel.api, ozel.taban_adres, ozel.modeller), ("sirket-ici", API_UYUMLU, "https://yz.ornek.test/v1", {}))

    def test_frappe_ekranindaki_adres_varsayilanin_onune_gecer(self):
        (s,) = flow_esleme.flow_saglayicilari([satir("openai", base_url="https://gecit.ornek.test/v1")]).saglayicilar
        self.assertEqual(s.taban_adres, "https://gecit.ornek.test/v1")

    def test_kapali_saglayici_kapali_gelir(self):
        (s,) = flow_esleme.flow_saglayicilari([satir("anthropic", enabled=0)]).saglayicilar
        self.assertFalse(s.etkin)

    def test_eslenemeyen_saglayici_nedeniyle_atlanir(self):
        sonuc = flow_esleme.flow_saglayicilari(
            [
                satir("azure"),  # Azure adres ister.
                satir("grove"),  # Frappe Cloud geçidi: bu katman desteklemez.
                satir("ozel-2", api="bilinmeyen", base_url="https://x.ornek.test"),
                satir("ozel-3", api="responses", base_url="http://sifresiz.ornek.test"),
            ]
        )
        self.assertEqual(sonuc.saglayicilar, [])
        self.assertEqual([a["kod"] for a in sonuc.atlananlar], ["azure", "grove", "ozel-2", "ozel-3"])
        self.assertTrue(all(a["neden"] for a in sonuc.atlananlar))

    def test_flow_modeli_kademeye_yazilir(self):
        sonuc = flow_esleme.flow_saglayicilari(
            [satir("anthropic"), satir("sirket-ici", api="chat_completions", base_url="https://yz.ornek.test/v1")],
            kucuk_model="anthropic/claude-haiku-5-5",
            varsayilan_model="sirket-ici/model-a/b",
        )
        anthropic, ozel = sonuc.saglayicilar
        self.assertEqual(anthropic.modeller["hizli"], "claude-haiku-5-5")
        # Model adı ilk eğik çizgiden sonraki bütün metindir.
        self.assertEqual(ozel.modeller, {"dengeli": "model-a/b"})

    def test_birlestirmede_kendi_ayarimiz_sirayi_ve_modelleri_belirler(self):
        kendi = [
            SaglayiciAyari(kod="openai", api=API_OPENAI, taban_adres="https://api.openai.com/v1", sira=1, modeller={"dengeli": "gpt-6.1-terra"}),
            SaglayiciAyari(kod="anthropic", api=API_ANTHROPIC, taban_adres="https://api.anthropic.com", sira=2, etkin=False, modeller={}),
        ]
        flow = flow_esleme.flow_saglayicilari([satir("anthropic"), satir("gemini")]).saglayicilar
        birlesik = flow_esleme.birlestir(kendi, flow)
        self.assertEqual([s.kod for s in birlesik], ["openai", "anthropic", "gemini"])
        self.assertEqual(birlesik[0].modeller, {"dengeli": "gpt-6.1-terra"})
        # Kendi kaydımız kapalıysa sağlayıcı kapalı kalır. Frappe ekranı bunu açmaz.
        self.assertFalse(birlesik[1].etkin)
        # Kendi kaydımızda yazılmayan kademe varsayılandan dolar.
        self.assertEqual(birlesik[1].modeller["guclu"], "claude-opus-5-6")
        # Yalnız Frappe ekranında olan sağlayıcı kendi kayıtlarımızdan sonra gelir.
        self.assertGreater(birlesik[2].sira, birlesik[1].sira)

    def test_flow_anahtari_saglayicinin_ilk_anahtari_olur(self):
        bilgi = flow_esleme.flow_anahtari("anthropic")
        self.assertEqual((bilgi.kimlik, bilgi.saglayici, bilgi.etiket), ("flow:anthropic", "anthropic", "Frappe ekranındaki anahtar"))
        self.assertLess(bilgi.sira, 0)


class FlowModelAnahtarlari(unittest.TestCase):
    """Frappe 16'da `Flow Model` kaydı kendi anahtarını taşıyabilir. Bir sağlayıcının ek anahtarlarının Frappe'deki yeri orasıdır."""

    def test_flow_modelinin_anahtari_saglayicinin_ek_anahtari_olur(self):
        bilgi = flow_esleme.flow_model_anahtari("Claude yedek", "anthropic", sira=2)
        self.assertEqual((bilgi.kimlik, bilgi.saglayici, bilgi.etiket), ("flowmodel:Claude yedek", "anthropic", "Frappe modeli: Claude yedek"))
        # Sağlayıcı kaydındaki anahtardan sonra, kendi eklediğimiz anahtarlardan önce gelir.
        self.assertLess(flow_esleme.flow_anahtari("anthropic").sira, bilgi.sira)
        self.assertLess(bilgi.sira, 0)

    def test_model_kimliginden_saglayici_bulunur(self):
        self.assertEqual(flow_esleme.model_saglayicisi({"provider": "anthropic", "model_id": "x/y"}), "anthropic")
        self.assertEqual(flow_esleme.model_saglayicisi({"provider": None, "model_id": "openai/gpt-6-luna"}), "openai")
        self.assertIsNone(flow_esleme.model_saglayicisi({"provider": None, "model_id": "adsiz"}))

    def test_ayni_deger_iki_yerde_yaziliysa_bir_kez_sayilir(self):
        # (kimlik, anahtarın parmak izi). İlk gelen kalır: önce sağlayıcı kaydı, sonra modeller, sonra kendi anahtarlarımız.
        sirali = [("flow:anthropic", 11), ("flowmodel:A", 22), ("flowmodel:B", 11), ("yz-1", 22), ("yz-2", 33), ("yz-3", None)]
        self.assertEqual(flow_esleme.tekrarsizlar(sirali), ["flow:anthropic", "flowmodel:A", "yz-2", "yz-3"])


class Saglayicilar(unittest.TestCase):
    def test_uc_ana_saglayicinin_her_kademede_modeli_vardir(self):
        for kod in ("anthropic", "openai", "gemini"):
            ayar = saglayicilar.varsayilan_ayar(kod)
            for kademe in KADEMELER:
                self.assertTrue(saglayicilar.model_coz(ayar, kademe), (kod, kademe))
            self.assertIsNone(saglayicilar.ayar_hatasi(ayar), kod)

    def test_frappe_ekranindaki_butun_saglayicilar_tabloda_vardir(self):
        # "Connect a provider to get started" ekranındaki liste. Özel sağlayıcı kodunu yönetici yazar.
        for kod in ("anthropic", "openai", "gemini", "openrouter", "xai", "groq", "deepseek", "mistral", "cerebras", "azure"):
            self.assertIsNotNone(saglayicilar.varsayilan_ayar(kod), kod)
        self.assertIsNone(saglayicilar.varsayilan_ayar("bilinmeyen"))

    def test_model_cozumu(self):
        ayar = SaglayiciAyari(kod="x", api=API_UYUMLU, taban_adres="https://x.ornek.test", modeller={"hizli": " m1 ", "dengeli": ""})
        self.assertEqual(saglayicilar.model_coz(ayar, "hizli"), "m1")
        self.assertIsNone(saglayicilar.model_coz(ayar, "dengeli"))
        self.assertIsNone(saglayicilar.model_coz(ayar, "guclu"))
        with self.assertRaises(ValueError):
            saglayicilar.model_coz(ayar, "en-iyi")

    def test_adres_denetimi(self):
        self.assertIsNone(saglayicilar.adres_hatasi("https://api.ornek.test/v1"))
        for kotu in ("http://api.ornek.test/v1", "", "api.ornek.test", "https://kullanici:parola@api.ornek.test", "https://api.ornek.test/v1?key=1", "ftp://x"):
            self.assertIsNotNone(saglayicilar.adres_hatasi(kotu), kotu)

    def test_ayar_denetimi(self):
        iyi = SaglayiciAyari(kod="sirket-ici", api=API_UYUMLU, taban_adres="https://x.ornek.test")
        self.assertIsNone(saglayicilar.ayar_hatasi(iyi))
        self.assertIsNotNone(saglayicilar.ayar_hatasi(SaglayiciAyari(kod="Büyük Harf", api=API_UYUMLU, taban_adres="https://x.ornek.test")))
        self.assertIsNotNone(saglayicilar.ayar_hatasi(SaglayiciAyari(kod="x", api="soap", taban_adres="https://x.ornek.test")))


if __name__ == "__main__":
    unittest.main()
