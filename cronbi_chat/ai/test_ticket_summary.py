import frappe
from cronbi_chat.ai import ticket_summary
from cronbi_chat.ai.cekirdek.sinama import ag_kilidini_kur
from cronbi_chat.ai.testing import AITestCase
from cronbi_chat.bridge import receiver
from cronbi_chat.bridge.test_receiver import KEY_A, channel_id, ensure_source, event, signed
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config

ag_kilidini_kur()


class TestTicketSummary(AITestCase):
	def setUp(self):
		super().setUp()
		structure.apply(example_config())
		self.channel = channel_id("a-sirketi-crm")
		ensure_source("a-sirketi", KEY_A, "https://a-sirketi.example", "a-projesi", self.channel)
		self.root = self.post(event("s-1"))
		self.post(event("s-2", "ticket.customer_message", text="Adresi düzeltir misiniz?"))
		self.post(event("s-3", "ticket.agent_reply", actor={"name": "Cem Destek"}, text="Düzelttik."))

	def post(self, body: dict) -> str:
		headers, raw = signed(body)
		return receiver.handle(headers, raw)["message"]

	def test_member_gets_a_labelled_sample_summary_with_sources(self):
		frappe.set_user("destek1@ornek.test")
		result = ticket_summary.summarize(self.root)

		self.assertEqual(result["uretim"], "kural")
		self.assertEqual(result["uretim_nedeni"]["kod"], "anahtar-yok")
		self.assertNotIn("live", result)
		self.assertEqual(result["label"], "Sample output")
		self.assertEqual(result["provider"], "sample")
		self.assertTrue(result["summary"].strip())
		self.assertEqual(result["mode"], "draft")
		self.assertEqual(
			result["scope"],
			{"source": "a-sirketi", "project": "a-projesi", "ticket_code": "TLP-0001", "channel": self.channel},
		)
		self.assertEqual(len(result["sources"]), 3)
		self.assertEqual(result["sources"][0]["message"], self.root)
		for source in result["sources"]:
			self.assertTrue(source["time"])
			self.assertTrue(source["excerpt"])

	def test_summary_is_built_only_from_the_ticket_messages(self):
		frappe.set_user("destek1@ornek.test")
		result = ticket_summary.summarize(self.root)
		self.assertIn("Adresi düzeltir misiniz?", result["summary"])
		self.assertIn("Düzelttik.", result["summary"])

	def test_summary_writes_nothing(self):
		before = frappe.db.count("Raven Message")
		frappe.set_user("destek1@ornek.test")
		ticket_summary.summarize(self.root)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Raven Message"), before)

	def test_person_outside_the_channel_is_refused(self):
		frappe.set_user("destek2@ornek.test")
		with self.assertRaises(frappe.PermissionError):
			ticket_summary.summarize(self.root)

	def test_message_that_is_not_a_ticket_root_is_refused(self):
		reply = frappe.get_all("Raven Message", {"channel_id": self.root}, pluck="name")[0]
		frappe.set_user("destek1@ornek.test")
		with self.assertRaises(frappe.ValidationError):
			ticket_summary.summarize(reply)

	def test_unknown_message_is_refused(self):
		frappe.set_user("destek1@ornek.test")
		with self.assertRaises(frappe.DoesNotExistError):
			ticket_summary.summarize("yok-boyle-mesaj")
