"""A chat manager closes the account of a person who leaves, opens it again and hands out a first password link.

Acceptance: a manager never reaches the owner, another manager or a System Manager that way,
and never takes over an account that already has a password.
"""

import re
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import frappe
from frappe.utils.password import check_password, update_password

from cronbi_chat import accounts
from cronbi_chat.setup import passwords
from cronbi_chat.sso import membership
from cronbi_chat.test_owner import MANAGER, MEMBER, OTHER, OWNER, OwnerTestCase, is_member

REFUSED = "cannot be changed here|buradan değiştirilemez"


def enabled(user: str) -> tuple:
	return frappe.db.get_value("User", user, "enabled"), frappe.db.get_value("Raven User", {"user": user}, "enabled")


class AccountTestCase(OwnerTestCase):
	def tearDown(self):
		setattr(frappe.local, membership.SSO_REQUEST, False)
		super().tearDown()


class TestClosing(AccountTestCase):
	def test_a_closed_person_is_out_and_comes_back_to_the_same_channels(self):
		frappe.set_user(MANAGER)
		accounts.close(MEMBER)
		self.assertEqual(enabled(MEMBER), (0, 0))
		frappe.set_user("Administrator")
		self.assertTrue(is_member(self.channel, MEMBER))
		frappe.set_user(MANAGER)
		accounts.reopen(MEMBER)
		self.assertEqual(enabled(MEMBER), (1, 1))
		self.assertTrue(is_member(self.channel, MEMBER))

	def test_the_owner_may_close_a_manager(self):
		frappe.set_user(OWNER)
		accounts.close(MANAGER)
		self.assertEqual(enabled(MANAGER)[0], 0)

	def test_a_manager_reaches_no_equal_and_nobody_above(self):
		system = frappe.get_doc(
			{"doctype": "User", "email": "sistem@ornek.test", "first_name": "Sistem", "send_welcome_email": 0}
		).insert()
		system.add_roles("System Manager", "Raven User")
		second = frappe.get_doc("User", OTHER)
		second.add_roles("Raven Admin")
		frappe.set_user(MANAGER)
		for user in (OWNER, OTHER, MANAGER, system.name, "Administrator", "Guest", "yok@ornek.test"):
			for action in (accounts.close, accounts.reopen, accounts.password_link):
				with self.subTest(user=user, action=action.__name__):
					with self.assertRaisesRegex(frappe.PermissionError, REFUSED):
						action(user)
		self.assertEqual(enabled(OWNER)[0], 1)

	def test_an_owner_who_is_no_manager_is_out_of_reach_and_can_do_the_work(self):
		frappe.get_doc("User", OTHER).add_roles("Cronbi Chat Owner")
		frappe.set_user(MANAGER)
		for action in (accounts.close, accounts.password_link):
			with self.subTest(action=action.__name__), self.assertRaisesRegex(frappe.PermissionError, REFUSED):
				action(OTHER)
		frappe.set_user(OTHER)
		accounts.close(MEMBER)
		self.assertEqual(enabled(MEMBER)[0], 0)

	def test_another_spelling_is_the_same_account(self):
		"""The database does not tell upper from lower case."""
		for actor, user in ((MANAGER, "guest"), (MANAGER, "administrator"), (OWNER, OWNER.upper())):
			frappe.set_user(actor)
			for action in (accounts.close, accounts.password_link):
				with self.subTest(user=user, action=action.__name__):
					with self.assertRaisesRegex(frappe.PermissionError, REFUSED):
						action(user)

	def test_others_and_panel_sessions_change_nothing(self):
		for action in (accounts.close, accounts.reopen, accounts.password_link):
			frappe.set_user(MEMBER)
			with self.assertRaises(frappe.PermissionError):
				action(OTHER)
			frappe.set_user(MANAGER)
			setattr(frappe.local, membership.SSO_REQUEST, True)
			with self.assertRaises(frappe.PermissionError):
				action(OTHER)
			setattr(frappe.local, membership.SSO_REQUEST, False)
		self.assertEqual(enabled(OTHER)[0], 1)


class TestPasswordLink(AccountTestCase):
	def test_the_link_belongs_to_that_person(self):
		from frappe.core.doctype.user.user import _get_user_for_update_password

		frappe.set_user(MANAGER)
		answer = accounts.password_link(MEMBER)
		self.assertGreater(answer["minutes"], 0)
		key = parse_qs(urlparse(answer["link"]).query)["key"][0]
		frappe.set_user("Guest")
		self.assertEqual(_get_user_for_update_password(key, None).user, MEMBER)

	def test_a_manager_cannot_take_over_an_account_that_has_a_password(self):
		update_password(MEMBER, "Uzun-Bir-Deneme-Sozu-42")
		frappe.set_user(MANAGER)
		with self.assertRaisesRegex(frappe.PermissionError, "already has a password|zaten parolası var"):
			accounts.password_link(MEMBER)
		frappe.set_user(OWNER)
		self.assertIn("key=", accounts.password_link(MEMBER)["link"])

	def test_a_manager_cannot_take_over_an_account_that_is_in_use(self):
		"""Whoever comes in from a panel has no password, but has conversations."""
		frappe.db.set_value("User", MEMBER, "last_active", frappe.utils.now_datetime())
		frappe.get_doc(
			{"doctype": "Cronbi Chat SSO Code", "request_key": "deneme", "email": OTHER, "status": "Redeemed"}
		).insert(ignore_permissions=True, ignore_mandatory=True, ignore_links=True)
		for user in (MEMBER, OTHER):
			frappe.set_user(MANAGER)
			with self.subTest(user=user), self.assertRaisesRegex(frappe.PermissionError, "in use|kullanılıyor"):
				accounts.password_link(user)
			frappe.set_user(OWNER)
			self.assertIn("key=", accounts.password_link(user)["link"])

	def test_a_closed_account_gets_no_link(self):
		frappe.set_user(MANAGER)
		accounts.close(MEMBER)
		with self.assertRaises(frappe.ValidationError):
			accounts.password_link(MEMBER)


class TestFirstPasswords(AccountTestCase):
	def setUp(self):
		super().setUp()
		self.folder = Path(tempfile.mkdtemp(prefix="cronbi-parola-"))
		self.addCleanup(self.folder.rmdir)
		self.addCleanup(lambda: [path.unlink() for path in self.folder.iterdir()])

	def test_people_without_a_password_get_one_and_the_others_keep_theirs(self):
		update_password(OTHER, "Uzun-Bir-Deneme-Sozu-42")
		result = passwords.prepare(str(self.folder))
		path = Path(result["file"])
		self.assertEqual(path.stat().st_mode & 0o777, 0o600)
		rows = dict(re.findall(r"E-posta: (\S+)\nParola: (\S+)", path.read_text()))
		self.assertEqual(result["people"], len(rows))
		self.assertNotIn(rows[MEMBER], frappe.as_json(result))
		self.assertEqual(check_password(MEMBER, rows[MEMBER]), MEMBER)
		self.assertNotIn(OTHER, rows)
		self.assertNotIn("Administrator", rows)
		self.assertEqual(check_password(OTHER, "Uzun-Bir-Deneme-Sozu-42"), OTHER)
		self.assertEqual(len(set(rows.values())), len(rows))

	def test_a_second_run_changes_nothing_and_a_named_person_gets_a_new_one(self):
		Path(passwords.prepare(str(self.folder))["file"]).unlink()
		again = passwords.prepare(str(self.folder))
		self.assertEqual((again["people"], again["file"]), (0, None))
		named = passwords.prepare(str(self.folder), users=[MEMBER])
		self.assertEqual(named["people"], 1)

	def test_an_old_file_stops_the_command_before_any_password_changes(self):
		(self.folder / passwords.FILE_NAME).write_text("eski")
		with self.assertRaises(frappe.ValidationError):
			passwords.prepare(str(self.folder))
		self.assertFalse(accounts.has_password(MEMBER))

	def test_only_a_system_manager_runs_it(self):
		frappe.set_user(OWNER)
		with self.assertRaises(frappe.PermissionError):
			passwords.prepare(str(self.folder))
