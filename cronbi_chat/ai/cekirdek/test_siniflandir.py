"""Sağlayıcı hatalarının sınıflandırılması. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_siniflandir`

Her satır resmî belgede yazan bir hata biçimidir. Kaynaklar `docs/yapay-zeka/ARASTIRMA.md` dosyasındadır.
Beklenen sınıf o belgedeki sınıflandırma tablosundan gelir, koddan kopyalanmadı.
"""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone

from . import hatalar as h
from .sinama import ag_kilidini_kur
from .siniflandir import bekleme_oku, siniflandir
from .turler import API_ANTHROPIC, API_GEMINI, API_OPENAI, API_UYUMLU

ag_kilidini_kur()

# 15 Ocak 2027 Cuma günü saat 12.00 (UTC).
SIMDI = datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc).timestamp()
SUBAT_BASI = datetime(2027, 2, 1, 0, 0, tzinfo=timezone.utc).timestamp()
YARIN_SEKIZ = datetime(2027, 1, 16, 8, 0, tzinfo=timezone.utc).timestamp()


def anthropic_govdesi(tur: str, ileti: str = "x", kod: str | None = None) -> str:
    hata = {"type": tur, "message": ileti}
    if kod:
        hata["details"] = {"error_code": kod}
    return json.dumps({"type": "error", "error": hata, "request_id": "req_1"})


def openai_govdesi(kod=None, tur=None, ileti: str = "x") -> str:
    return json.dumps({"error": {"message": ileti, "type": tur, "code": kod, "param": None}})


def gemini_govdesi(kod: str, ileti: str = "x") -> str:
    return json.dumps({"error": {"code": kod, "message": ileti}})


class Anthropic(unittest.TestCase):
    def s(self, durum, govde, basliklar=None):
        return siniflandir(API_ANTHROPIC, durum, basliklar or {}, govde, SIMDI)

    def test_kisa_sinir_bekleme_basligiyla(self):
        sonuc = self.s(429, anthropic_govdesi("rate_limit_error"), {"retry-after": "12"})
        self.assertEqual((sonuc.sinif, sonuc.bekleme, sonuc.sifirlanma), (h.KISA_SINIR, 12.0, None))

    def test_kisa_sinir_baslik_yoksa_biten_kovanin_yenilenme_ani(self):
        yenilenme = datetime.fromtimestamp(SIMDI + 30, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        sonra = datetime.fromtimestamp(SIMDI + 300, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        basliklar = {
            "anthropic-ratelimit-tokens-remaining": "0",
            "anthropic-ratelimit-tokens-reset": yenilenme,
            # Bu kova dolu. Yenilenme anı beklemeyi belirlemez.
            "anthropic-ratelimit-requests-remaining": "40",
            "anthropic-ratelimit-requests-reset": sonra,
        }
        sonuc = self.s(429, anthropic_govdesi("rate_limit_error"), basliklar)
        self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, 30.0))

    def test_kisa_sinir_hicbir_ipucu_yoksa_bekleme_bos(self):
        sonuc = self.s(429, anthropic_govdesi("rate_limit_error"))
        self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, None))

    def test_aylik_harcama_siniri_kotadir_ve_ay_basinda_yenilenir(self):
        sonuc = self.s(429, anthropic_govdesi("rate_limit_error", "You have reached your API usage limits", "enforced_spend_limit_reached"))
        self.assertEqual((sonuc.sinif, sonuc.sifirlanma), (h.KOTA_BITTI, SUBAT_BASI))

    def test_sozlesme_harcama_siniri_kotadir_yenilenme_ani_bilinmez(self):
        sonuc = self.s(429, anthropic_govdesi("rate_limit_error", "x", "contract_spend_limit_reached"))
        self.assertEqual((sonuc.sinif, sonuc.sifirlanma), (h.KOTA_BITTI, None))

    def test_artis_siniri_ve_sema_derleme_siniri_kisa_sinirdir(self):
        for kod in ("ramp_limit_exceeded", "schema_compilation_rate_limit_exceeded"):
            sonuc = self.s(429, anthropic_govdesi("rate_limit_error", "x", kod), {"retry-after": "5"})
            self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, 5.0), kod)

    def test_kendi_koydugunuz_harcama_siniri_kotadir(self):
        for ileti in ("You have reached your specified API usage limits.", "You have reached your specified workspace API usage limits."):
            self.assertEqual(self.s(400, anthropic_govdesi("invalid_request_error", ileti)).sinif, h.KOTA_BITTI)

    def test_biten_bakiye_kotadir(self):
        ileti = "Your credit balance is too low to access the Anthropic API. Please go to Plans & Billing to upgrade or purchase credits."
        # Belge bu iletinin durum kodunu yazmıyor. İki olası kod da aynı sınıfı vermeli.
        self.assertEqual(self.s(400, anthropic_govdesi("invalid_request_error", ileti)).sinif, h.KOTA_BITTI)
        self.assertEqual(self.s(403, anthropic_govdesi("permission_error", ileti)).sinif, h.KOTA_BITTI)
        self.assertEqual(self.s(402, anthropic_govdesi("billing_error")).sinif, h.KOTA_BITTI)

    def test_gecersiz_anahtar(self):
        self.assertEqual(self.s(401, anthropic_govdesi("authentication_error", "invalid x-api-key")).sinif, h.ANAHTAR_GECERSIZ)

    def test_cors_iletisi_anahtar_hatasi_degildir(self):
        ileti = "CORS requests are not allowed for this Organization"
        self.assertEqual(self.s(401, anthropic_govdesi("authentication_error", ileti)).sinif, h.ISTEK_HATALI)

    def test_izin_ve_model(self):
        self.assertEqual(self.s(403, anthropic_govdesi("permission_error")).sinif, h.IZIN_YA_DA_MODEL)
        self.assertEqual(self.s(404, anthropic_govdesi("not_found_error")).sinif, h.IZIN_YA_DA_MODEL)

    def test_asiri_yuk(self):
        self.assertEqual(self.s(529, anthropic_govdesi("overloaded_error")).sinif, h.ASIRI_YUK)
        self.assertEqual(self.s(503, anthropic_govdesi("overloaded_error")).sinif, h.ASIRI_YUK)

    def test_sunucu_hatasi_ve_zaman_asimi(self):
        self.assertEqual(self.s(500, anthropic_govdesi("api_error")).sinif, h.SUNUCU_HATASI)
        self.assertEqual(self.s(500, anthropic_govdesi("timeout_error")).sinif, h.ZAMAN_ASIMI)
        self.assertEqual(self.s(504, anthropic_govdesi("timeout_error")).sinif, h.ZAMAN_ASIMI)

    def test_uzun_baglam(self):
        ileti = "prompt is too long: 1200000 tokens > 1000000 maximum"
        self.assertEqual(self.s(400, anthropic_govdesi("invalid_request_error", ileti)).sinif, h.BAGLAM_UZUN)

    def test_buyuk_istek_json_olmayan_govdeyle(self):
        self.assertEqual(self.s(413, "<html>Request Entity Too Large</html>").sinif, h.ISTEK_BUYUK)

    def test_oteki_400_hatali_istektir(self):
        self.assertEqual(self.s(400, anthropic_govdesi("invalid_request_error", "max_tokens: field required")).sinif, h.ISTEK_HATALI)

    def test_saglayici_tekrar_istemiyorsa_isaretlenir(self):
        self.assertTrue(self.s(500, anthropic_govdesi("api_error"), {"x-should-retry": "false"}).saglayici_tekrar_istemiyor)
        self.assertFalse(self.s(500, anthropic_govdesi("api_error"), {"x-should-retry": "true"}).saglayici_tekrar_istemiyor)
        self.assertFalse(self.s(500, anthropic_govdesi("api_error")).saglayici_tekrar_istemiyor)


class OpenAI(unittest.TestCase):
    def s(self, durum, govde, basliklar=None, api=API_OPENAI):
        return siniflandir(api, durum, basliklar or {}, govde, SIMDI)

    def test_kisa_sinirda_milisaniye_basligi_once_gelir(self):
        sonuc = self.s(429, openai_govdesi("rate_limit_exceeded"), {"retry-after-ms": "56000", "retry-after": "60"})
        self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, 56.0))

    def test_artis_siniri_kisa_sinirdir(self):
        sonuc = self.s(429, openai_govdesi("slow_down", "rate_limit_error"), {"retry-after": "3"})
        self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, 3.0))

    def test_bekleme_basligi_tarih_olabilir(self):
        tarih = datetime.fromtimestamp(SIMDI + 90, tz=timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
        self.assertEqual(self.s(429, openai_govdesi("rate_limit_exceeded"), {"retry-after": tarih}).bekleme, 90.0)

    def test_sayac_basliklari_beklemeyi_belirlemez(self):
        # Belge açıkça yazar: `x-ratelimit-reset-*` başlıklarıyla yeniden deneme planlanmaz.
        basliklar = {"x-ratelimit-reset-requests": "6m0s", "x-ratelimit-reset-tokens": "1s"}
        self.assertIsNone(self.s(429, openai_govdesi("rate_limit_exceeded"), basliklar).bekleme)

    def test_kota_kodlari(self):
        for kod in (
            "credit_balance_exhausted",
            "billing_not_active",
            "organization_spend_limit_exceeded",
            "project_spend_limit_exceeded",
            "api_key_spend_limit_exceeded",
            "organization_usage_limit_exceeded",
            "insufficient_quota",
        ):
            self.assertEqual(self.s(429, openai_govdesi(kod)).sinif, h.KOTA_BITTI, kod)

    def test_kota_turu_kod_bos_olsa_da_kotadir(self):
        self.assertEqual(self.s(429, openai_govdesi(None, "insufficient_quota")).sinif, h.KOTA_BITTI)

    def test_anahtar_izin_model(self):
        self.assertEqual(self.s(401, openai_govdesi(None, None, "Incorrect API key provided")).sinif, h.ANAHTAR_GECERSIZ)
        self.assertEqual(self.s(403, openai_govdesi(None, None, "Country, region, or territory not supported")).sinif, h.IZIN_YA_DA_MODEL)
        self.assertEqual(self.s(404, openai_govdesi("model_not_found")).sinif, h.IZIN_YA_DA_MODEL)

    def test_istek_hatalari(self):
        self.assertEqual(self.s(400, openai_govdesi("context_length_exceeded")).sinif, h.BAGLAM_UZUN)
        self.assertEqual(self.s(400, openai_govdesi("invalid_json_schema")).sinif, h.ISTEK_HATALI)
        self.assertEqual(self.s(400, openai_govdesi("unsupported_parameter")).sinif, h.ISTEK_HATALI)

    def test_asiri_yuk_ve_sunucu_hatasi(self):
        sonuc = self.s(503, openai_govdesi("server_is_overloaded", "service_unavailable_error"), {"retry-after-ms": "2500"})
        self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.ASIRI_YUK, 2.5))
        self.assertEqual(self.s(500, openai_govdesi()).sinif, h.SUNUCU_HATASI)

    def test_tekrar_istenmiyorsa_isaretlenir(self):
        self.assertTrue(self.s(429, openai_govdesi("rate_limit_exceeded"), {"x-should-retry": "false"}).saglayici_tekrar_istemiyor)


class Uyumlu(unittest.TestCase):
    def s(self, durum, govde, basliklar=None):
        return siniflandir(API_UYUMLU, durum, basliklar or {}, govde, SIMDI)

    def test_402_bakiye_bitmesidir(self):
        # OpenRouter, DeepSeek ve Cerebras biten bakiyeyi 402 ile bildirir.
        self.assertEqual(self.s(402, json.dumps({"error": {"code": 402, "message": "Insufficient credits"}})).sinif, h.KOTA_BITTI)
        self.assertEqual(self.s(402, "Insufficient Balance").sinif, h.KOTA_BITTI)

    def test_429_bekleme_basliklari(self):
        self.assertEqual(self.s(429, json.dumps({"error": {"message": "x", "type": "y"}}), {"retry-after": "7.5"}).bekleme, 7.5)
        self.assertEqual(self.s(429, "{}", {"retry-after-ms": "1200"}).bekleme, 1.2)

    def test_429_json_degilse_de_kisa_sinirdir(self):
        self.assertEqual(self.s(429, "Rate Limit Reached").sinif, h.KISA_SINIR)

    def test_429_bakiye_iletisi_kotadir(self):
        self.assertEqual(self.s(429, json.dumps({"error": {"message": "Insufficient Balance"}})).sinif, h.KOTA_BITTI)

    def test_sayi_olan_hata_kodu_sorun_cikarmaz(self):
        self.assertEqual(self.s(429, json.dumps({"error": {"code": 429, "message": "Rate limited"}})).sinif, h.KISA_SINIR)

    def test_azure_icerik_suzgeci(self):
        govde = json.dumps({"error": {"code": "content_filter", "param": "prompt", "status": 400, "message": "x"}})
        self.assertEqual(self.s(400, govde).sinif, h.ICERIK_ENGELLENDI)

    def test_yanlis_anahtar_400_ile_gelebilir(self):
        # xAI yanlış anahtarı 400 ile de bildirir.
        self.assertEqual(self.s(400, json.dumps({"error": "Incorrect API key provided: xa***."})).sinif, h.ANAHTAR_GECERSIZ)

    def test_durum_kodlari(self):
        beklenen = {
            401: h.ANAHTAR_GECERSIZ,
            403: h.IZIN_YA_DA_MODEL,
            404: h.IZIN_YA_DA_MODEL,
            408: h.ZAMAN_ASIMI,
            413: h.ISTEK_BUYUK,
            422: h.ISTEK_HATALI,
            498: h.ASIRI_YUK,
            500: h.SUNUCU_HATASI,
            502: h.ASIRI_YUK,
            503: h.ASIRI_YUK,
            504: h.ZAMAN_ASIMI,
        }
        for durum, sinif in beklenen.items():
            self.assertEqual(self.s(durum, "").sinif, sinif, durum)


class Gemini(unittest.TestCase):
    def s(self, durum, govde, basliklar=None):
        return siniflandir(API_GEMINI, durum, basliklar or {}, govde, SIMDI)

    def test_dakikalik_sinir_kisa_sinirdir(self):
        for kod in ("rate_limit_exceeded", "too_many_requests"):
            sonuc = self.s(429, gemini_govdesi(kod))
            self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, None), kod)

    def test_gunluk_kota_ertesi_gun_yenilenir(self):
        # Belge: günlük kota Pasifik saatiyle gece yarısı yenilenir. Güvenli an 08.00 (UTC) olur.
        sonuc = self.s(429, gemini_govdesi("quota_exceeded"))
        self.assertEqual((sonuc.sinif, sonuc.sifirlanma), (h.KOTA_BITTI, YARIN_SEKIZ))

    def test_biten_on_odeme_kotadir(self):
        sonuc = self.s(402, gemini_govdesi("payment_required"))
        self.assertEqual((sonuc.sinif, sonuc.sifirlanma), (h.KOTA_BITTI, None))

    def test_gecersiz_anahtar_uc_bicimde_gelir(self):
        self.assertEqual(self.s(401, gemini_govdesi("authentication")).sinif, h.ANAHTAR_GECERSIZ)
        eski = json.dumps(
            {
                "error": {
                    "code": 400,
                    "message": "API key not valid. Please pass a valid API key.",
                    "status": "INVALID_ARGUMENT",
                    "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "API_KEY_INVALID"}],
                }
            }
        )
        self.assertEqual(self.s(400, eski).sinif, h.ANAHTAR_GECERSIZ)
        sizan = gemini_govdesi("permission_denied", "Your API key was reported as leaked. Please use another API key.")
        self.assertEqual(self.s(403, sizan).sinif, h.ANAHTAR_GECERSIZ)

    def test_izin_ve_model(self):
        self.assertEqual(self.s(403, gemini_govdesi("permission_denied", "Your project has been denied access")).sinif, h.IZIN_YA_DA_MODEL)
        self.assertEqual(self.s(404, gemini_govdesi("model_not_found")).sinif, h.IZIN_YA_DA_MODEL)
        self.assertEqual(self.s(400, gemini_govdesi("failed_precondition")).sinif, h.IZIN_YA_DA_MODEL)

    def test_guvenlik_engeli(self):
        for kod in ("safety", "recitation", "language", "prohibited_content", "spii", "blocklist", "content_blocked", "jailbreak"):
            self.assertEqual(self.s(400, gemini_govdesi(kod)).sinif, h.ICERIK_ENGELLENDI, kod)

    def test_hatali_istek(self):
        self.assertEqual(self.s(400, gemini_govdesi("invalid_request")).sinif, h.ISTEK_HATALI)
        self.assertEqual(self.s(400, gemini_govdesi("parameter_unknown")).sinif, h.ISTEK_HATALI)

    def test_sunucu_tarafi(self):
        self.assertEqual(self.s(500, gemini_govdesi("api_error")).sinif, h.SUNUCU_HATASI)
        self.assertEqual(self.s(503, gemini_govdesi("service_unavailable")).sinif, h.ASIRI_YUK)
        self.assertEqual(self.s(504, gemini_govdesi("deadline_exceeded")).sinif, h.ZAMAN_ASIMI)

    def test_eski_govde_bicimindeki_429_kisa_sinirdir(self):
        eski = json.dumps({"error": {"code": 429, "message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}})
        self.assertEqual(self.s(429, eski).sinif, h.KISA_SINIR)

    def test_eski_govdede_bekleme_bilgisi_varsa_okunur(self):
        eski = json.dumps(
            {
                "error": {
                    "code": 429,
                    "status": "RESOURCE_EXHAUSTED",
                    "details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "34s"}],
                }
            }
        )
        self.assertEqual(self.s(429, eski).bekleme, 34.0)


class Genel(unittest.TestCase):
    def test_taninmayan_api_hata_verir(self):
        with self.assertRaises(ValueError):
            siniflandir("bilinmeyen", 500, {}, "", SIMDI)

    def test_her_sonuc_bilinen_bir_siniftir(self):
        for api in (API_ANTHROPIC, API_OPENAI, API_GEMINI, API_UYUMLU):
            for durum in (400, 401, 402, 403, 404, 408, 409, 413, 422, 429, 500, 502, 503, 504, 529):
                self.assertIn(siniflandir(api, durum, {}, "bozuk {", SIMDI).sinif, h.BUTUN_SINIFLAR, (api, durum))

    def test_bekleme_okuma_bozuk_degerde_bos_doner(self):
        self.assertIsNone(bekleme_oku({"retry-after": "yakinda"}, SIMDI))
        self.assertIsNone(bekleme_oku({"retry-after-ms": "-5"}, SIMDI))
        self.assertIsNone(bekleme_oku({}, SIMDI))


class InceIncelemeBulgulari(unittest.TestCase):
    """Bağımsız incelemenin bulduğu durumlar: iyi bir anahtar yanlışlıkla kapatılmamalıdır."""

    def test_bekleme_bildiren_429_iletisinde_odeme_sozu_gecse_de_kisa_sinirdir(self):
        # Bazı sağlayıcılar dakikalık sınır iletisinin sonuna ödeme sayfasının bağlantısını yazar.
        ileti = "Rate limit reached for model in organization. Upgrade your tier at https://console.ornek.test/settings/billing"
        govde = json.dumps({"error": {"message": ileti, "type": "tokens", "code": "rate_limit_exceeded"}})
        for api in (API_UYUMLU, API_OPENAI):
            sonuc = siniflandir(api, 429, {"retry-after": "9"}, govde, SIMDI)
            self.assertEqual((sonuc.sinif, sonuc.bekleme), (h.KISA_SINIR, 9.0), api)
            self.assertEqual(siniflandir(api, 429, {}, govde, SIMDI).sinif, h.KISA_SINIR, api)

    def test_json_olmayan_429_govdesindeki_sozler_kota_sayilmaz(self):
        self.assertEqual(siniflandir(API_UYUMLU, 429, {}, "Too many requests. See billing page.", SIMDI).sinif, h.KISA_SINIR)

    def test_govdede_geri_yazilan_musteri_metni_anahtari_gecersiz_saymaz(self):
        # Uyumlu bir sunucu hatalı istekte girdiyi geri yazdı. Müşterinin metni "invalid api key" sözünü taşıyor.
        govde = json.dumps({"error": {"message": "Unsupported parameter", "type": "invalid_request_error"}, "input": "my invalid api key note"})
        self.assertEqual(siniflandir(API_UYUMLU, 400, {}, govde, SIMDI).sinif, h.ISTEK_HATALI)
        self.assertEqual(siniflandir(API_UYUMLU, 400, {}, "Bad request: the invalid api key text was echoed", SIMDI).sinif, h.ISTEK_HATALI)

    def test_yonlendirme_yaniti_yanlis_adres_demektir_ve_siradaki_saglayici_denenir(self):
        for api in (API_ANTHROPIC, API_OPENAI, API_GEMINI, API_UYUMLU):
            self.assertEqual(siniflandir(api, 302, {"location": "https://baska.ornek.test"}, "", SIMDI).sinif, h.IZIN_YA_DA_MODEL, api)

    def test_kendi_koydugunuz_aylik_sinir_ay_basinda_yeniden_denenir(self):
        govde = anthropic_govdesi("invalid_request_error", "You have reached your specified API usage limits.")
        self.assertEqual(siniflandir(API_ANTHROPIC, 400, {}, govde, SIMDI).sifirlanma, SUBAT_BASI)


if __name__ == "__main__":
    unittest.main()
