"""A chat manager runs live support, but the addresses of the website stay with the System Manager."""

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge.test_receiver import channel_id
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config

MANAGER = "yonetici@ornek.test"
MEMBER = "saha1@ornek.test"


class TestManagerRunsLiveSupport(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		frappe.delete_doc_if_exists("Cronbi Chat Live Site", "deneme-sitesi", force=1)
		bot = frappe.get_doc({"doctype": "Raven Bot", "bot_name": "Deneme botu"}).insert()
		self.site = frappe.get_doc(
			{
				"doctype": "Cronbi Chat Live Site",
				"site_key": "deneme-sitesi",
				"title": "Deneme sitesi",
				"allowed_origins": "https://www.ornek.test",
				"privacy_url": "https://www.ornek.test/gizlilik",
				"channel": channel_id("a-sirketi-crm"),
				"bot": bot.name,
			}
		).insert()

	def test_manager_turns_it_on_and_sets_hours_and_texts(self):
		frappe.set_user(MANAGER)
		site = frappe.get_doc("Cronbi Chat Live Site", self.site.name)
		site.update({"enabled": 1, "opens_at": "09:00:00", "closes_at": "18:00:00", "welcome_text": "Merhaba"})
		site.save()
		site.reload()
		self.assertEqual((site.enabled, site.welcome_text), (1, "Merhaba"))

	def test_manager_reads_but_cannot_change_the_addresses(self):
		frappe.set_user(MANAGER)
		site = frappe.get_doc("Cronbi Chat Live Site", self.site.name)
		site.allowed_origins = "https://baska.ornek.test"
		site.save()
		site.reload()
		self.assertEqual(site.allowed_origins, "https://www.ornek.test")

	def test_manager_cannot_open_or_delete_a_site_and_others_cannot_read_it(self):
		frappe.set_user(MANAGER)
		for right in ("create", "delete"):
			self.assertFalse(frappe.has_permission("Cronbi Chat Live Site", right))
		frappe.set_user(MEMBER)
		self.assertFalse(frappe.has_permission("Cronbi Chat Live Site", "read"))
