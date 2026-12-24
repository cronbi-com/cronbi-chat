"""Anahtar havuzu ve otomatik geçiş. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_havuz`

Kabul cümleleri proje sahibinin isteğinden gelir:
- Birincil sağlayıcı seçilebilir. Her sağlayıcıya birden çok anahtar eklenebilir.
- Bir anahtarın sınırı dolunca istek sıradaki anahtara kendiliğinden geçer.
- Her geçiş kaydedilir. Kayıtta istek içeriği ve anahtar yoktur.
- Hiçbir anahtar yanıt veremezse çağıran tek ve açık bir cümle alır.
"""

from __future__ import annotations

import threading
import unittest
from dataclasses import replace

from . import hatalar as h
from . import havuz, saglayicilar
from .depo import BellekDeposu
from .sinama import SahteSaat, SahteTasiyici, ag_kilidini_kur, yanit
from .tasima import TasimaHatasi
from .turler import (
    DURUM_BEKLIYOR,
    DURUM_GECERSIZ,
    DURUM_HAZIR,
    DURUM_TUKENDI,
    ROL_KULLANICI,
    CagriBaglami,
    GunlukSinir,
    Istek,
    Mesaj,
)

ag_kilidini_kur()

KEY_A1 = "sk-ant-GIZLI-birinci-0001"
KEY_A2 = "sk-ant-GIZLI-ikinci-0002"
KEY_O1 = "sk-oai-GIZLI-ucuncu-0003"
GIZLI_SORU = "MUSTERI-METNI-9f31"
SORU = Istek(mesajlar=(Mesaj(ROL_KULLANICI, GIZLI_SORU),), sistem="Kısa yazın.")
BAGLAM = CagriBaglami(proje="istoc", kullanici="murat@ornek.test", ozellik="asistan")

ANTHROPIC_TAMAM = {"content": [{"type": "text", "text": "Merhaba!"}], "stop_reason": "end_turn", "usage": {"input_tokens": 11, "output_tokens": 4}}
OPENAI_TAMAM = {
    "status": "completed",
    "output": [{"type": "message", "content": [{"type": "output_text", "text": "Selam!"}]}],
    "usage": {"input_tokens": 9, "output_tokens": 2},
}


def anthropic_hatasi(durum: int, tur: str, basliklar: dict | None = None, kod: str | None = None, ileti: str = "x"):
    hata = {"type": tur, "message": ileti}
    if kod:
        hata["details"] = {"error_code": kod}
    return yanit(durum, {"type": "error", "error": hata}, basliklar)


SINIR = lambda saniye="20": anthropic_hatasi(429, "rate_limit_error", {"retry-after": saniye})  # noqa: E731
KOTA = lambda: anthropic_hatasi(429, "rate_limit_error", kod="contract_spend_limit_reached")  # noqa: E731
GECERSIZ = lambda: anthropic_hatasi(401, "authentication_error")  # noqa: E731
YOGUN = lambda: anthropic_hatasi(529, "overloaded_error")  # noqa: E731
SUNUCU = lambda: anthropic_hatasi(500, "api_error")  # noqa: E731


class HavuzTesti(unittest.TestCase):
    def setUp(self):
        self.saat = SahteSaat()
        self.depo = BellekDeposu(saat=self.saat)
        self.depo.saglayici_ekle(saglayicilar.varsayilan_ayar("anthropic", sira=1))
        self.depo.saglayici_ekle(saglayicilar.varsayilan_ayar("openai", sira=2))
        self.a1 = self.depo.anahtar_ekle("anthropic", "Ana anahtar", KEY_A1, sira=1)
        self.a2 = self.depo.anahtar_ekle("anthropic", "Yedek anahtar", KEY_A2, sira=2)
        self.o1 = self.depo.anahtar_ekle("openai", "OpenAI anahtarı", KEY_O1, sira=1)

    def calistir(self, tasiyici, kademe="dengeli", istek=SORU, **ek):
        return havuz.calistir(self.depo, istek, kademe, BAGLAM, tasiyici=tasiyici, **ek)

    def durum(self, kimlik):
        return self.depo.anahtar(kimlik).durum

    def kullanilan_anahtarlar(self, tasiyici):
        return [c["basliklar"].get("x-api-key") or c["basliklar"].get("Authorization") for c in tasiyici.cagrilar]


class SiraVeBirincil(HavuzTesti):
    def test_birincil_saglayicinin_ilk_anahtari_kullanilir(self):
        tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
        cevap = self.calistir(tasiyici)
        self.assertEqual((cevap.metin, cevap.saglayici, cevap.model, cevap.anahtar_etiketi), ("Merhaba!", "anthropic", "claude-sonnet-5-6", "Ana anahtar"))
        self.assertTrue(cevap.canli)
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A1])
        self.assertEqual(self.depo.gecisler, [])
        (kayit,) = self.depo.kullanimlar
        self.assertEqual(
            (kayit.proje, kayit.kullanici, kayit.ozellik, kayit.saglayici, kayit.model, kayit.anahtar_etiketi),
            ("istoc", "murat@ornek.test", "asistan", "anthropic", "claude-sonnet-5-6", "Ana anahtar"),
        )
        self.assertEqual((kayit.girdi_belirtec, kayit.cikti_belirtec, kayit.sonuc, kayit.deneme), (11, 4, "tamam", 1))
        self.assertEqual(self.durum(self.a1).son_kullanim, self.saat.an)

    def test_ozellik_kademe_ister_model_her_saglayicida_ayri_cozulur(self):
        for kademe, model in (("hizli", "claude-haiku-5-5"), ("dengeli", "claude-sonnet-5-6"), ("guclu", "claude-opus-5-6")):
            tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
            self.assertEqual(self.calistir(tasiyici, kademe=kademe).model, model)
            self.assertEqual(tasiyici.cagrilar[0]["govde"]["model"], model)

    def test_sira_degisince_birincil_degisir(self):
        self.depo.saglayici_ekle(saglayicilar.varsayilan_ayar("openai", sira=0))
        tasiyici = SahteTasiyici(yanit(200, OPENAI_TAMAM))
        cevap = self.calistir(tasiyici)
        self.assertEqual((cevap.saglayici, cevap.model), ("openai", "gpt-6.2-sol"))

    def test_kapali_saglayici_ve_kapali_anahtar_atlanir(self):
        self.depo.saglayici_ekle(replace(saglayicilar.varsayilan_ayar("anthropic", sira=1), etkin=False))
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, OPENAI_TAMAM))).saglayici, "openai")
        self.depo.saglayici_ekle(saglayicilar.varsayilan_ayar("anthropic", sira=1))
        self.depo.anahtar_ekle("anthropic", "Ana anahtar", KEY_A1, sira=1, etkin=False)
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))).anahtar_etiketi, "Yedek anahtar")

    def test_kademe_modeli_yazilmamis_saglayici_atlanir(self):
        ayar = saglayicilar.varsayilan_ayar("anthropic", sira=1)
        self.depo.saglayici_ekle(replace(ayar, modeller={"hizli": "claude-haiku-5-5"}))
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, OPENAI_TAMAM)), kademe="guclu").saglayici, "openai")

    def test_model_izin_listesi_olan_anahtar_yalniz_o_modellerde_kullanilir(self):
        self.depo.anahtar_ekle("anthropic", "Ana anahtar", KEY_A1, sira=1, izinli_modeller=("claude-haiku-5-5",))
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM)), kademe="dengeli").anahtar_etiketi, "Yedek anahtar")
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM)), kademe="hizli").anahtar_etiketi, "Ana anahtar")


class OtomatikGecis(HavuzTesti):
    def test_kisa_sinirda_yalniz_o_anahtar_bekler_ve_istek_siradaki_anahtara_gecer(self):
        tasiyici = SahteTasiyici(SINIR("20"), yanit(200, ANTHROPIC_TAMAM))
        cevap = self.calistir(tasiyici)
        self.assertEqual((cevap.saglayici, cevap.anahtar_etiketi), ("anthropic", "Yedek anahtar"))
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A1, KEY_A2])
        bekleyen = self.durum(self.a1)
        self.assertEqual((bekleyen.durum, bekleyen.bitis), (DURUM_BEKLIYOR, self.saat.an + 20))
        self.assertEqual(self.durum(self.a2).durum, DURUM_HAZIR)
        (gecis,) = self.depo.gecisler
        self.assertEqual(
            (gecis.proje, gecis.kullanici, gecis.ozellik, gecis.onceki_saglayici, gecis.onceki_anahtar),
            ("istoc", "murat@ornek.test", "asistan", "anthropic", "Ana anahtar"),
        )
        self.assertEqual((gecis.sonraki_saglayici, gecis.sonraki_anahtar, gecis.neden, gecis.bekleme_bitis), ("anthropic", "Yedek anahtar", h.KISA_SINIR, self.saat.an + 20))
        self.assertEqual([(k.sonuc, k.anahtar_etiketi, k.deneme) for k in self.depo.kullanimlar], [(h.KISA_SINIR, "Ana anahtar", 1), ("tamam", "Yedek anahtar", 2)])

    def test_bekleyen_anahtar_sonraki_istekte_hic_denenmez_sure_bitince_yeniden_kullanilir(self):
        self.calistir(SahteTasiyici(SINIR("20"), yanit(200, ANTHROPIC_TAMAM)))
        self.saat.ilerle(19)
        tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
        self.assertEqual(self.calistir(tasiyici).anahtar_etiketi, "Yedek anahtar")
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A2])
        # Süre okunurken biter. Durumu değiştiren zamanlanmış bir iş yoktur.
        self.saat.ilerle(1)
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))).anahtar_etiketi, "Ana anahtar")

    def test_kotasi_biten_anahtar_tukendi_olur_ve_saglayicinin_anahtarlari_bitince_siradaki_saglayiciya_gecilir(self):
        tasiyici = SahteTasiyici(KOTA(), KOTA(), yanit(200, OPENAI_TAMAM))
        cevap = self.calistir(tasiyici)
        self.assertEqual((cevap.saglayici, cevap.model, cevap.anahtar_etiketi), ("openai", "gpt-6.2-sol", "OpenAI anahtarı"))
        self.assertEqual((self.durum(self.a1).durum, self.durum(self.a1).bitis), (DURUM_TUKENDI, None))
        self.assertEqual(self.durum(self.a2).durum, DURUM_TUKENDI)
        self.assertEqual([(g.onceki_anahtar, g.sonraki_saglayici, g.sonraki_anahtar, g.neden) for g in self.depo.gecisler],
                         [("Ana anahtar", "anthropic", "Yedek anahtar", h.KOTA_BITTI), ("Yedek anahtar", "openai", "OpenAI anahtarı", h.KOTA_BITTI)])
        # Tükenen anahtar zaman geçse de denenmez.
        self.saat.ilerle(10**7)
        sonra = SahteTasiyici(yanit(200, OPENAI_TAMAM))
        self.calistir(sonra)
        self.assertEqual(self.kullanilan_anahtarlar(sonra), [f"Bearer {KEY_O1}"])

    def test_gecersiz_anahtar_isaretlenir_ve_siradaki_anahtar_denenir(self):
        cevap = self.calistir(SahteTasiyici(GECERSIZ(), yanit(200, ANTHROPIC_TAMAM)))
        self.assertEqual(cevap.anahtar_etiketi, "Yedek anahtar")
        self.assertEqual(self.durum(self.a1).durum, DURUM_GECERSIZ)
        self.assertEqual(self.depo.gecisler[0].neden, h.ANAHTAR_GECERSIZ)

    def test_asiri_yukte_ayni_saglayicinin_oteki_anahtari_denenmez_ve_anahtar_suclanmaz(self):
        tasiyici = SahteTasiyici(YOGUN(), yanit(200, OPENAI_TAMAM))
        cevap = self.calistir(tasiyici)
        self.assertEqual(cevap.saglayici, "openai")
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A1, f"Bearer {KEY_O1}"])
        self.assertEqual((self.durum(self.a1).durum, self.durum(self.a1).ardisik_hata), (DURUM_HAZIR, 1))
        # Tek hata anahtarı kapatmadı: sonraki istek yine ilk anahtarı dener.
        sonra = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
        self.assertEqual(self.calistir(sonra).anahtar_etiketi, "Ana anahtar")
        self.assertEqual(self.durum(self.a1).ardisik_hata, 0)

    def test_zaman_asimi_ve_sunucu_hatasinda_siradaki_anahtar_denenir(self):
        for hata in (TasimaHatasi(h.ZAMAN_ASIMI), TasimaHatasi(h.BAGLANTI), SUNUCU()):
            self.setUp()
            tasiyici = SahteTasiyici(hata, yanit(200, ANTHROPIC_TAMAM))
            self.assertEqual(self.calistir(tasiyici).anahtar_etiketi, "Yedek anahtar")
            self.assertEqual(self.durum(self.a1).durum, DURUM_HAZIR)

    def test_art_arda_uc_gecici_hatadan_sonra_devre_acilir_ve_anahtar_kisa_sure_denenmez(self):
        for _ in range(3):
            self.calistir(SahteTasiyici(SUNUCU(), yanit(200, ANTHROPIC_TAMAM)))
        tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
        self.assertEqual(self.calistir(tasiyici).anahtar_etiketi, "Yedek anahtar")
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A2])
        self.saat.ilerle(30)
        self.assertEqual(self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))).anahtar_etiketi, "Ana anahtar")

    def test_izin_ya_da_model_hatasinda_siradaki_saglayici_denenir_ve_durum_degismez(self):
        # Yanlış model adı sağlayıcının bütün anahtarlarında aynı hatayı verir. Deneme hakkı öteki anahtarlarda harcanmaz.
        for hata_yaniti in (anthropic_hatasi(404, "not_found_error"), anthropic_hatasi(403, "permission_error")):
            self.setUp()
            tasiyici = SahteTasiyici(hata_yaniti, yanit(200, OPENAI_TAMAM))
            self.assertEqual(self.calistir(tasiyici).saglayici, "openai")
            self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A1, f"Bearer {KEY_O1}"])
            self.assertEqual((self.durum(self.a1).durum, self.durum(self.a1).son_hata_sinifi), (DURUM_HAZIR, h.IZIN_YA_DA_MODEL))

    def test_okunamayan_basarili_yanitta_siradaki_anahtar_denenir(self):
        tasiyici = SahteTasiyici(yanit(200, "<html>"), yanit(200, ANTHROPIC_TAMAM))
        self.assertEqual(self.calistir(tasiyici).anahtar_etiketi, "Yedek anahtar")
        self.assertEqual((self.durum(self.a1).durum, self.durum(self.a1).ardisik_hata), (DURUM_HAZIR, 1))

    def test_degeri_okunamayan_anahtar_atlanir(self):
        asil = self.depo.anahtar_degeri

        def oku(kimlik):
            if kimlik == self.a1:
                raise ValueError("Anahtarın değeri okunamadı.")
            return asil(kimlik)

        self.depo.anahtar_degeri = oku
        tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
        self.assertEqual(self.calistir(tasiyici).anahtar_etiketi, "Yedek anahtar")
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A2])

    def test_toplam_sure_butcesi_dolunca_yeni_deneme_baslamaz(self):
        def yavas(saniye, hazir):
            def yanitla(adres, secret_basliklar, govde):
                self.saat.ilerle(saniye)
                return hazir

            return yanitla

        tasiyici = SahteTasiyici(yavas(25, SUNUCU()), yavas(25, SUNUCU()), yanit(200, OPENAI_TAMAM))
        with self.assertRaises(h.YapayZekaKullanilamaz):
            self.calistir(tasiyici, ayar=havuz.HavuzAyari(toplam_sure=40))
        self.assertEqual(len(tasiyici.cagrilar), 2)
        # İkinci denemenin süre sınırı kalan bütçeye iner.
        self.assertEqual([c["sure"] for c in tasiyici.cagrilar], [40, 15])

    def test_deneme_sayisi_sinirlidir(self):
        for no in range(3, 9):
            self.depo.anahtar_ekle("anthropic", f"Anahtar {no}", f"sk-ant-GIZLI-{no}", sira=no)
        tasiyici = SahteTasiyici(*[SUNUCU() for _ in range(8)])
        with self.assertRaises(h.YapayZekaKullanilamaz):
            self.calistir(tasiyici, ayar=havuz.HavuzAyari(en_cok_deneme=4))
        self.assertEqual(len(tasiyici.cagrilar), 4)

    def test_anahtar_degistikten_sonra_gelen_eski_hata_yeni_anahtari_gecersiz_saymaz(self):
        def degistir_ve_reddet(adres, secret_basliklar, govde):
            # Yanıt beklenirken yönetici anahtarı yeniledi.
            self.depo.anahtar_degistir(self.a1, "sk-ant-GIZLI-yeni-0009")
            return GECERSIZ()

        self.calistir(SahteTasiyici(degistir_ve_reddet, yanit(200, ANTHROPIC_TAMAM)))
        self.assertEqual(self.durum(self.a1).durum, DURUM_HAZIR)


class ProjeyeOzelAnahtar(HavuzTesti):
    def test_projeye_ayrilan_anahtari_yalniz_o_proje_kullanir(self):
        self.depo.anahtar_ekle("anthropic", "Ana anahtar", KEY_A1, sira=1, proje="segika")
        tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM), yanit(200, ANTHROPIC_TAMAM))
        self.assertEqual(self.calistir(tasiyici).anahtar_etiketi, "Yedek anahtar")
        segika = CagriBaglami(proje="segika", kullanici="sahip.segika@ornek.test", ozellik="asistan")
        self.assertEqual(havuz.calistir(self.depo, SORU, "dengeli", segika, tasiyici=tasiyici).anahtar_etiketi, "Ana anahtar")

    def test_kullanim_kaydi_onbellek_belirteclerini_tasir(self):
        onbellekli = {**ANTHROPIC_TAMAM, "usage": {"input_tokens": 10, "output_tokens": 4, "cache_read_input_tokens": 900, "cache_creation_input_tokens": 50}}
        self.calistir(SahteTasiyici(yanit(200, onbellekli)))
        (kayit,) = self.depo.kullanimlar
        self.assertEqual((kayit.girdi_belirtec, kayit.onbellek_okuma, kayit.onbellek_yazma), (960, 900, 50))


class IstekHatalari(HavuzTesti):
    def test_istegin_kendisi_reddedilirse_gecis_olmaz(self):
        durumlar = {
            h.BAGLAM_UZUN: anthropic_hatasi(400, "invalid_request_error", ileti="prompt is too long: 9 tokens > 8 maximum"),
            h.ISTEK_BUYUK: anthropic_hatasi(413, "request_too_large"),
            h.ISTEK_HATALI: anthropic_hatasi(400, "invalid_request_error"),
        }
        for sinif, hata_yaniti in durumlar.items():
            self.setUp()
            tasiyici = SahteTasiyici(hata_yaniti)
            with self.assertRaises(h.IstekReddedildi) as hata:
                self.calistir(tasiyici)
            self.assertEqual(hata.exception.sinif, sinif)
            self.assertEqual(len(tasiyici.cagrilar), 1, sinif)
            self.assertEqual(self.depo.gecisler, [], sinif)
            self.assertEqual(self.durum(self.a1).durum, DURUM_HAZIR, sinif)
            self.assertEqual([k.sonuc for k in self.depo.kullanimlar], [sinif])

    def test_yan_etki_ureten_istek_baska_anahtarla_yeniden_denenmez(self):
        istek = replace(SORU, tekrar_yok=True)
        tasiyici = SahteTasiyici(SINIR("20"), yanit(200, ANTHROPIC_TAMAM))
        with self.assertRaises(h.YapayZekaKullanilamaz) as hata:
            self.calistir(tasiyici, istek=istek)
        self.assertEqual(hata.exception.kod, h.KOD_HEPSI_KULLANILAMAZ)
        self.assertEqual(len(tasiyici.cagrilar), 1)
        # Anahtarın durumu yine de işaretlenir.
        self.assertEqual(self.durum(self.a1).durum, DURUM_BEKLIYOR)


class HepsiKullanilamaz(HavuzTesti):
    def test_hicbir_anahtar_yanit_veremezse_tek_cumle_ve_en_erken_an_doner(self):
        tasiyici = SahteTasiyici(SINIR("40"), SINIR("25"), yanit(429, {"error": {"code": "rate_limit_exceeded"}}, {"retry-after": "90"}))
        with self.assertRaises(h.YapayZekaKullanilamaz) as hata:
            self.calistir(tasiyici)
        self.assertEqual(hata.exception.kod, h.KOD_HEPSI_KULLANILAMAZ)
        self.assertEqual(hata.exception.cumle, "Yapay zekâ şu anda kullanılamıyor.")
        self.assertEqual(hata.exception.en_erken, self.saat.an + 25)
        son = self.depo.gecisler[-1]
        self.assertEqual((son.onceki_saglayici, son.sonraki_saglayici, son.sonraki_anahtar), ("openai", None, None))
        # Bekleme sürerken yeni istek sağlayıcıya hiç gitmez.
        bos = SahteTasiyici()
        with self.assertRaises(h.YapayZekaKullanilamaz) as ikinci:
            self.calistir(bos)
        self.assertEqual((bos.cagrilar, ikinci.exception.en_erken), ([], self.saat.an + 25))

    def test_sureli_bekleme_yoksa_en_erken_an_bos_doner(self):
        with self.assertRaises(h.YapayZekaKullanilamaz) as hata:
            self.calistir(SahteTasiyici(GECERSIZ(), KOTA(), yanit(401, {"error": {"message": "x"}})))
        self.assertIsNone(hata.exception.en_erken)

    def test_saglayici_yoksa_ve_katman_kapaliysa_ayri_kod_doner(self):
        bos = BellekDeposu(saat=self.saat)
        with self.assertRaises(h.YapayZekaKullanilamaz) as hata:
            havuz.calistir(bos, SORU, "dengeli", BAGLAM, tasiyici=SahteTasiyici())
        self.assertEqual((hata.exception.kod, hata.exception.cumle), (h.KOD_AYAR_YOK, "Bu sitede yapay zekâ henüz bağlanmadı."))
        self.depo.acik = False
        tasiyici = SahteTasiyici()
        with self.assertRaises(h.YapayZekaKullanilamaz) as kapali:
            self.calistir(tasiyici)
        self.assertEqual((kapali.exception.kod, tasiyici.cagrilar), (h.KOD_KAPALI, []))

    def test_bekleme_butcesi_icindeyse_bir_kez_beklenir_ve_yeniden_denenir(self):
        self.depo.anahtar_ekle("anthropic", "Yedek anahtar", KEY_A2, sira=2, etkin=False)
        self.depo.saglayici_ekle(replace(saglayicilar.varsayilan_ayar("openai", sira=2), etkin=False))
        uykular = []

        def uyu(saniye):
            uykular.append(saniye)
            self.saat.ilerle(saniye)

        tasiyici = SahteTasiyici(SINIR("2"), yanit(200, ANTHROPIC_TAMAM))
        cevap = self.calistir(tasiyici, uyu=uyu, ayar=havuz.HavuzAyari(bekleme_butcesi=3))
        self.assertEqual((cevap.anahtar_etiketi, uykular), ("Ana anahtar", [2]))
        # Bütçeyi aşan bekleme yapılmaz.
        self.setUp()
        self.depo.anahtar_ekle("anthropic", "Yedek anahtar", KEY_A2, sira=2, etkin=False)
        self.depo.saglayici_ekle(replace(saglayicilar.varsayilan_ayar("openai", sira=2), etkin=False))
        uykular.clear()
        with self.assertRaises(h.YapayZekaKullanilamaz):
            self.calistir(SahteTasiyici(SINIR("20")), uyu=uyu, ayar=havuz.HavuzAyari(bekleme_butcesi=3))
        self.assertEqual(uykular, [])


class GunlukSinirlar(HavuzTesti):
    def test_proje_siniri_dolunca_istek_saglayiciya_gitmez(self):
        self.depo.sinir = GunlukSinir(proje_siniri=2)
        for _ in range(2):
            self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM)))
        tasiyici = SahteTasiyici()
        with self.assertRaises(h.YapayZekaKullanilamaz) as hata:
            self.calistir(tasiyici)
        self.assertEqual((hata.exception.kod, tasiyici.cagrilar), (h.KOD_GUNLUK_SINIR_PROJE, []))
        self.assertEqual(hata.exception.cumle, "Projenizin bugünkü yapay zekâ sınırı doldu. Sınır yarın yenilenir.")
        # Başka proje bu sınırdan etkilenmez.
        baska = CagriBaglami(proje="segika", kullanici="sahip.segika@ornek.test", ozellik="asistan")
        self.assertEqual(havuz.calistir(self.depo, SORU, "dengeli", baska, tasiyici=SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))).metin, "Merhaba!")

    def test_kullanici_siniri(self):
        self.depo.sinir = GunlukSinir(kullanici_siniri=1)
        self.calistir(SahteTasiyici(yanit(200, ANTHROPIC_TAMAM)))
        with self.assertRaises(h.YapayZekaKullanilamaz) as hata:
            self.calistir(SahteTasiyici())
        self.assertEqual(hata.exception.kod, h.KOD_GUNLUK_SINIR_KULLANICI)


class EsZamanlilik(HavuzTesti):
    def test_ayni_anda_sinira_takilan_iki_istek_de_yedek_anahtarla_yanit_alir(self):
        bariyer = threading.Barrier(2, timeout=5)

        def yanitla(adres, secret_basliklar, govde):
            if secret_basliklar["x-api-key"] == KEY_A1:
                # İki istek de ilk anahtarın sınır yanıtını aynı anda alır.
                bariyer.wait()
                return SINIR("20")
            return yanit(200, ANTHROPIC_TAMAM)

        tasiyici = SahteTasiyici(*[yanitla] * 4)
        sonuclar, hatalar_ = [], []

        def is_():
            try:
                sonuclar.append(self.calistir(tasiyici).anahtar_etiketi)
            except Exception as hata:  # noqa: BLE001
                hatalar_.append(hata)

        isler = [threading.Thread(target=is_) for _ in range(2)]
        for i in isler:
            i.start()
        for i in isler:
            i.join(10)
        self.assertEqual((hatalar_, sorted(sonuclar)), ([], ["Yedek anahtar", "Yedek anahtar"]))
        bekleyen = self.durum(self.a1)
        self.assertEqual((bekleyen.durum, bekleyen.bitis), (DURUM_BEKLIYOR, self.saat.an + 20))
        self.assertEqual(len(self.depo.gecisler), 2)

    def test_es_zamanli_durum_guncellemelerinde_hicbir_yazi_kaybolmaz(self):
        from . import durum
        from .hatalar import Siniflama

        adet = 64
        bariyer = threading.Barrier(adet, timeout=5)

        def is_():
            bariyer.wait()
            self.depo.durum_guncelle(self.a1, durum.hata(Siniflama(h.SUNUCU_HATASI), self.saat.an))

        isler = [threading.Thread(target=is_) for _ in range(adet)]
        for i in isler:
            i.start()
        for i in isler:
            i.join(10)
        self.assertEqual(self.durum(self.a1).ardisik_hata, adet)


class GizlilikVeIcerik(HavuzTesti):
    def test_kayitlarda_ve_cevapta_anahtar_ve_istek_icerigi_yoktur(self):
        cevap = self.calistir(SahteTasiyici(SINIR("20"), yanit(200, ANTHROPIC_TAMAM)))
        metin = repr(cevap) + repr(self.depo.gecisler) + repr(self.depo.kullanimlar) + repr(self.depo.anahtarlar("anthropic"))
        for gizli in (KEY_A1, KEY_A2, GIZLI_SORU):
            self.assertNotIn(gizli, metin)


class KullanilabilirlikVeDeneme(HavuzTesti):
    def test_kullanilabilirlik_birincil_saglayiciyi_soyler_ve_saglayiciya_istek_gondermez(self):
        sonuc = havuz.kullanilabilirlik(self.depo, "dengeli")
        self.assertEqual((sonuc.kullanilabilir, sonuc.saglayici, sonuc.model, sonuc.kod), (True, "anthropic", "claude-sonnet-5-6", None))

    def test_kullanilabilirlik_hazir_anahtar_yoksa_nedeni_ve_cumleyi_verir(self):
        with self.assertRaises(h.YapayZekaKullanilamaz):
            self.calistir(SahteTasiyici(SINIR("40"), SINIR("25"), yanit(429, {"error": {"code": "rate_limit_exceeded"}}, {"retry-after": "90"})))
        sonuc = havuz.kullanilabilirlik(self.depo, "dengeli")
        self.assertEqual((sonuc.kullanilabilir, sonuc.kod, sonuc.cumle, sonuc.en_erken), (False, h.KOD_HEPSI_KULLANILAMAZ, "Yapay zekâ şu anda kullanılamıyor.", self.saat.an + 25))
        self.depo.acik = False
        self.assertEqual(havuz.kullanilabilirlik(self.depo, "dengeli").kod, h.KOD_KAPALI)
        self.assertEqual(havuz.kullanilabilirlik(BellekDeposu(), "dengeli").kod, h.KOD_AYAR_YOK)

    def test_anahtar_denemesi_sonucu_siniflandirir_ve_durumu_gunceller(self):
        tasiyici = SahteTasiyici(yanit(200, ANTHROPIC_TAMAM))
        tamam = havuz.anahtar_dene(self.depo, self.a2, tasiyici=tasiyici)
        self.assertEqual((tamam.tamam, tamam.sinif, tamam.cumle, tamam.model), (True, None, "Anahtar çalışıyor. Sağlayıcı deneme isteğini yanıtladı.", "claude-haiku-5-5"))
        # Deneme küçük bir istektir: en ucuz kademe ve kısa cevap.
        self.assertLessEqual(tasiyici.cagrilar[0]["govde"]["max_tokens"], 64)
        self.assertEqual(self.kullanilan_anahtarlar(tasiyici), [KEY_A2])
        kotu = havuz.anahtar_dene(self.depo, self.a1, tasiyici=SahteTasiyici(GECERSIZ()))
        self.assertEqual((kotu.tamam, kotu.sinif, kotu.cumle), (False, h.ANAHTAR_GECERSIZ, "Sağlayıcı bu anahtarı kabul etmedi."))
        self.assertEqual(self.durum(self.a1).durum, DURUM_GECERSIZ)
        self.assertEqual(self.depo.kullanimlar[-1].ozellik, "anahtar-denemesi")

    def test_basarili_deneme_gecersiz_anahtari_yeniden_acar(self):
        havuz.anahtar_dene(self.depo, self.a1, tasiyici=SahteTasiyici(GECERSIZ()))
        havuz.anahtar_dene(self.depo, self.a1, tasiyici=SahteTasiyici(yanit(200, ANTHROPIC_TAMAM)))
        self.assertEqual(self.durum(self.a1).durum, DURUM_HAZIR)


if __name__ == "__main__":
    unittest.main()
