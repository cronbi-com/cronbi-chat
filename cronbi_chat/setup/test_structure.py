import copy
import json
import os
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from cronbi_chat.setup import structure

EXAMPLE_PATH = os.path.join(os.path.dirname(__file__), "structure.example.json")


def example_config() -> dict:
	"""The committed example, with test-only workspace names.

	A developer site may already hold workspaces with the example's names.
	"""
	with open(EXAMPLE_PATH, encoding="utf-8") as handle:
		config = json.load(handle)
	for workspace in config["workspaces"]:
		workspace["name"] = "Test " + workspace["name"]
	return config


class TestChannelSlug(UnitTestCase):
	def test_spaces_become_dashes(self):
		self.assertEqual(structure.channel_slug("  Saha  pazarlama ekibi "), "saha-pazarlama-ekibi")

	def test_slug_matches_raven_for_both_capital_i_letters(self):
		# Raven lowercases with Python: ASCII "I" becomes "i". The dotted capital
		# would become two characters, so only that one is mapped first.
		self.assertEqual(structure.channel_slug("İSTOÇ CI Alerts"), "istoç-ci-alerts")
		self.assertEqual(structure.channel_slug("CI Alerts"), "CI Alerts".strip().lower().replace(" ", "-"))


class TestValidateConfig(UnitTestCase):
	def test_example_config_is_valid(self):
		self.assertEqual(structure.validate_config(example_config()), [])

	def test_unknown_group_is_reported(self):
		config = example_config()
		config["workspaces"][0]["channels"][0]["members"] = ["yok-boyle-grup"]
		problems = structure.validate_config(config)
		self.assertEqual(len(problems), 1)
		self.assertIn("yok-boyle-grup", problems[0])

	def test_admin_must_be_a_listed_person(self):
		config = example_config()
		config["admins"] = ["baskasi@ornek.test"]
		self.assertTrue(any("baskasi@ornek.test" in p for p in structure.validate_config(config)))

	def test_duplicate_channel_in_a_workspace_is_reported(self):
		config = example_config()
		config["workspaces"][0]["channels"].append({"name": "DEV", "members": ["yazilim"]})
		self.assertTrue(any("twice" in p for p in structure.validate_config(config)))

	def test_duplicate_email_is_reported(self):
		config = example_config()
		config["people"].append(copy.deepcopy(config["people"][1]))
		self.assertTrue(any("twice" in p for p in structure.validate_config(config)))


class TestCommittedIcons(UnitTestCase):
	def test_every_committed_workspace_has_an_icon_file(self):
		public = frappe.get_app_path("cronbi_chat", "public")
		with open(frappe.get_app_path("cronbi_chat", "setup", "data", "structure.json"), encoding="utf-8") as handle:
			workspaces = json.load(handle)["workspaces"]
		for ws in workspaces:
			path = ws["logo"].replace("/assets/cronbi_chat/", "")
			self.assertTrue(os.path.isfile(os.path.join(public, path)), ws["name"])


class TestBuildPlan(UnitTestCase):
	def test_admin_is_first_member_everywhere(self):
		plan = structure.build_plan(example_config())
		for ws in plan.workspaces:
			self.assertEqual(ws.members[0], "yonetici@ornek.test")
			for ch in ws.channels:
				self.assertEqual(ch.members[0], "yonetici@ornek.test")

	def test_channel_members_join_the_workspace(self):
		plan = structure.build_plan(example_config())
		helpdesk = next(ws for ws in plan.workspaces if ws.name == "Test Helpdesk")
		self.assertIn("destek1@ornek.test", helpdesk.members)
		self.assertIn("saha1@ornek.test", helpdesk.members)
		self.assertNotIn("gelistirici1@ornek.test", helpdesk.members)

	def test_one_company_does_not_see_the_other_company_channel(self):
		plan = structure.build_plan(example_config())
		helpdesk = next(ws for ws in plan.workspaces if ws.name == "Test Helpdesk")
		a_channel = next(ch for ch in helpdesk.channels if ch.name == "a-sirketi-crm")
		self.assertIn("destek1@ornek.test", a_channel.members)
		self.assertNotIn("destek2@ornek.test", a_channel.members)
		self.assertNotIn("saha1@ornek.test", a_channel.members)

	def test_invalid_config_raises(self):
		with self.assertRaises(ValueError):
			structure.build_plan({"people": [], "admins": []})


class TestApply(IntegrationTestCase):
	def tearDown(self):
		# Each test starts from a clean site: nothing a test wrote is kept.
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_first_run_creates_everything(self):
		report = structure.apply(example_config())

		self.assertEqual(report["workspaces"]["created"] + report["workspaces"]["existing"], 2)
		self.assertEqual(report["channels"]["created"] + report["channels"]["existing"], 4)
		self.assertTrue(frappe.db.exists("Raven Workspace", "Test Helpdesk"))
		self.assertTrue(frappe.db.exists("Raven User", {"user": "destek1@ornek.test"}))

		channel = frappe.db.get_value(
			"Raven Channel", {"workspace": "Test Helpdesk", "channel_name": "a-sirketi-crm"}, ["name", "type"]
		)
		self.assertEqual(channel[1], "Private")
		members = frappe.get_all("Raven Channel Member", {"channel_id": channel[0]}, pluck="user_id")
		self.assertCountEqual(members, ["yonetici@ornek.test", "destek1@ornek.test"])

	def test_workspace_gets_its_icon_and_a_chosen_picture_stays(self):
		structure.apply(example_config())
		config = example_config()
		for ws in config["workspaces"]:
			ws["logo"] = "/assets/cronbi_chat/alan-simgeleri/helpdesk.svg"
		frappe.db.set_value("Raven Workspace", "Test Helpdesk", "logo", "/files/kendi.png")
		other = next(ws["name"] for ws in config["workspaces"] if ws["name"] != "Test Helpdesk")
		structure.apply(config)
		self.assertEqual(frappe.db.get_value("Raven Workspace", "Test Helpdesk", "logo"), "/files/kendi.png")
		self.assertEqual(frappe.db.get_value("Raven Workspace", other, "logo"), config["workspaces"][0]["logo"])

	def test_second_run_creates_nothing(self):
		structure.apply(example_config())
		report = structure.apply(example_config())

		for kind in ("users", "workspaces", "workspace_members", "channels", "channel_members"):
			self.assertEqual(report[kind]["created"], 0, kind)
		self.assertEqual(report["channels"]["existing"], 4)

	def test_admin_is_admin_of_every_channel_and_workspace(self):
		structure.apply(example_config())
		admin = "yonetici@ornek.test"

		self.assertIn("Raven Admin", frappe.get_roles(admin))
		for workspace in ("Test Departmanlar", "Test Helpdesk"):
			self.assertEqual(
				frappe.db.get_value(
					"Raven Workspace Member", {"workspace": workspace, "user": admin}, "is_admin"
				),
				1,
			)
		channels = frappe.get_all(
			"Raven Channel", {"workspace": ["in", ["Test Departmanlar", "Test Helpdesk"]]}, pluck="name"
		)
		self.assertEqual(len(channels), 4)
		for channel in channels:
			self.assertEqual(
				frappe.db.get_value(
					"Raven Channel Member", {"channel_id": channel, "user_id": admin}, "is_admin"
				),
				1,
			)

	def test_setup_does_not_post_join_messages(self):
		structure.apply(example_config())
		channel = frappe.db.get_value(
			"Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name"
		)
		self.assertEqual(frappe.db.count("Raven Message", {"channel_id": channel}), 0)

	def test_dry_run_writes_nothing(self):
		config = example_config()
		config["workspaces"].append(
			{"name": "Deneme Alani", "channels": [{"name": "kuru", "members": ["yazilim"]}]}
		)
		report = structure.apply(config, dry_run=True)

		self.assertTrue(report["dry_run"])
		self.assertGreaterEqual(report["workspaces"]["created"], 1)
		self.assertFalse(frappe.db.exists("Raven Workspace", "Deneme Alani"))

	def test_member_outside_the_config_is_reported_not_removed(self):
		structure.apply(example_config())
		channel = frappe.db.get_value(
			"Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name"
		)
		frappe.get_doc(
			{"doctype": "Raven Channel Member", "channel_id": channel, "user_id": "destek1@ornek.test"}
		).insert(ignore_permissions=True)

		report = structure.apply(example_config())

		self.assertIn({"channel": channel, "user": "destek1@ornek.test"}, report["extra"])
		self.assertTrue(
			frappe.db.exists("Raven Channel Member", {"channel_id": channel, "user_id": "destek1@ornek.test"})
		)

	def test_site_setup_is_finished_when_the_config_asks_for_it(self):
		frappe.db.set_single_value("Raven Settings", "setup_completed", 0)
		config = example_config()
		config["site"] = {"language": "tr", "country": "Türkiye", "time_zone": "Europe/Istanbul", "currency": "TRY"}

		# The Frappe wizard commits. Here only the Raven part is exercised.
		with patch.object(frappe, "is_setup_complete", return_value=True):
			report = structure.apply(config)

		self.assertEqual(report["site_setup"]["raven"], "completed")
		self.assertEqual(frappe.db.get_single_value("Raven Settings", "setup_completed"), 1)
		with patch.object(frappe, "is_setup_complete", return_value=True):
			self.assertEqual(structure.apply(config)["site_setup"]["raven"], "already-complete")

	def test_only_system_manager_may_apply(self):
		structure.apply(example_config())
		frappe.set_user("destek1@ornek.test")
		with self.assertRaises(frappe.PermissionError):
			structure.apply(example_config())


class TestQuietPush(IntegrationTestCase):
	def setUp(self):
		frappe.db.set_single_value(
			"Raven Settings", {"push_notification_service": "Raven", "push_notification_api_key": ""}
		)

	def tearDown(self):
		frappe.db.rollback()
		frappe.clear_document_cache("Raven Settings", "Raven Settings")

	def service(self):
		return frappe.db.get_single_value("Raven Settings", "push_notification_service")

	def test_push_without_an_account_is_turned_off(self):
		self.assertEqual(structure.complete_site_setup({})["push"], "off")
		self.assertEqual(self.service(), "Frappe Cloud")

	def test_an_account_is_left_alone(self):
		frappe.db.set_single_value("Raven Settings", "push_notification_api_key", "anahtar")
		self.assertEqual(structure.complete_site_setup({})["push"], "unchanged")
		self.assertEqual(self.service(), "Raven")

	def test_the_relay_of_frappe_cloud_is_left_alone(self):
		with patch.dict(frappe.local.conf, {"raven_push_notification_server_url": "https://bildirim.example"}):
			self.assertEqual(structure.complete_site_setup({})["push"], "unchanged")
		self.assertEqual(self.service(), "Raven")
