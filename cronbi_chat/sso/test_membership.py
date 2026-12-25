"""Who may sign in from a panel is decided by channel membership in Raven, and nowhere else.

Acceptance: the chat manager adds a person to a sign-on channel in Raven and the person can sign in
from that panel. An ordinary member cannot bring a person of another project into the panel.
"""

import frappe
from frappe.model.rename_doc import update_document_title
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge.test_receiver import KEY_A, KEY_B, channel_id
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso import exchange, guard, membership
from cronbi_chat.sso.test_exchange import (
	ORIGIN_A,
	ORIGIN_B,
	USER_A,
	USER_B,
	add_member,
	issue_request,
	join_workspace,
	remove_member,
	sso_source,
)

MANAGER = "yonetici@ornek.test"
FIELD_USER = "saha1@ornek.test"


class TestMembership(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.cronbi_chat_sso_request = False
		frappe.db.rollback()
		for name in ("a-sirketi-crm", "b-sirketi-crm"):
			frappe.clear_document_cache("Raven Channel", f"test-helpdesk-{name}")

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		exchange.ensure_oauth_client()
		self.channel_a = channel_id("a-sirketi-crm")
		self.channel_b = channel_id("b-sirketi-crm")
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		sso_source("b-sirketi", KEY_B, ORIGIN_B, self.channel_b)

	def problem(self, user, source="a-sirketi"):
		return exchange.eligibility_problem(source, user)

	def assert_refused_by_the_rule(self):
		"""Raven refuses some of these by itself. The test must see this app's own rule."""
		return self.assertRaisesRegex(frappe.PermissionError, "opens a panel|bir paneli açıyor")

	def add_as(self, actor, channel, user):
		"""The way Raven's own screen adds a person."""
		from raven.api.raven_channel_member import add_channel_members

		frappe.set_user(actor)
		try:
			add_channel_members(channel, [user])
		finally:
			frappe.set_user("Administrator")

	def test_membership_alone_opens_and_closes_the_panel(self):
		self.assertEqual(self.problem(FIELD_USER), "not-allowed")
		self.add_as(MANAGER, self.channel_a, FIELD_USER)
		self.assertEqual(self.problem(FIELD_USER), "")
		headers, raw = issue_request(FIELD_USER, "u-1")
		self.assertIn("code", exchange.issue(headers, raw))

		remove_member(self.channel_a, FIELD_USER)
		self.assertEqual(self.problem(FIELD_USER), "not-allowed")

	def test_each_panel_opens_only_for_its_own_channel(self):
		self.assertEqual([self.problem(USER_A), self.problem(USER_A, "b-sirketi")], ["", "not-allowed"])
		self.assertEqual([self.problem(USER_B), self.problem(USER_B, "b-sirketi")], ["not-allowed", ""])

	def test_ordinary_member_cannot_bring_a_person_into_a_sign_on_channel(self):
		# Raven itself lets every member of a private channel add a workspace member.
		with self.assert_refused_by_the_rule():
			self.add_as(USER_A, self.channel_a, USER_B)
		self.assertEqual(self.problem(USER_B), "not-allowed")

	def test_channel_admin_without_the_manager_role_cannot_add_either(self):
		member = frappe.db.get_value("Raven Channel Member", {"channel_id": self.channel_a, "user_id": USER_A})
		frappe.db.set_value("Raven Channel Member", member, "is_admin", 1)
		with self.assert_refused_by_the_rule():
			self.add_as(USER_A, self.channel_a, USER_B)

	def test_a_membership_cannot_be_handed_to_another_person(self):
		member = frappe.get_doc("Raven Channel Member", {"channel_id": self.channel_a, "user_id": USER_A})
		# Raven lets a channel admin write any membership of the channel.
		member.db_set("is_admin", 1)
		frappe.set_user(USER_A)
		member.user_id = USER_B
		with self.assert_refused_by_the_rule():
			member.save()

	def test_a_membership_cannot_be_moved_into_a_sign_on_channel(self):
		dev = frappe.db.get_value("Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name")
		member = frappe.get_doc("Raven Channel Member", {"channel_id": dev, "user_id": "gelistirici1@ornek.test"})
		member.db_set("is_admin", 1)
		frappe.set_user("gelistirici1@ornek.test")
		member.channel_id = self.channel_a
		with self.assert_refused_by_the_rule():
			member.save()

	def test_a_member_may_still_mute_and_leave(self):
		member = frappe.get_doc("Raven Channel Member", {"channel_id": self.channel_a, "user_id": USER_A})
		frappe.set_user(USER_A)
		member.muted = 1
		member.save()
		member.delete()
		frappe.set_user("Administrator")
		self.assertEqual(self.problem(USER_A), "not-allowed")

	def test_a_member_adds_nobody_to_any_other_channel_either(self):
		join_workspace(USER_A, "Test Departmanlar")
		dev = frappe.db.get_value("Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name")
		with self.assertRaisesRegex(frappe.PermissionError, "Only a chat manager can add|yalnız sohbet yöneticisi"):
			self.add_as("gelistirici1@ornek.test", dev, USER_A)
		self.assertFalse(frappe.db.exists("Raven Channel Member", {"channel_id": dev, "user_id": USER_A}))

	def test_a_bot_may_join_a_sign_on_channel(self):
		bot = frappe.get_doc({"doctype": "Raven Bot", "bot_name": "Uyelik Denemesi"}).insert(ignore_permissions=True)
		frappe.set_user(USER_A)
		add_member(self.channel_a, bot.raven_user)

	def test_a_channel_that_became_public_opens_no_panel(self):
		# Anyone in the workspace may join a public channel by themselves.
		frappe.db.set_value("Raven Channel", self.channel_a, "type", "Public")
		self.assertEqual(self.problem(USER_A), "not-allowed")

	def test_an_archived_channel_opens_no_panel(self):
		frappe.db.set_value("Raven Channel", self.channel_a, "is_archived", 1)
		self.assertEqual(self.problem(USER_A), "not-allowed")

	def test_a_person_cannot_borrow_a_membership_through_the_profile(self):
		# A person may edit the own Raven User record. The link in it must not count.
		frappe.db.set_value("Raven User", USER_B, "user", FIELD_USER + ".eski")
		frappe.db.set_value("Raven User", USER_A, "user", USER_B)
		self.assertEqual(self.problem(USER_B), "not-allowed")

	def test_source_accepts_only_private_channels(self):
		dev = frappe.db.get_value("Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name")
		frappe.db.set_value("Raven Channel", dev, "type", "Open")
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.append("sso_channels", {"channel": dev})
		with self.assertRaises(frappe.ValidationError):
			source.save(ignore_permissions=True)

	def test_one_channel_opens_only_one_panel(self):
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.append("sso_channels", {"channel": self.channel_b})
		with self.assertRaises(frappe.ValidationError):
			source.save(ignore_permissions=True)

	def test_source_without_channels_opens_for_nobody(self):
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.sso_channels = []
		source.save(ignore_permissions=True)
		self.assertEqual(self.problem(USER_A), "not-allowed")

	def test_site_admin_is_refused_although_a_member(self):
		frappe.get_doc("User", USER_A).add_roles("System Manager")
		self.assertEqual(self.problem(USER_A), "not-allowed")

	def test_chat_manager_signs_in_without_the_site_admin_role(self):
		self.assertIn("Raven Admin", frappe.get_roles(MANAGER))
		self.assertNotIn("System Manager", frappe.get_roles(MANAGER))
		self.assertEqual([self.problem(MANAGER), self.problem(MANAGER, "b-sirketi")], ["", ""])

	def test_sign_on_channels_are_read_from_the_sources(self):
		self.assertTrue(membership.is_sign_on_channel(self.channel_a))
		self.assertFalse(membership.is_sign_on_channel("yok-boyle-kanal"))

	def test_a_panel_session_of_the_manager_cannot_add_people(self):
		# A broken panel could sign in as the manager and then invite a person of another project.
		headers, raw = issue_request(MANAGER, "u-yonetici")
		token = exchange.redeem(exchange.issue(headers, raw)["code"], ORIGIN_A)["access_token"]
		self.assertEqual(guard.verdict("/api/method/raven.api.raven_channel_member.add_channel_members", token), "allow")
		with self.assert_refused_by_the_rule():
			self.add_as(MANAGER, self.channel_a, USER_B)
		self.assertEqual(self.problem(USER_B), "not-allowed")

	def test_merging_a_channel_cannot_bring_people_in(self):
		join_workspace(USER_A, "Test Departmanlar")
		dev = frappe.db.get_value("Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name")
		for channel in (dev, self.channel_a):
			if not frappe.db.exists("Raven Channel Member", {"channel_id": channel, "user_id": USER_A}):
				add_member(channel, USER_A)
			frappe.db.set_value("Raven Channel Member", {"channel_id": channel, "user_id": USER_A}, "is_admin", 1)
		frappe.set_user(USER_A)
		with self.assertRaisesRegex(frappe.PermissionError, "Only a chat manager can rename|yalnız sohbet yöneticisi"):
			update_document_title(doctype="Raven Channel", docname=dev, name=self.channel_a, merge=True)

	def test_a_person_cannot_become_another_person_by_renaming_the_profile(self):
		frappe.set_user(USER_A)
		for new, merge in ((USER_B, True), ("bos-ad@ornek.test", False)):
			with self.assertRaisesRegex(frappe.PermissionError, "Only a chat manager can rename|yalnız sohbet yöneticisi"):
				update_document_title(doctype="Raven User", docname=USER_A, name=new, merge=merge)

	def test_a_person_marked_as_a_bot_is_still_guarded(self):
		frappe.db.set_value("Raven User", USER_B, "type", "Bot")
		with self.assert_refused_by_the_rule():
			self.add_as(USER_A, self.channel_a, USER_B)

	def test_a_channel_opened_to_everybody_does_not_lock_the_source_record(self):
		# The source must stay editable: the administrator may want to change the key or switch it off.
		frappe.db.set_value("Raven Channel", self.channel_a, "type", "Public")
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.sso_enabled = 0
		source.save(ignore_permissions=True)

	def test_naming_a_sign_on_channel_shows_who_can_enter(self):
		frappe.clear_messages()
		source = frappe.get_doc("Cronbi Chat Source", "b-sirketi")
		source.sso_channels = []
		source.save(ignore_permissions=True)
		source.append("sso_channels", {"channel": self.channel_b})
		source.save(ignore_permissions=True)
		shown = frappe.as_json(frappe.get_message_log())
		for user in frappe.get_all("Raven Channel Member", {"channel_id": self.channel_b}, pluck="user_id"):
			self.assertIn(user, shown)
