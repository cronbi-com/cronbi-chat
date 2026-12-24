from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge.test_receiver import channel_id
from cronbi_chat.live.test_service import ORIGIN, SITE, live_site
from cronbi_chat.setup import live_sites, migrate, structure
from cronbi_chat.setup.test_structure import example_config


class TestLiveSites(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete(SITE)
		structure.apply(example_config())

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_three_sites_are_created_turned_off(self):
		# The channel choice has its own test. Here the site may or may not have the real channels.
		with patch.dict(live_sites.CHANNELS, dict.fromkeys(live_sites.CHANNELS, "olmayan-kanal")):
			self.assertEqual(sorted(live_sites.apply()["created"]), ["istoc", "segika", "thoptan"])
		for name in ("istoc", "segika", "thoptan"):
			site = frappe.get_doc(SITE, name)
			self.assertEqual((site.enabled, site.channel), (0, None))
			self.assertIn(f"https://{name}.com", site.origins())
			self.assertTrue(site.privacy_url and site.welcome_text and site.bot)

	def test_the_crm_channel_is_chosen_when_it_is_there(self):
		private, public = channel_id("a-sirketi-crm"), channel_id("b-sirketi-crm")
		frappe.db.set_value("Raven Channel", public, "type", "Public")
		with patch.dict(live_sites.CHANNELS, {"segika": private, "istoc": public, "thoptan": "olmayan-kanal"}):
			live_sites.apply()
		channels = dict(frappe.get_all(SITE, fields=["name", "channel"], as_list=True))
		self.assertEqual(channels, {"segika": private, "istoc": None, "thoptan": None})
		self.assertFalse(frappe.db.exists(SITE, {"enabled": 1}))

	def test_the_crm_channels_are_part_of_the_channel_structure(self):
		ids = {
			structure.channel_slug(f"{workspace['name']} {channel['name']}")
			for workspace in migrate.committed_structure()["workspaces"]
			for channel in workspace["channels"]
		}
		self.assertLessEqual(set(live_sites.CHANNELS.values()), ids)

	def test_a_second_run_changes_nothing(self):
		live_sites.apply()
		frappe.db.set_value(SITE, "istoc", {"title": "Yeni ad", "channel": channel_id("a-sirketi-crm"), "enabled": 1})
		self.assertEqual(live_sites.apply()["created"], [])
		self.assertEqual(frappe.db.get_value(SITE, "istoc", ["title", "enabled"]), ("Yeni ad", 1))

	def test_what_a_site_record_refuses(self):
		private = channel_id("a-sirketi-crm")
		for values in (
			{"site_key": "Büyük Harf"},
			{"allowed_origins": "http://a-sitesi.example"},
			{"allowed_origins": "https://a-sitesi.example/yol"},
			{"allowed_origins": ""},
			{"channel": None},
			{"bot": None},
			{"privacy_url": ""},
			{"privacy_url": "javascript:alert(1)"},
			{"opens_at": "09:00:00"},
			{"opens_at": "18:00:00", "closes_at": "09:00:00"},
			{"welcome_text": "a" * 301},
		):
			with self.subTest(values), self.assertRaises(frappe.ValidationError):
				live_site(**{"site_key": "kural", "channel": private, "origin": ORIGIN, **values})
			frappe.clear_messages()

	def test_only_a_private_channel_can_receive_visitors(self):
		channel = channel_id("a-sirketi-crm")
		for values in ({"type": "Public"}, {"type": "Open"}, {"type": "Private", "is_archived": 1}):
			frappe.db.set_value("Raven Channel", channel, values)
			with self.subTest(values), self.assertRaises(frappe.ValidationError):
				live_site("kanal", channel, ORIGIN)
