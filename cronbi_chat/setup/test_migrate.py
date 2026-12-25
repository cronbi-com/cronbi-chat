import json
import os
import re
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from frappe.utils.password import check_password, update_password

from cronbi_chat.setup import migrate

STRUCTURE = {
	"version": 1,
	"admin_group": "yonetici",
	"workspaces": [
		{
			"name": "Test Göç Alanı",
			"channels": [
				{"name": "gelistirme", "members": ["yazilim"]},
				{"name": "destek", "members": ["destek"]},
			],
		}
	],
}
PEOPLE = [
	{"email": "goc.yonetici@ornek.test", "full_name": "Deniz Yönetici", "groups": ["yonetici"]},
	{"email": "goc.yazilim@ornek.test", "full_name": "Ada Geliştirici", "groups": ["yazilim"]},
	{"email": "goc.destek@ornek.test", "full_name": "Cem Destek", "groups": ["destek"]},
]


def channel(name: str) -> str | None:
	return frappe.db.get_value("Raven Channel", {"workspace": "Test Göç Alanı", "channel_name": name}, "name")


def members(name: str) -> list[str]:
	return sorted(frappe.get_all("Raven Channel Member", filters={"channel_id": channel(name)}, pluck="user_id"))


class TestCommittedStructure(UnitTestCase):
	def test_committed_structure_is_valid(self):
		structure = migrate.committed_structure()
		self.assertEqual(migrate.structure_problems(structure), [])
		self.assertGreaterEqual(len(structure["workspaces"]), 1)

	def test_committed_structure_holds_no_person(self):
		with open(migrate.STRUCTURE_PATH, encoding="utf-8") as handle:
			text = handle.read()
		self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), "an e-mail address is in the committed file")
		self.assertNotIn("people", json.loads(text))
		self.assertNotIn("admins", json.loads(text))

	def test_committed_people_fit_the_committed_structure(self):
		structure = migrate.committed_structure()
		people = migrate.committed_people()
		self.assertGreaterEqual(len(people), 1)
		config = migrate._as_config(structure, people)
		self.assertEqual(migrate.structure_setup.validate_config(config, allow_empty=True), [])
		self.assertGreaterEqual(len(config["admins"]), 1)
		for row in people:
			self.assertEqual(set(row) - {"former_email"}, {"email", "full_name", "groups"})

	def test_committed_people_rows_hold_nothing_but_name_address_and_groups(self):
		for row in migrate.committed_people():
			self.assertEqual(set(row) - {"former_email"}, {"email", "full_name", "groups"})
			self.assertIsNone(re.search(r"\d{7,}", json.dumps(row)), "a phone-like number is in the people file")
			self.assertIsInstance(row["groups"], list)

	def test_a_former_address_on_the_committed_list_points_to_one_person(self):
		people = migrate.committed_people()
		former = [row["former_email"].lower() for row in people if row.get("former_email")]
		self.assertEqual(len(former), len(set(former)))
		self.assertFalse(set(former) & {row["email"].lower() for row in people})

	def test_nobody_on_the_committed_list_is_left_without_a_channel(self):
		plan = migrate.structure_setup.build_plan(
			migrate._as_config(migrate.committed_structure(), migrate.committed_people())
		)
		placed = {email for ws in plan.workspaces for ch in ws.channels for email in ch.members}
		self.assertEqual(set(plan.people) - placed, set())

	def test_the_all_round_group_sees_every_channel_but_the_trial_one(self):
		people = [
			{"email": "yonetici@ornek.test", "full_name": "Deniz Yönetici", "groups": ["yonetici"]},
			{"email": "her.is@ornek.test", "full_name": "Ada Destek", "groups": ["her-is"]},
		]
		plan = migrate.structure_setup.build_plan(migrate._as_config(migrate.committed_structure(), people))
		for ws in plan.workspaces:
			for ch in ws.channels:
				with self.subTest(workspace=ws.name, channel=ch.name):
					self.assertEqual("her.is@ornek.test" in ch.members, ch.name != "panel-deneme")

	def test_the_committed_list_has_one_owner_and_a_manager_who_runs_every_channel(self):
		config = migrate._as_config(migrate.committed_structure(), migrate.committed_people())
		self.assertEqual(len(config["owners"]), 1)
		self.assertGreaterEqual(len(config["admins"]), 2)
		plan = migrate.structure_setup.build_plan(config)
		self.assertEqual(plan.owners, plan.admins[:1])
		for ws in plan.workspaces:
			for ch in ws.channels:
				self.assertLessEqual(set(plan.admins), set(ch.members), ch.name)

	def test_unknown_keys_and_types_are_reported(self):
		self.assertTrue(migrate.structure_problems({"workspaces": [{"name": "", "channels": []}]}))
		self.assertTrue(migrate.structure_problems({"workspaces": [{"name": "A", "channels": [{"name": "x", "type": "Gizli"}]}]}))
		self.assertTrue(migrate.structure_problems({"workspaces": "yanlis"}))


class TestApplyOnMigrate(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")

	def test_without_people_only_the_structure_is_created(self):
		users_before = frappe.db.count("User")
		result = migrate.apply(STRUCTURE, people=None)

		self.assertEqual(result["status"], "applied")
		self.assertEqual(result["people"], 0)
		self.assertTrue(frappe.db.exists("Raven Workspace", "Test Göç Alanı"))
		self.assertTrue(channel("gelistirme"))
		self.assertEqual(members("gelistirme"), [])
		self.assertEqual(frappe.db.count("User"), users_before)

	def test_people_from_the_private_setting_get_their_channels(self):
		migrate.apply(STRUCTURE, people=PEOPLE)

		self.assertEqual(members("gelistirme"), ["goc.yazilim@ornek.test", "goc.yonetici@ornek.test"])
		self.assertEqual(members("destek"), ["goc.destek@ornek.test", "goc.yonetici@ornek.test"])
		self.assertIn("Raven Admin", frappe.get_roles("goc.yonetici@ornek.test"))
		self.assertNotIn("Raven Admin", frappe.get_roles("goc.destek@ornek.test"))

	def test_people_added_later_join_the_existing_structure(self):
		migrate.apply(STRUCTURE, people=None)
		result = migrate.apply(STRUCTURE, people=PEOPLE)

		self.assertEqual(result["channels"]["created"], 0)
		self.assertEqual(members("destek"), ["goc.destek@ornek.test", "goc.yonetici@ornek.test"])

	def test_second_run_creates_nothing(self):
		migrate.apply(STRUCTURE, people=PEOPLE)
		result = migrate.apply(STRUCTURE, people=PEOPLE)
		for kind in ("users", "workspaces", "workspace_members", "channels", "channel_members"):
			self.assertEqual(result[kind]["created"], 0, kind)

	def test_a_person_removed_in_raven_stays_removed(self):
		# People are managed in Raven. The list in the repository only opens new accounts.
		migrate.apply(STRUCTURE, people=PEOPLE)
		frappe.db.delete("Raven Channel Member", {"channel_id": channel("destek"), "user_id": "goc.destek@ornek.test"})
		frappe.get_doc("User", "goc.yonetici@ornek.test").remove_roles("Raven Admin")

		result = migrate.apply(STRUCTURE, people=PEOPLE)
		self.assertNotIn("goc.destek@ornek.test", members("destek"))
		self.assertNotIn("Raven Admin", frappe.get_roles("goc.yonetici@ornek.test"))
		self.assertEqual(result["channel_members"]["left_out"], 1)

	def test_an_existing_account_joins_a_new_channel(self):
		frappe.get_doc(
			{"doctype": "User", "email": "goc.destek@ornek.test", "first_name": "Destek", "send_welcome_email": 0}
		).insert(ignore_permissions=True)
		migrate.apply(STRUCTURE, people=PEOPLE)
		self.assertIn("goc.destek@ornek.test", members("destek"))
		self.assertIn("Raven User", frappe.get_roles("goc.destek@ornek.test"))

	def test_no_account_gets_a_password_or_a_welcome_mail(self):
		queued = frappe.db.count("Email Queue")
		migrate.apply(STRUCTURE, people=PEOPLE)

		self.assertEqual(frappe.db.count("Email Queue"), queued)
		with_password = frappe.db.sql(
			"select count(*) from `__Auth` where doctype='User' and fieldname='password' and name like 'goc.%%'"
		)[0][0]
		self.assertEqual(with_password, 0)

	def test_broken_people_list_changes_nothing_and_does_not_stop_the_migration(self):
		broken = [{"email": "eposta-degil", "full_name": "", "groups": ["yok-boyle-grup"]}]
		result = migrate.apply(STRUCTURE, people=broken)

		self.assertEqual(result["status"], "invalid")
		self.assertGreaterEqual(result["problems"], 1)
		self.assertNotIn("eposta-degil", frappe.as_json(result))
		self.assertFalse(frappe.db.exists("Raven Workspace", "Test Göç Alanı"))

	def test_hook_reads_people_from_site_config_and_can_be_switched_off(self):
		with patch.object(migrate, "committed_structure", return_value=STRUCTURE):
			with patch.dict(frappe.local.conf, {"cronbi_chat_people": PEOPLE}):
				result = migrate.apply_on_migrate()
			self.assertEqual(result["status"], "applied")
			self.assertEqual(result["people"], 3)
			self.assertEqual(members("gelistirme"), ["goc.yazilim@ornek.test", "goc.yonetici@ornek.test"])

			with patch.dict(frappe.local.conf, {"cronbi_chat_apply_structure": 0}):
				self.assertEqual(migrate.apply_on_migrate()["status"], "off")

	def test_site_setting_wins_over_the_committed_people(self):
		with patch.object(migrate, "committed_people", return_value=[PEOPLE[0]]):
			self.assertEqual(migrate.people_for_site(), [PEOPLE[0]])
			with patch.dict(frappe.local.conf, {"cronbi_chat_people": PEOPLE}):
				self.assertEqual(len(migrate.people_for_site()), 3)

	def test_committed_people_can_be_switched_off_for_a_site(self):
		with patch.object(migrate, "committed_people", return_value=PEOPLE):
			with patch.dict(frappe.local.conf, {"cronbi_chat_use_committed_people": 0}):
				self.assertIsNone(migrate.people_for_site())

	def test_hook_uses_the_committed_people_when_the_site_has_no_setting(self):
		with patch.object(migrate, "committed_structure", return_value=STRUCTURE):
			with patch.object(migrate, "committed_people", return_value=PEOPLE):
				result = migrate.apply_on_migrate()
		self.assertEqual((result["status"], result["people"]), ("applied", 3))
		self.assertEqual(members("destek"), ["goc.destek@ornek.test", "goc.yonetici@ornek.test"])

	def test_people_can_come_from_a_private_file(self):
		path = os.path.join(frappe.get_site_path("private"), "goc-test-kisiler.json")
		os.makedirs(os.path.dirname(path), exist_ok=True)
		with open(path, "w", encoding="utf-8") as handle:
			json.dump({"people": PEOPLE}, handle)
		try:
			with patch.object(migrate, "committed_structure", return_value=STRUCTURE):
				with patch.dict(frappe.local.conf, {"cronbi_chat_people_file": path}):
					result = migrate.apply_on_migrate()
			self.assertEqual(result["people"], 3)
		finally:
			os.remove(path)

	def test_a_new_address_moves_the_account_with_its_password_and_channels(self):
		old, new = "goc.yazilim@ornek.test", "goc.yazilim@yeni.test"
		migrate.apply(STRUCTURE, PEOPLE)
		update_password(old, "Deneme-parolasi-1")
		people = [
			{**row, "email": new, "former_email": old} if row["email"] == old else row for row in PEOPLE
		]

		for _run in range(2):
			self.assertEqual(migrate.apply(STRUCTURE, people)["status"], "applied")
			self.assertFalse(frappe.db.exists("User", old))
			self.assertEqual(frappe.db.get_value("User", new, "email"), new)
			self.assertEqual(frappe.db.get_value("Raven User", {"user": new}, "name"), new)
			self.assertIn(new, members("gelistirme"))
			self.assertNotIn(old, members("gelistirme"))
			self.assertEqual(check_password(new, "Deneme-parolasi-1"), new)

	def test_an_account_is_not_moved_onto_another_one(self):
		old, new = "goc.yazilim@ornek.test", "goc.destek@ornek.test"
		migrate.apply(STRUCTURE, PEOPLE)
		people = [{**row, "former_email": old} if row["email"] == new else row for row in PEOPLE]
		self.assertEqual(migrate.apply(STRUCTURE, people)["status"], "applied")
		self.assertTrue(frappe.db.exists("User", old) and frappe.db.exists("User", new))
