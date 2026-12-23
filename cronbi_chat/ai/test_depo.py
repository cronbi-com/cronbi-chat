"""The shared AI core on a real Frappe 16 site, with a fake transport. Nothing leaves the machine."""

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.ai import depo as depo_module
from cronbi_chat.ai import interface, pool
from cronbi_chat.ai.cekirdek import hatalar, havuz
from cronbi_chat.ai.cekirdek.sinama import SahteTasiyici, yanit
from cronbi_chat.ai.cekirdek.turler import CagriBaglami, Istek, Mesaj

KEY_FLOW = "test-anahtar-frappe-ekrani-0001"  # made-up values, used only here
KEY_EXTRA = "test-anahtar-yedek-0002"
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


def context(user="destek1@ornek.test") -> CagriBaglami:
	return CagriBaglami(proje=None, kullanici=user, ozellik="test")


class TestFrappeDepo(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Flow Provider", pluck="name"):
			frappe.delete_doc("Flow Provider", name, force=True)
		frappe.db.delete(depo_module.KEY)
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

	def test_only_a_system_manager_adds_keys(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			depo_module.add_key("anthropic", "baska", "test-anahtar-baska-0003")


class TestPoolProvider(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Flow Provider", pluck="name"):
			frappe.delete_doc("Flow Provider", name, force=True)
		frappe.db.delete(depo_module.KEY)
		self.request = interface.AIRequest(
			quality="hizli", purpose="test", messages=[{"role": "system", "content": "Kısa yaz."}, {"role": "user", "content": "Özetle."}]
		)

	def test_site_without_a_key_answers_with_the_sample_only(self):
		self.assertIsInstance(interface.get_provider(), interface.SampleProvider)
		self.assertFalse(interface.get_provider().complete(self.request).live)

	def test_site_with_a_key_answers_through_the_pool(self):
		frappe.get_doc({"doctype": "Flow Provider", "provider": "anthropic", "api_key": KEY_FLOW}).insert()
		provider = interface.get_provider()
		self.assertIsInstance(provider, pool.PoolProvider)

		provider.transport = SahteTasiyici(yanit(200, OK))
		response = provider.complete(self.request)

		self.assertTrue(response.live)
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
