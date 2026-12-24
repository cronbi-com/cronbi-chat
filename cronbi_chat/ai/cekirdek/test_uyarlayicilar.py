"""Dört konuşma biçiminin istek ve yanıt eşlemesi. Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_uyarlayicilar`

Beklenen gövdeler sağlayıcıların resmî belgelerindeki örneklerden gelir.
Kaynaklar `docs/yapay-zeka/ARASTIRMA.md` dosyasındadır.
"""

from __future__ import annotations

import json
import unittest

from . import api_anthropic, api_gemini, api_openai, api_uyumlu, hatalar, saglayicilar, uyarlayici
from .sinama import SahteTasiyici, ag_kilidini_kur, yanit
from .tasima import TasimaHatasi
from .turler import (
    BITIS_ARAC,
    BITIS_KESILDI,
    BITIS_REDDEDILDI,
    BITIS_TAMAM,
    ROL_ARAC,
    ROL_KULLANICI,
    Arac,
    AracCagrisi,
    AracSonucu,
    Ek,
    Istek,
    Mesaj,
)

ag_kilidini_kur()

KEY = "sk-test-GIZLI-0123456789abcdef"
HAVA = Arac(
    ad="hava_durumu",
    aciklama="Bir şehrin hava durumunu verir.",
    sema={"type": "object", "properties": {"sehir": {"type": "string"}}, "required": ["sehir"], "additionalProperties": False},
)
YAPI = {"type": "object", "properties": {"ozet": {"type": "string"}}, "required": ["ozet"], "additionalProperties": False}
SORU = Istek(mesajlar=(Mesaj(ROL_KULLANICI, "Merhaba"),), sistem="Kısa yazın.", en_cok_belirtec=300)
YASAK_ALANLAR = ("temperature", "top_p", "top_k")


def ayar(kod: str):
    return saglayicilar.varsayilan_ayar(kod)


def arac_turu(onceki_yanit) -> Istek:
    """Araç çağrısı içeren cevaptan sonraki isteği kurar: asistan turu ve araç sonucu eklenir."""
    cagri = onceki_yanit.arac_cagrilari[0]
    return Istek(
        mesajlar=(
            Mesaj(ROL_KULLANICI, "Ankara'da hava nasıl?"),
            onceki_yanit.asistan_mesaji(),
            Mesaj(ROL_ARAC, arac_sonuclari=(AracSonucu(cagri.kimlik, cagri.ad, '{"derece": 4}'),)),
        ),
        araclar=(HAVA,),
    )


def yabanci_tur() -> Istek:
    """Asistan turu başka sağlayıcıdan geldi: ham çıktı yok, yalnız ortak alanlar var."""
    return Istek(
        mesajlar=(
            Mesaj(ROL_KULLANICI, "Ankara'da hava nasıl?"),
            Mesaj("asistan", "Bakıyorum.", arac_cagrilari=(AracCagrisi("cagri_1", "hava_durumu", {"sehir": "Ankara"}),), ham={"api": "baska", "icerik": []}),
            Mesaj(ROL_ARAC, arac_sonuclari=(AracSonucu("cagri_1", "hava_durumu", '{"derece": 4}', hata=True),)),
        ),
        araclar=(HAVA,),
    )


class Anthropic(unittest.TestCase):
    def test_duz_istek(self):
        adres, secret_basliklar, govde = api_anthropic.istek_kur(ayar("anthropic"), "claude-sonnet-5-6", SORU, KEY)
        self.assertEqual(adres, "https://api.anthropic.com/v1/messages")
        self.assertEqual(secret_basliklar["x-api-key"], KEY)
        self.assertEqual(secret_basliklar["anthropic-version"], "2026-10-21")
        self.assertEqual(secret_basliklar["content-type"], "application/json")
        self.assertEqual(
            govde,
            {
                "model": "claude-sonnet-5-6",
                "max_tokens": 3300,
                "system": "Kısa yazın.",
                "messages": [{"role": "user", "content": [{"type": "text", "text": "Merhaba"}]}],
                # Otomatik önbellek: sabit ön ek (araçlar, sistem metni, önceki turlar) ikinci istekte ucuz okunur.
                "cache_control": {"type": "ephemeral"},
                "output_config": {"effort": "low"},
            },
        )
        kapali = Istek(mesajlar=SORU.mesajlar, onbellek=False)
        self.assertNotIn("cache_control", api_anthropic.istek_kur(ayar("anthropic"), "claude-sonnet-5-6", kapali, KEY)[2])
        # 2026-10-21 sürümünde örnekleme alanları 400 döndürür. Düşünme alanı da gönderilmez.
        for alan in (*YASAK_ALANLAR, "thinking", "tool_choice"):
            self.assertNotIn(alan, govde)

    def test_dusunme_payi_gorunen_cevabin_sinirini_yemez(self):
        """Güncel modeller önce düşünür ve düşünme çıktı sınırına sayılır. Payı olmayan kısa istek cevap yazmadan kesiliyordu."""
        istek = Istek(mesajlar=SORU.mesajlar, en_cok_belirtec=300, dusunme_payi=2000, caba="medium")
        _, _, govde = api_anthropic.istek_kur(ayar("anthropic"), "claude-haiku-5-5", istek, KEY)
        self.assertEqual((govde["max_tokens"], govde["output_config"]), (2300, {"effort": "medium"}))

    def test_eski_modele_caba_alani_gitmez(self):
        for model in ("claude-haiku-4-5", "claude-sonnet-4-5", "claude-opus-4-1", "claude-3-7-sonnet-latest"):
            self.assertNotIn("output_config", api_anthropic.istek_kur(ayar("anthropic"), model, SORU, KEY)[2], model)
        for model in ("claude-opus-4-6", "claude-sonnet-4-6", "claude-opus-5-6"):
            self.assertEqual(api_anthropic.istek_kur(ayar("anthropic"), model, SORU, KEY)[2]["output_config"], {"effort": "low"}, model)

    def test_arac_yapi_ve_kullanici_izi(self):
        istek = Istek(mesajlar=SORU.mesajlar, araclar=(HAVA,), yapi=YAPI, kullanici_izi="iz-1")
        _, _, govde = api_anthropic.istek_kur(ayar("anthropic"), "claude-haiku-5-5", istek, KEY)
        self.assertEqual(govde["tools"], [{"name": "hava_durumu", "description": HAVA.aciklama, "input_schema": HAVA.sema}])
        self.assertEqual(govde["output_config"], {"effort": "low", "format": {"type": "json_schema", "schema": YAPI}})
        self.assertEqual(govde["metadata"], {"user_id": "iz-1"})
        self.assertNotIn("system", govde)

    def test_duz_cevap_ve_kullanim(self):
        cevap = api_anthropic.yanit_coz(
            {
                "id": "msg_1",
                "content": [{"type": "thinking", "thinking": "", "signature": "imza"}, {"type": "text", "text": "Merhaba!"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 10, "output_tokens": 5, "cache_creation_input_tokens": 3, "cache_read_input_tokens": 7},
            },
            SORU,
        )
        self.assertEqual((cevap.metin, cevap.bitis, cevap.arac_cagrilari), ("Merhaba!", BITIS_TAMAM, ()))
        # Toplam girdi üç alanın toplamıdır.
        self.assertEqual((cevap.kullanim.girdi, cevap.kullanim.cikti, cevap.kullanim.onbellek_okuma, cevap.kullanim.onbellek_yazma), (20, 5, 7, 3))

    def test_arac_cagrisi_ve_ham_icerigin_degismeden_geri_gitmesi(self):
        icerik = [
            {"type": "thinking", "thinking": "", "signature": "imza-1"},
            {"type": "redacted_thinking", "data": "kapali"},
            {"type": "text", "text": "Bakıyorum."},
            {"type": "tool_use", "id": "toolu_1", "name": "hava_durumu", "input": {"sehir": "Ankara"}},
        ]
        cevap = api_anthropic.yanit_coz({"content": icerik, "stop_reason": "tool_use", "usage": {"input_tokens": 1, "output_tokens": 1}}, SORU)
        self.assertEqual(cevap.bitis, BITIS_ARAC)
        self.assertEqual(cevap.arac_cagrilari, (AracCagrisi("toolu_1", "hava_durumu", {"sehir": "Ankara"}),))
        _, _, govde = api_anthropic.istek_kur(ayar("anthropic"), "claude-sonnet-5-6", arac_turu(cevap), KEY)
        # Düşünme blokları imzalarıyla, sırası bozulmadan geri gider. Kapalı düşünme bloğu da düşmez.
        self.assertEqual(govde["messages"][1], {"role": "assistant", "content": icerik})
        self.assertEqual(
            govde["messages"][2],
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": '{"derece": 4}'}]},
        )

    def test_baska_saglayicidan_gelen_tur_ortak_alanlardan_kurulur(self):
        _, _, govde = api_anthropic.istek_kur(ayar("anthropic"), "claude-sonnet-5-6", yabanci_tur(), KEY)
        self.assertEqual(
            govde["messages"][1],
            {
                "role": "assistant",
                "content": [
                    {"type": "text", "text": "Bakıyorum."},
                    {"type": "tool_use", "id": "cagri_1", "name": "hava_durumu", "input": {"sehir": "Ankara"}},
                ],
            },
        )
        self.assertEqual(govde["messages"][2]["content"][0], {"type": "tool_result", "tool_use_id": "cagri_1", "content": '{"derece": 4}', "is_error": True})

    def test_bitis_nedenleri(self):
        beklenen = {
            "end_turn": BITIS_TAMAM,
            "stop_sequence": BITIS_TAMAM,
            "max_tokens": BITIS_KESILDI,
            "model_context_window_exceeded": BITIS_KESILDI,
            "pause_turn": BITIS_KESILDI,
            "refusal": BITIS_REDDEDILDI,
        }
        for neden, bitis in beklenen.items():
            cevap = api_anthropic.yanit_coz({"content": [{"type": "text", "text": "a"}], "stop_reason": neden, "usage": {}}, SORU)
            self.assertEqual(cevap.bitis, bitis, neden)

    def test_yapili_cikti_yalniz_tamamlanan_cevapta_cozulur(self):
        istek = Istek(mesajlar=SORU.mesajlar, yapi=YAPI)
        tamam = api_anthropic.yanit_coz({"content": [{"type": "text", "text": '{"ozet": "kısa"}'}], "stop_reason": "end_turn", "usage": {}}, istek)
        self.assertEqual(tamam.yapi, {"ozet": "kısa"})
        kesik = api_anthropic.yanit_coz({"content": [{"type": "text", "text": '{"ozet": "kı'}], "stop_reason": "max_tokens", "usage": {}}, istek)
        self.assertIsNone(kesik.yapi)
        with self.assertRaises(hatalar.SaglayiciHatasi) as bozuk:
            api_anthropic.yanit_coz({"content": [{"type": "text", "text": "JSON değil"}], "stop_reason": "end_turn", "usage": {}}, istek)
        self.assertEqual(bozuk.exception.sinif, hatalar.YANIT_BOZUK)
        with self.assertRaises(hatalar.SaglayiciHatasi) as sema:
            api_anthropic.yanit_coz({"content": [], "stop_reason": "schema_enforcement_failed", "usage": {}}, istek)
        self.assertEqual(sema.exception.sinif, hatalar.YANIT_BOZUK)


class OpenAI(unittest.TestCase):
    def test_duz_istek(self):
        adres, secret_basliklar, govde = api_openai.istek_kur(ayar("openai"), "gpt-6.2-sol", SORU, KEY)
        self.assertEqual(adres, "https://api.openai.com/v1/responses")
        self.assertEqual(secret_basliklar["Authorization"], f"Bearer {KEY}")
        self.assertEqual(
            govde,
            {
                "model": "gpt-6.2-sol",
                # GPT-6.2 ve sonrası `instructions` alanını önbelleğe almaz. Sistem metni ilk `developer` mesajıdır.
                "input": [{"role": "developer", "content": "Kısa yazın."}, {"role": "user", "content": "Merhaba"}],
                "max_output_tokens": 3300,
                # Sağlayıcı konuşmayı saklamaz.
                "store": False,
            },
        )
        for alan in YASAK_ALANLAR:
            self.assertNotIn(alan, govde)

    def test_cikti_siniri_on_altidan_kucuk_olamaz(self):
        istek = Istek(mesajlar=SORU.mesajlar, en_cok_belirtec=4, dusunme_payi=0)
        self.assertEqual(api_openai.istek_kur(ayar("openai"), "gpt-6-luna", istek, KEY)[2]["max_output_tokens"], 16)

    def test_arac_ve_yapi(self):
        istek = Istek(mesajlar=SORU.mesajlar, araclar=(HAVA,), yapi=YAPI, yapi_adi="ozet")
        _, _, govde = api_openai.istek_kur(ayar("openai"), "gpt-6.2-sol", istek, KEY)
        self.assertEqual(govde["tools"], [{"type": "function", "name": "hava_durumu", "description": HAVA.aciklama, "parameters": HAVA.sema}])
        self.assertEqual(govde["text"], {"format": {"type": "json_schema", "name": "ozet", "strict": True, "schema": YAPI}})

    def test_duz_cevap(self):
        cevap = api_openai.yanit_coz(
            {
                "id": "resp_1",
                "status": "completed",
                "output": [
                    {"type": "reasoning", "id": "rs_1", "encrypted_content": "sifreli"},
                    {"type": "message", "id": "msg_1", "role": "assistant", "content": [{"type": "output_text", "text": "Merhaba!"}]},
                ],
                "usage": {"input_tokens": 12, "output_tokens": 6, "input_tokens_details": {"cached_tokens": 4}},
            },
            SORU,
        )
        self.assertEqual((cevap.metin, cevap.bitis), ("Merhaba!", BITIS_TAMAM))
        self.assertEqual((cevap.kullanim.girdi, cevap.kullanim.cikti, cevap.kullanim.onbellek_okuma), (12, 6, 4))
        yazan = api_openai.yanit_coz({"status": "completed", "output": [], "usage": {"input_tokens": 9, "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 7}}}, SORU)
        self.assertEqual(yazan.kullanim.onbellek_yazma, 7)

    def test_arac_cagrisi_ve_cikti_ogelerinin_degismeden_geri_gitmesi(self):
        cikti = [
            {"type": "reasoning", "id": "rs_1", "encrypted_content": "sifreli"},
            {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "hava_durumu", "arguments": '{"sehir": "Ankara"}'},
        ]
        cevap = api_openai.yanit_coz({"status": "completed", "output": cikti, "usage": {}}, SORU)
        self.assertEqual(cevap.bitis, BITIS_ARAC)
        self.assertEqual(cevap.arac_cagrilari, (AracCagrisi("call_1", "hava_durumu", {"sehir": "Ankara"}),))
        _, _, govde = api_openai.istek_kur(ayar("openai"), "gpt-6.2-sol", arac_turu(cevap), KEY)
        # Akıl yürütme öğesi araç çağrısıyla birlikte, sırası bozulmadan geri gider.
        self.assertEqual(
            govde["input"],
            [
                {"role": "user", "content": "Ankara'da hava nasıl?"},
                *cikti,
                {"type": "function_call_output", "call_id": "call_1", "output": '{"derece": 4}'},
            ],
        )

    def test_baska_saglayicidan_gelen_tur(self):
        _, _, govde = api_openai.istek_kur(ayar("openai"), "gpt-6.2-sol", yabanci_tur(), KEY)
        self.assertEqual(
            govde["input"][1:],
            [
                {"role": "assistant", "content": "Bakıyorum."},
                {"type": "function_call", "call_id": "cagri_1", "name": "hava_durumu", "arguments": '{"sehir": "Ankara"}'},
                {"type": "function_call_output", "call_id": "cagri_1", "output": '{"derece": 4}'},
            ],
        )

    def test_kesilen_ve_reddedilen_cevap(self):
        kesik = api_openai.yanit_coz({"status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}, "output": [], "usage": {}}, SORU)
        self.assertEqual(kesik.bitis, BITIS_KESILDI)
        suzgec = api_openai.yanit_coz({"status": "incomplete", "incomplete_details": {"reason": "content_filter"}, "output": [], "usage": {}}, SORU)
        self.assertEqual(suzgec.bitis, BITIS_REDDEDILDI)
        ret = api_openai.yanit_coz(
            {"status": "completed", "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "Yanıtlayamam."}]}], "usage": {}}, SORU
        )
        self.assertEqual(ret.bitis, BITIS_REDDEDILDI)

    def test_basarisiz_durum_hata_sinifina_cevrilir(self):
        beklenen = {"server_error": hatalar.SUNUCU_HATASI, "rate_limit_exceeded": hatalar.KISA_SINIR, "baska": hatalar.SUNUCU_HATASI}
        for kod, sinif in beklenen.items():
            with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
                api_openai.yanit_coz({"status": "failed", "error": {"code": kod, "message": "x"}, "output": []}, SORU)
            self.assertEqual(hata.exception.sinif, sinif, kod)

    def test_yapili_cikti(self):
        istek = Istek(mesajlar=SORU.mesajlar, yapi=YAPI)
        govde = {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": '{"ozet": "kısa"}'}]}], "usage": {}}
        self.assertEqual(api_openai.yanit_coz(govde, istek).yapi, {"ozet": "kısa"})


class Uyumlu(unittest.TestCase):
    def test_duz_istek(self):
        adres, secret_basliklar, govde = api_uyumlu.istek_kur(ayar("mistral"), "mistral-ornek", SORU, KEY)
        self.assertEqual(adres, "https://api.mistral.ai/v1/chat/completions")
        self.assertEqual(secret_basliklar["Authorization"], f"Bearer {KEY}")
        self.assertEqual(
            govde,
            {
                "model": "mistral-ornek",
                "messages": [{"role": "system", "content": "Kısa yazın."}, {"role": "user", "content": "Merhaba"}],
                "max_tokens": 3300,
            },
        )

    def test_saglayici_secenekleri(self):
        azure = saglayicilar.varsayilan_ayar("azure")
        azure = type(azure)(**{**azure.__dict__, "taban_adres": "https://kaynak.openai.azure.com/openai/v1/"})
        adres, secret_basliklar, govde = api_uyumlu.istek_kur(azure, "dagitim-1", SORU, KEY)
        self.assertEqual(adres, "https://kaynak.openai.azure.com/openai/v1/chat/completions")
        self.assertEqual(secret_basliklar["api-key"], KEY)
        self.assertNotIn("Authorization", secret_basliklar)
        self.assertEqual(govde["max_completion_tokens"], 3300)
        self.assertNotIn("max_tokens", govde)

    def test_arac_ve_yapi_bicimleri(self):
        istek = Istek(mesajlar=SORU.mesajlar, araclar=(HAVA,), yapi=YAPI, yapi_adi="ozet")
        _, _, govde = api_uyumlu.istek_kur(ayar("openrouter"), "m", istek, KEY)
        self.assertEqual(
            govde["tools"], [{"type": "function", "function": {"name": "hava_durumu", "description": HAVA.aciklama, "parameters": HAVA.sema}}]
        )
        self.assertEqual(govde["response_format"], {"type": "json_schema", "json_schema": {"name": "ozet", "strict": True, "schema": YAPI}})
        _, _, nesne = api_uyumlu.istek_kur(ayar("deepseek"), "m", istek, KEY)
        self.assertEqual(nesne["response_format"], {"type": "json_object"})

    def test_cevap_arac_cagrisi_ve_geri_gonderim(self):
        ileti = {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "hava_durumu", "arguments": '{"sehir": "Ankara"}'}}],
        }
        cevap = api_uyumlu.yanit_coz(
            {"choices": [{"message": ileti, "finish_reason": "tool_calls"}], "usage": {"prompt_tokens": 9, "completion_tokens": 3}}, SORU
        )
        self.assertEqual((cevap.bitis, cevap.kullanim.girdi, cevap.kullanim.cikti), (BITIS_ARAC, 9, 3))
        self.assertEqual(cevap.arac_cagrilari, (AracCagrisi("call_1", "hava_durumu", {"sehir": "Ankara"}),))
        _, _, govde = api_uyumlu.istek_kur(ayar("groq"), "m", arac_turu(cevap), KEY)
        self.assertEqual(govde["messages"][1], ileti)
        self.assertEqual(govde["messages"][2], {"role": "tool", "tool_call_id": "call_1", "content": '{"derece": 4}'})

    def test_bitis_nedenleri(self):
        beklenen = {"stop": BITIS_TAMAM, "length": BITIS_KESILDI, "content_filter": BITIS_REDDEDILDI}
        for neden, bitis in beklenen.items():
            cevap = api_uyumlu.yanit_coz({"choices": [{"message": {"role": "assistant", "content": "a"}, "finish_reason": neden}], "usage": {}}, SORU)
            self.assertEqual(cevap.bitis, bitis, neden)
        ret = api_uyumlu.yanit_coz(
            {"choices": [{"message": {"role": "assistant", "content": None, "refusal": "Yanıtlayamam."}, "finish_reason": "stop"}], "usage": {}}, SORU
        )
        self.assertEqual(ret.bitis, BITIS_REDDEDILDI)

    def test_govde_icindeki_hata_sinifa_cevrilir(self):
        # OpenRouter akışın ortasındaki hatayı 200 yanıtının içinde bildirir.
        with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
            api_uyumlu.yanit_coz({"choices": [{"error": {"code": 502, "message": "x"}, "finish_reason": "error"}]}, SORU)
        self.assertEqual(hata.exception.sinif, hatalar.ASIRI_YUK)


class Gemini(unittest.TestCase):
    def test_duz_istek(self):
        adres, secret_basliklar, govde = api_gemini.istek_kur(ayar("gemini"), "gemini-helium", SORU, KEY)
        self.assertEqual(adres, "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(secret_basliklar["x-goog-api-key"], KEY)
        # Anahtar adrese yazılmaz.
        self.assertNotIn(KEY, adres)
        self.assertEqual(
            govde,
            {
                "model": "gemini-helium",
                "store": False,
                "system_instruction": "Kısa yazın.",
                "input": [{"type": "user_input", "content": "Merhaba"}],
                "generation_config": {"max_output_tokens": 3300},
            },
        )

    def test_arac_ve_yapi(self):
        istek = Istek(mesajlar=SORU.mesajlar, araclar=(HAVA,), yapi=YAPI)
        _, _, govde = api_gemini.istek_kur(ayar("gemini"), "gemini-helium", istek, KEY)
        self.assertEqual(govde["tools"], [{"type": "function", "name": "hava_durumu", "description": HAVA.aciklama, "parameters": HAVA.sema}])
        self.assertEqual(govde["response_format"], {"type": "text", "mime_type": "application/json", "schema": YAPI})

    def test_duz_cevap(self):
        cevap = api_gemini.yanit_coz(
            {
                "id": "v1_x",
                "status": "completed",
                "steps": [
                    {"type": "thought", "signature": "imza"},
                    {"type": "model_output", "content": [{"type": "text", "text": "Mer"}, {"type": "text", "text": "haba!"}]},
                ],
                "usage": {"total_input_tokens": 7, "total_output_tokens": 20, "total_thought_tokens": 22, "total_cached_tokens": 2},
            },
            SORU,
        )
        self.assertEqual((cevap.metin, cevap.bitis), ("Merhaba!", BITIS_TAMAM))
        # Düşünme belirteçleri de çıktı olarak ücretlenir.
        self.assertEqual((cevap.kullanim.girdi, cevap.kullanim.cikti, cevap.kullanim.onbellek_okuma), (7, 42, 2))

    def test_arac_cagrisi_ve_adimlarin_degismeden_geri_gitmesi(self):
        adimlar = [
            {"type": "thought", "signature": "imza-1"},
            {"type": "function_call", "id": "call_9", "name": "hava_durumu", "arguments": {"sehir": "Ankara"}},
        ]
        cevap = api_gemini.yanit_coz({"status": "requires_action", "steps": adimlar, "usage": {}}, SORU)
        self.assertEqual(cevap.bitis, BITIS_ARAC)
        self.assertEqual(cevap.arac_cagrilari, (AracCagrisi("call_9", "hava_durumu", {"sehir": "Ankara"}),))
        _, _, govde = api_gemini.istek_kur(ayar("gemini"), "gemini-helium", arac_turu(cevap), KEY)
        self.assertEqual(
            govde["input"],
            [
                {"type": "user_input", "content": "Ankara'da hava nasıl?"},
                *adimlar,
                {"type": "function_result", "name": "hava_durumu", "call_id": "call_9", "result": '{"derece": 4}'},
            ],
        )

    def test_baska_saglayicidan_gelen_tur(self):
        _, _, govde = api_gemini.istek_kur(ayar("gemini"), "gemini-helium", yabanci_tur(), KEY)
        self.assertEqual(
            govde["input"][1:],
            [
                {"type": "model_output", "content": [{"type": "text", "text": "Bakıyorum."}]},
                {"type": "function_call", "id": "cagri_1", "name": "hava_durumu", "arguments": {"sehir": "Ankara"}},
                {"type": "function_result", "name": "hava_durumu", "call_id": "cagri_1", "result": '{"derece": 4}', "is_error": True},
            ],
        )

    def test_kesilen_cevap_ve_basarisiz_durum(self):
        kesik = api_gemini.yanit_coz({"status": "incomplete", "steps": [{"type": "model_output", "content": [{"type": "text", "text": "ya"}]}], "usage": {}}, SORU)
        self.assertEqual((kesik.metin, kesik.bitis), ("ya", BITIS_KESILDI))
        with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
            api_gemini.yanit_coz({"status": "failed", "errors": [{"code": "safety", "message": "x"}], "steps": []}, SORU)
        self.assertEqual(hata.exception.sinif, hatalar.ICERIK_ENGELLENDI)

    def test_yapili_cikti(self):
        istek = Istek(mesajlar=SORU.mesajlar, yapi=YAPI)
        govde = {"status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": '{"ozet": "kısa"}'}]}], "usage": {}}
        self.assertEqual(api_gemini.yanit_coz(govde, istek).yapi, {"ozet": "kısa"})


class Ekler(unittest.TestCase):
    """Taranmış sayfalar modele belge ya da görsel olarak gider. Biçimler sağlayıcıların belgelerinden alındı."""

    PDF = Ek(tur="pdf", mime="application/pdf", veri=b"%PDF-1.4 ornek", ad="sayfalar-1-3.pdf")
    GORSEL = Ek(tur="gorsel", mime="image/jpeg", veri=b"\xff\xd8ornek")
    B64_PDF = "JVBERi0xLjQgb3JuZWs="
    B64_GORSEL = "/9hvcm5law=="

    def istek(self):
        return Istek(mesajlar=(Mesaj(ROL_KULLANICI, "Bu sayfaları okuyun.", ekler=(self.PDF, self.GORSEL)),))

    def test_anthropic_belge_ve_gorsel_bloklari_metinden_once_gelir(self):
        _, _, govde = api_anthropic.istek_kur(ayar("anthropic"), "m", self.istek(), KEY)
        self.assertEqual(
            govde["messages"][0]["content"],
            [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": self.B64_PDF}},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": self.B64_GORSEL}},
                {"type": "text", "text": "Bu sayfaları okuyun."},
            ],
        )

    def test_openai_girdi_dosyasi_ve_girdi_gorseli(self):
        _, _, govde = api_openai.istek_kur(ayar("openai"), "m", self.istek(), KEY)
        self.assertEqual(
            govde["input"][0],
            {
                "role": "user",
                "content": [
                    {"type": "input_file", "filename": "sayfalar-1-3.pdf", "file_data": f"data:application/pdf;base64,{self.B64_PDF}"},
                    {"type": "input_image", "image_url": f"data:image/jpeg;base64,{self.B64_GORSEL}"},
                    {"type": "input_text", "text": "Bu sayfaları okuyun."},
                ],
            },
        )

    def test_gemini_belge_ve_gorsel_ogeleri(self):
        _, _, govde = api_gemini.istek_kur(ayar("gemini"), "m", self.istek(), KEY)
        self.assertEqual(
            govde["input"][0],
            {
                "type": "user_input",
                "content": [
                    {"type": "document", "data": self.B64_PDF, "mime_type": "application/pdf"},
                    {"type": "image", "data": self.B64_GORSEL, "mime_type": "image/jpeg"},
                    {"type": "text", "text": "Bu sayfaları okuyun."},
                ],
            },
        )

    def test_uyumlu_bicim_eki_desteklemez_ve_istek_gitmez(self):
        self.assertTrue(all(uyarlayici.ek_destekler(api) for api in ("anthropic_messages", "responses", "gemini")))
        self.assertFalse(uyarlayici.ek_destekler("chat_completions"))
        tasiyici = SahteTasiyici()
        with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
            uyarlayici.cagir(ayar("groq"), "m", self.istek(), KEY, tasiyici, 0.0)
        self.assertEqual((hata.exception.sinif, tasiyici.cagrilar), (hatalar.ISTEK_HATALI, []))


class Cagir(unittest.TestCase):
    """`uyarlayici.cagir`: taşıma, hata sınıflandırma ve yanıt çözme birlikte."""

    def test_basarili_cagri_saglayiciyi_modeli_ve_istek_kimligini_yazar(self):
        tasiyici = SahteTasiyici(
            yanit(200, {"content": [{"type": "text", "text": "Merhaba!"}], "stop_reason": "end_turn", "usage": {"input_tokens": 2, "output_tokens": 1}}, {"Request-Id": "req_7"})
        )
        cevap = uyarlayici.cagir(ayar("anthropic"), "claude-haiku-5-5", SORU, KEY, tasiyici, 0.0)
        self.assertEqual((cevap.saglayici, cevap.model, cevap.istek_kimligi, cevap.metin), ("anthropic", "claude-haiku-5-5", "req_7", "Merhaba!"))
        self.assertTrue(cevap.canli)
        self.assertEqual(tasiyici.cagrilar[0]["sure"], SORU.sure_siniri)

    def test_hata_yaniti_sinifa_cevrilir(self):
        govde = {"type": "error", "error": {"type": "rate_limit_error", "message": "x"}, "request_id": "req_9"}
        tasiyici = SahteTasiyici(yanit(429, govde, {"retry-after": "8", "request-id": "req_9"}))
        with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
            uyarlayici.cagir(ayar("anthropic"), "claude-haiku-5-5", SORU, KEY, tasiyici, 0.0)
        self.assertEqual((hata.exception.sinif, hata.exception.siniflama.bekleme, hata.exception.durum_kodu, hata.exception.istek_kimligi), (hatalar.KISA_SINIR, 8.0, 429, "req_9"))

    def test_tasima_hatasi_sinifa_cevrilir(self):
        for tur in (hatalar.ZAMAN_ASIMI, hatalar.BAGLANTI):
            with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
                uyarlayici.cagir(ayar("openai"), "gpt-6-luna", SORU, KEY, SahteTasiyici(TasimaHatasi(tur)), 0.0)
            self.assertEqual(hata.exception.sinif, tur)

    def test_okunamayan_basarili_yanit_bozuk_sayilir(self):
        for govde in ("<html>", json.dumps([1, 2]), json.dumps({"beklenmeyen": True})):
            with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
                uyarlayici.cagir(ayar("openai"), "gpt-6-luna", SORU, KEY, SahteTasiyici(yanit(200, govde)), 0.0)
            self.assertEqual(hata.exception.sinif, hatalar.YANIT_BOZUK, govde)

    def test_https_olmayan_adrese_istek_gitmez(self):
        kotu = type(ayar("openai"))(kod="ozel", api="chat_completions", taban_adres="http://ic-sunucu.ornek/v1")
        tasiyici = SahteTasiyici()
        with self.assertRaises(hatalar.SaglayiciHatasi) as hata:
            uyarlayici.cagir(kotu, "m", SORU, KEY, tasiyici, 0.0)
        self.assertEqual(hata.exception.sinif, hatalar.ISTEK_HATALI)
        self.assertEqual(tasiyici.cagrilar, [])

    def test_dort_bicim_de_cagrilabilir(self):
        govdeler = {
            "anthropic": {"content": [{"type": "text", "text": "a"}], "stop_reason": "end_turn", "usage": {}},
            "openai": {"status": "completed", "output": [{"type": "message", "content": [{"type": "output_text", "text": "a"}]}], "usage": {}},
            "gemini": {"status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": "a"}]}], "usage": {}},
            "groq": {"choices": [{"message": {"role": "assistant", "content": "a"}, "finish_reason": "stop"}], "usage": {}},
        }
        for kod, govde in govdeler.items():
            cevap = uyarlayici.cagir(ayar(kod), "m", SORU, KEY, SahteTasiyici(yanit(200, govde)), 0.0)
            self.assertEqual((cevap.metin, cevap.saglayici), ("a", kod))


if __name__ == "__main__":
    unittest.main()
