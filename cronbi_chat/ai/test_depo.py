"""The shared AI core on a real Frappe 16 site, with a fake transport. Nothing leaves the machine."""

from unittest.mock import patch

import frappe

from cronbi_chat.ai import depo as depo_module
from cronbi_chat.ai import interface, pool
from cronbi_chat.ai.cekirdek import hatalar, havuz, uretim
from cronbi_chat.ai.cekirdek.sinama import GercekSaglayiciYasak, SahteTasiyici, ag_kilidi_kurulu, ag_kilidini_kur, yanit
from cronbi_chat.ai.cekirdek.turler import CagriBaglami, Istek, Mesaj
from cronbi_chat.ai.testing import AITestCase

ag_kilidini_kur()

KEY_FLOW = "test-anahtar-frappe-ekrani-0001"  # made-up values, used only here
KEY_EXTRA = "test-anahtar-yedek-0002"
KEY_MODEL = "test-anahtar-model-0004"
KEY_NEW = "test-anahtar-yeni-0005"
OK = {
	"id": "msg_test",
	"type": "message",
	"role": "assistant",
	"model": "claude-test",
	"content": [{"type": "text", "text": "Kısa özet."}],
	"stop_reason": "end_turn",
	"usage": {"input_tokens": 12, "output_tokens": 4},
}
LIMITED = {"type": "error", "error": {"type": "rate_limit_error", "message": "yavaş"}}
REQUEST = Istek(mesajlar=(Mesaj(rol="kullanici", metin="Özetle."),), sistem="Kısa yaz.")


def add_model(title: str, api_key: str | None = None, **more):
	"""A model record on Frappe's own screen. It may carry a key of its own."""
	fields = {"provider": "anthropic", "model_id": "claude-test", **more}
	return frappe.get_doc({"doctype": "Flow Model", "title": title, "api_key": api_key, **fields}).insert()


def ids(provider="anthropic") -> list:
	return [key.kimlik for key in depo_module.FrappeDepo().anahtarlar(provider)]


def context(user="destek1@ornek.test") -> CagriBaglami:
	return CagriBaglami(proje=None, kullanici=user, ozellik="test")


class TestFrappeDepo(AITestCase):
	def setUp(self):
		super().setUp()
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		depo_module.add_key("anthropic", "yedek", KEY_EXTRA, sort_order=1)
		self.depo = depo_module.FrappeDepo()

	def test_providers_come_from_frappe_own_provider_records(self):
		providers = self.depo.saglayicilar()
		self.assertEqual([p.kod for p in providers], ["anthropic"])
		self.assertEqual(providers[0].api, "anthropic_messages")
		self.assertTrue(providers[0].etkin)

	def test_frappe_key_is_first_and_extra_keys_follow(self):
		keys = self.depo.anahtarlar("anthropic")
		self.assertEqual([k.kimlik for k in keys], ["flow:anthropic", "anthropic:yedek"])
		self.assertEqual(keys[0].son_dort, KEY_FLOW[-4:])
		for key in keys:
			self.assertNotIn(KEY_FLOW, repr(key))
			self.assertNotIn(KEY_EXTRA, repr(key))

	def test_key_values_are_read_only_through_one_function(self):
		self.assertEqual(self.depo.anahtar_degeri("flow:anthropic"), KEY_FLOW)
		self.assertEqual(self.depo.anahtar_degeri("anthropic:yedek"), KEY_EXTRA)

	def test_a_key_whose_value_cannot_be_read_is_refused_not_sent_empty(self):
		with self.assertRaises(ValueError):
			self.depo.anahtar_degeri("anthropic:olmayan")
		with self.assertRaises(ValueError):
			self.depo.anahtar_degeri("flow:olmayan")

	def test_state_is_kept_and_an_old_secret_version_changes_nothing(self):
		from dataclasses import replace

		self.depo.durum_guncelle("anthropic:yedek", lambda d: replace(d, durum="bekliyor", bitis=123.0))
		self.assertEqual(self.depo.anahtarlar("anthropic")[1].durum.durum, "bekliyor")

		self.depo.durum_guncelle("anthropic:yedek", lambda d: replace(d, durum="gecersiz"), sir_surumu=99)
		self.assertEqual(self.depo.anahtarlar("anthropic")[1].durum.durum, "bekliyor")

	def test_a_call_runs_through_the_pool_and_is_logged_without_content(self):
		transport = SahteTasiyici(yanit(200, OK))
		answer = havuz.calistir(self.depo, REQUEST, "hizli", context(), tasiyici=transport)

		self.assertEqual(answer.metin, "Kısa özet.")
		self.assertEqual(answer.saglayici, "anthropic")
		self.assertTrue(answer.anahtar_etiketi)
		self.assertIn(KEY_FLOW, frappe.as_json(transport.cagrilar[0]["basliklar"]))
		usage = frappe.get_all(depo_module.USAGE, fields=["*"])
		self.assertEqual(len(usage), 1)
		self.assertEqual((usage[0].provider, usage[0].result, usage[0].input_tokens), ("anthropic", "tamam", 12))
		self.assertNotIn("Özetle", frappe.as_json(usage))
		self.assertNotIn(KEY_FLOW, frappe.as_json(usage))

	def test_a_limited_key_hands_over_to_the_next_key(self):
		transport = SahteTasiyici(yanit(429, LIMITED, {"retry-after": "30"}), yanit(200, OK))
		answer = havuz.calistir(self.depo, REQUEST, "hizli", context(), tasiyici=transport)

		self.assertEqual(answer.metin, "Kısa özet.")
		self.assertEqual(answer.anahtar_etiketi, "yedek")
		self.assertIn(KEY_EXTRA, frappe.as_json(transport.cagrilar[1]["basliklar"]))
		self.assertEqual(self.depo.anahtarlar("anthropic")[0].durum.durum, "bekliyor")
		moves = frappe.get_all(depo_module.TRANSITION, fields=["from_key", "to_key", "reason"])
		self.assertEqual(len(moves), 1)
		self.assertEqual(moves[0].to_key, "yedek")
		self.assertNotIn(KEY_FLOW, frappe.as_json(moves))

	def test_switched_off_site_refuses_before_any_call(self):
		frappe.db.set_single_value(depo_module.SETTINGS, "enabled", 0)
		transport = SahteTasiyici()
		with self.assertRaises(hatalar.YapayZekaKullanilamaz) as caught:
			havuz.calistir(self.depo, REQUEST, "hizli", context(), tasiyici=transport)
		self.assertEqual(caught.exception.kod, hatalar.KOD_KAPALI)
		self.assertEqual(transport.cagrilar, [])

	def test_daily_limit_per_person(self):
		frappe.db.set_single_value(depo_module.SETTINGS, "daily_user_limit", 1)
		havuz.calistir(self.depo, REQUEST, "hizli", context(), tasiyici=SahteTasiyici(yanit(200, OK)))
		with self.assertRaises(hatalar.YapayZekaKullanilamaz) as caught:
			havuz.calistir(self.depo, REQUEST, "hizli", context(), tasiyici=SahteTasiyici(yanit(200, OK)))
		self.assertEqual(caught.exception.kod, hatalar.KOD_GUNLUK_SINIR_KULLANICI)
		other = havuz.calistir(
			self.depo, REQUEST, "hizli", context("destek2@ornek.test"), tasiyici=SahteTasiyici(yanit(200, OK))
		)
		self.assertEqual(other.metin, "Kısa özet.")

	def test_cache_counts_are_logged(self):
		cached = {**OK, "usage": {**OK["usage"], "cache_read_input_tokens": 7, "cache_creation_input_tokens": 3}}
		havuz.calistir(self.depo, REQUEST, "hizli", context(), tasiyici=SahteTasiyici(yanit(200, cached)))
		usage = frappe.get_all(depo_module.USAGE, fields=["cache_read_tokens", "cache_write_tokens"])[0]
		self.assertEqual((usage.cache_read_tokens, usage.cache_write_tokens), (7, 3))

	def test_a_frappe_model_record_with_its_own_key_is_one_more_key(self):
		add_model("Yedek hesap", KEY_MODEL)
		depo = depo_module.FrappeDepo()
		keys = depo.anahtarlar("anthropic")
		self.assertEqual([k.kimlik for k in keys], ["flow:anthropic", "flowmodel:Yedek hesap", "anthropic:yedek"])
		self.assertEqual(keys[1].son_dort, KEY_MODEL[-4:])
		self.assertEqual(depo.anahtar_degeri("flowmodel:Yedek hesap"), KEY_MODEL)
		self.assertNotIn(KEY_MODEL, repr(keys))

	def test_a_limited_frappe_key_hands_over_to_the_model_record_key(self):
		add_model("Yedek hesap", KEY_MODEL)
		transport = SahteTasiyici(yanit(429, LIMITED, {"retry-after": "30"}), yanit(200, OK))
		answer = havuz.calistir(depo_module.FrappeDepo(), REQUEST, "hizli", context(), tasiyici=transport)
		self.assertEqual(answer.metin, "Kısa özet.")
		self.assertIn(KEY_MODEL, frappe.as_json(transport.cagrilar[1]["basliklar"]))
		self.assertEqual(depo_module.FrappeDepo().anahtarlar("anthropic")[0].durum.durum, "bekliyor")

	def test_a_model_record_without_its_own_key_adds_no_key(self):
		add_model("Anahtarsız")
		self.assertEqual(ids(), ["flow:anthropic", "anthropic:yedek"])

	def test_the_same_key_written_in_two_places_counts_once(self):
		add_model("Aynı hesap", KEY_FLOW)
		depo_module.add_key("anthropic", "ayni", KEY_FLOW, sort_order=2)
		self.assertEqual(ids(), ["flow:anthropic", "anthropic:yedek"])

	def test_a_model_on_another_address_is_left_out_and_reported(self):
		add_model("Başka sunucu", KEY_MODEL, base_url="https://baska.ornek.test/v1")
		depo = depo_module.FrappeDepo()
		self.assertEqual([k.kimlik for k in depo.anahtarlar("anthropic")], ["flow:anthropic", "anthropic:yedek"])
		self.assertEqual([row["kod"] for row in depo.skipped], ["model:Başka sunucu"])

	def test_a_model_with_its_own_key_works_without_a_provider_record(self):
		frappe.delete_doc("Flow Provider", "anthropic", force=True)
		frappe.db.delete(depo_module.KEY)
		add_model("Tek başına", KEY_MODEL, provider=None, model_id="anthropic/claude-test")
		depo = depo_module.FrappeDepo()
		self.assertEqual([p.kod for p in depo.saglayicilar()], ["anthropic"])
		self.assertEqual([k.kimlik for k in depo.anahtarlar("anthropic")], ["flowmodel:Tek başına"])
		self.assertTrue(depo.has_usable_key())

	def test_the_small_model_chosen_in_frappe_is_the_fast_tier(self):
		add_model("Hızlı", model_id="claude-kucuk-test")
		frappe.db.set_single_value("Flow Settings", "small_model", "Hızlı")
		self.assertEqual(depo_module.FrappeDepo().saglayicilar()[0].modeller["hizli"], "claude-kucuk-test")

	def test_a_key_replaced_on_frappe_screen_starts_fresh(self):
		from dataclasses import replace

		old = self.depo.anahtarlar("anthropic")[0]
		self.depo.durum_guncelle(old.kimlik, lambda d: replace(d, durum="gecersiz"), sir_surumu=old.sir_surumu)
		self.assertEqual(depo_module.FrappeDepo().anahtarlar("anthropic")[0].durum.durum, "gecersiz")

		provider = frappe.get_doc("Flow Provider", "anthropic")
		provider.api_key = KEY_NEW
		provider.save()

		fresh = depo_module.FrappeDepo().anahtarlar("anthropic")[0]
		self.assertEqual(fresh.durum.durum, "hazir")
		self.assertNotEqual(fresh.sir_surumu, old.sir_surumu)

	def test_an_answer_for_the_old_key_does_not_mark_the_new_key(self):
		from dataclasses import replace

		old = self.depo.anahtarlar("anthropic")[0]
		provider = frappe.get_doc("Flow Provider", "anthropic")
		provider.api_key = KEY_NEW
		provider.save()

		depo_module.FrappeDepo().durum_guncelle(old.kimlik, lambda d: replace(d, durum="gecersiz"), sir_surumu=old.sir_surumu)
		self.assertEqual(depo_module.FrappeDepo().anahtarlar("anthropic")[0].durum.durum, "hazir")

	def test_a_replaced_own_key_starts_fresh(self):
		from dataclasses import replace

		self.depo.durum_guncelle("anthropic:yedek", lambda d: replace(d, durum="gecersiz"))
		doc = frappe.get_doc(depo_module.KEY, "anthropic:yedek")
		doc.api_key = KEY_NEW
		doc.save()

		key = depo_module.FrappeDepo().anahtarlar("anthropic")[1]
		self.assertEqual((key.durum.durum, key.sir_surumu, key.son_dort), ("hazir", 2, KEY_NEW[-4:]))
		self.assertEqual(self.depo.anahtar_degeri("anthropic:yedek"), KEY_NEW)

	def test_saving_an_own_key_without_a_new_value_keeps_its_state(self):
		from dataclasses import replace

		self.depo.durum_guncelle("anthropic:yedek", lambda d: replace(d, durum="bekliyor", bitis=123.0))
		doc = frappe.get_doc(depo_module.KEY, "anthropic:yedek")
		doc.sort_order = 5
		doc.save()

		key = depo_module.FrappeDepo().anahtarlar("anthropic")[1]
		self.assertEqual((key.durum.durum, key.sir_surumu, key.sira), ("bekliyor", 1, 5))
		self.assertEqual(self.depo.anahtar_degeri("anthropic:yedek"), KEY_EXTRA)

	def test_only_a_system_manager_adds_keys(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			depo_module.add_key("anthropic", "baska", "test-anahtar-baska-0003")


class TestPoolProvider(AITestCase):
	def setUp(self):
		super().setUp()
		self.request = interface.AIRequest(
			quality="hizli", purpose="test", messages=[{"role": "system", "content": "Kısa yaz."}, {"role": "user", "content": "Özetle."}]
		)

	def test_site_without_a_key_answers_with_the_sample_only(self):
		self.assertIsInstance(interface.get_provider(), interface.SampleProvider)
		response = interface.get_provider().complete(self.request)
		self.assertFalse(response.live)
		self.assertEqual(response.fallback, uretim.NEDEN_ANAHTAR_YOK)
		self.assertEqual(interface.production_label(response)["uretim"], "kural")
		self.assertEqual(interface.production_label(response)["uretim_nedeni"]["kod"], "anahtar-yok")

	def test_site_with_a_key_answers_through_the_pool(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		provider = interface.get_provider()
		self.assertIsInstance(provider, pool.PoolProvider)

		provider.transport = SahteTasiyici(yanit(200, OK))
		response = provider.complete(self.request)

		self.assertTrue(response.live)
		self.assertEqual(interface.production_label(response), {"uretim": "model", "uretim_nedeni": None})
		self.assertEqual((response.text, response.provider), ("Kısa özet.", "anthropic"))
		self.assertEqual(response.usage, {"input_tokens": 12, "output_tokens": 4})
		self.assertTrue(response.key_label)
		self.assertNotIn(KEY_FLOW, frappe.as_json(response.__dict__))

	def test_when_every_key_fails_the_answer_is_a_labelled_sample_not_a_fake(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		provider = interface.get_provider()
		provider.transport = SahteTasiyici(yanit(401, {"type": "error", "error": {"type": "authentication_error", "message": "x"}}))

		response = provider.complete(self.request)

		self.assertFalse(response.live)
		self.assertEqual(response.provider, interface.SAMPLE_PROVIDER)
		self.assertEqual(response.fallback, uretim.NEDEN_KULLANILAMIYOR)

	def test_a_switched_off_site_says_so_in_the_label(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		frappe.db.set_single_value(depo_module.SETTINGS, "enabled", 0)
		response = interface.get_provider().complete(self.request)
		self.assertEqual((response.live, response.fallback), (False, uretim.NEDEN_KAPALI))

	def test_a_full_daily_limit_says_so_in_the_label(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		frappe.db.set_single_value(depo_module.SETTINGS, "daily_user_limit", 1)
		first = interface.get_provider()
		first.transport = SahteTasiyici(yanit(200, OK))
		self.assertTrue(first.complete(self.request).live)

		response = interface.get_provider().complete(self.request)
		self.assertEqual((response.live, response.fallback), (False, uretim.NEDEN_SINIR))

	def test_a_request_the_provider_refuses_says_so_in_the_label(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		provider = interface.get_provider()
		refused = {"type": "error", "error": {"type": "invalid_request_error", "message": "prompt is too long"}}
		provider.transport = SahteTasiyici(yanit(400, refused))
		response = provider.complete(self.request)
		self.assertEqual((response.live, response.fallback), (False, uretim.NEDEN_REDDEDILDI))

	def test_a_test_that_forgets_the_fake_provider_never_reaches_a_real_address(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		# The first net: the pool adapter's transport is an empty fake. It has no answer to give.
		self.assertIsInstance(pool.transport(), SahteTasiyici)
		with self.assertRaises(AssertionError):
			interface.get_provider().complete(self.request)

		# The second net: with no fake at all, the core's lock stops the request before a connection opens.
		# The lock is checked first. If it were missing, the test would stop here and send nothing.
		self.assertTrue(ag_kilidi_kurulu())
		with self.assertRaises(GercekSaglayiciYasak):
			havuz.calistir(depo_module.FrappeDepo(), REQUEST, "hizli", context())
		with patch.object(pool, "transport", lambda: None), self.assertRaises(GercekSaglayiciYasak):
			interface.get_provider().complete(self.request)
