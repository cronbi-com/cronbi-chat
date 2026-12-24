"""A chat manager runs the chat site without being its System Manager.

Acceptance: such a person opens a new account from Raven's own "add people" window, edits a source,
and never sees or changes a signing key. The address of the site opens Raven.
"""

import re

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.password import get_decrypted_password
from frappe.website.path_resolver import resolve_redirect

from cronbi_chat import people
from cronbi_chat.bridge.test_receiver import KEY_A, KEY_B, channel_id
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso import membership
from cronbi_chat.sso.test_exchange import ORIGIN_A, ORIGIN_B, sso_source

MANAGER = "yonetici@ornek.test"
MEMBER = "saha1@ornek.test"
NEW = "yeni.kisi@ornek.test"


class TestChatManager(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		setattr(frappe.local, membership.SSO_REQUEST, False)
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		self.assertNotIn("System Manager", frappe.get_roles(MANAGER))
		self.channel_a = channel_id("a-sirketi-crm")
		self.channel_b = channel_id("b-sirketi-crm")

	# --- people ---

	def test_manager_opens_a_new_account_with_the_chat_role_only(self):
		frappe.set_user(MANAGER)
		people.invite_user(NEW, "Yeni", "Kişi", ["Test Helpdesk"], [self.channel_a])
		frappe.set_user("Administrator")
		user = frappe.get_doc("User", NEW)
		self.assertEqual({row.role for row in user.roles}, {"Raven User"})
		self.assertTrue(frappe.db.exists("Raven User", {"user": NEW}))
		self.assertTrue(frappe.db.exists("Raven Channel Member", {"channel_id": self.channel_a, "user_id": NEW}))

	def test_no_welcome_mail_is_tried_without_an_outgoing_account(self):
		frappe.set_user(MANAGER)
		before = frappe.db.count("Email Queue")
		people.invite_user(NEW, "Yeni", "Kişi")
		self.assertEqual(frappe.db.count("Email Queue"), before)

	def test_manager_adds_a_person_who_already_has_an_account(self):
		frappe.get_doc({"doctype": "User", "email": NEW, "first_name": "Eski", "send_welcome_email": 0}).insert()
		frappe.set_user(MANAGER)
		people.invite_user(NEW.upper(), "Başka", "Ad", ["Test Helpdesk"], [])
		self.assertIn("Raven User", frappe.get_roles(NEW))
		self.assertEqual(frappe.db.get_value("User", NEW, "first_name"), "Eski")

	def test_a_closed_account_is_not_opened_again(self):
		frappe.get_doc(
			{"doctype": "User", "email": NEW, "first_name": "Eski", "send_welcome_email": 0, "enabled": 0}
		).insert()
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.ValidationError):
			people.invite_user(NEW, "Eski")
		self.assertEqual(frappe.db.get_value("User", NEW, "enabled"), 0)

	def test_others_and_panel_sessions_cannot_open_accounts(self):
		frappe.set_user(MEMBER)
		with self.assertRaises(frappe.PermissionError):
			people.invite_user(NEW, "Yeni")
		frappe.set_user(MANAGER)
		setattr(frappe.local, membership.SSO_REQUEST, True)
		with self.assertRaises(frappe.PermissionError):
			people.invite_user(NEW, "Yeni")
		self.assertFalse(frappe.db.exists("User", NEW))

	def test_a_workspace_the_manager_cannot_edit_stops_before_the_account(self):
		frappe.get_doc(
			{"doctype": "Raven Workspace", "workspace_name": "Kapali Alan", "type": "Private"}
		).insert()
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.PermissionError):
			people.invite_user(NEW, "Yeni", None, ["Kapali Alan"])
		self.assertFalse(frappe.db.exists("User", NEW))

	def test_a_list_of_addresses_is_not_one_person(self):
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.ValidationError):
			people.invite_user(f"{NEW}, baska@ornek.test", "Yeni")
		self.assertFalse(frappe.db.exists("User", {"email": ["like", "%baska@ornek.test%"]}))

	def test_raven_uses_this_function(self):
		self.assertEqual(
			frappe.get_hooks("override_whitelisted_methods")["raven.api.raven_users.invite_user"][-1],
			"cronbi_chat.people.invite_user",
		)

	# --- sources ---

	def test_manager_edits_a_source_but_not_its_key(self):
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		frappe.set_user(MANAGER)
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.title = "Yeni ad"
		source.signing_key = "another-made-up-key-0123456789abcdef"
		source.save()
		self.assertEqual(frappe.db.get_value("Cronbi Chat Source", "a-sirketi", "title"), "Yeni ad")
		stored = get_decrypted_password("Cronbi Chat Source", "a-sirketi", "signing_key")
		self.assertEqual(stored, KEY_A)

	def test_manager_does_not_see_the_key(self):
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		frappe.set_user(MANAGER)
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.apply_fieldlevel_read_permissions()
		self.assertFalse(source.get("signing_key"))
		with self.assertRaises(frappe.PermissionError):
			frappe.client.get_password("Cronbi Chat Source", "a-sirketi", "signing_key")

	def test_a_message_template_cannot_print_the_key(self):
		"""A chat manager may write templates in Raven. A template may call the methods of a record."""
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		frappe.set_user(MANAGER)
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		with self.assertRaises(frappe.PermissionError):
			source.get_password("signing_key")
		# Frappe refuses this inside a template. The record itself must not hold the key either.
		source.signing_key = "another-made-up-key-0123456789abcdef"
		source.validate()
		self.assertNotIn(KEY_A, frappe.as_json(source.as_dict()) + str(source.previous_signing_key))

	def test_a_panel_session_cannot_change_a_source(self):
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		frappe.set_user(MANAGER)
		setattr(frappe.local, membership.SSO_REQUEST, True)
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.title = "Panelden"
		with self.assertRaises(frappe.PermissionError):
			source.save()

	def test_manager_reads_the_addresses_but_does_not_change_them(self):
		"""The site sends signed questions to these addresses."""
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		frappe.set_user(MANAGER)
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.product_site_url = "https://baska.ornek.test"
		source.base_url = "https://baska.ornek.test"
		source.allowed_origins = "https://baska.ornek.test"
		source.product_link_origins = "https://baska.ornek.test"
		source.save()
		stored = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertNotIn("baska", frappe.as_json(stored.as_dict()))
		stored.apply_fieldlevel_read_permissions()
		self.assertEqual(stored.allowed_origins, ORIGIN_A)

	def test_manager_cannot_create_or_delete_a_source(self):
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		frappe.set_user(MANAGER)
		self.assertFalse(frappe.has_permission("Cronbi Chat Source", "create"))
		self.assertFalse(frappe.has_permission("Cronbi Chat Source", "delete", "a-sirketi"))
		frappe.set_user(MEMBER)
		self.assertFalse(frappe.has_permission("Cronbi Chat Source", "read", "a-sirketi"))

	def test_only_a_system_manager_shares_a_channel_between_two_panels(self):
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		sso_source("b-sirketi", KEY_B, ORIGIN_B, self.channel_b)

		def share(value):
			source = frappe.get_doc("Cronbi Chat Source", "b-sirketi")
			source.append("sso_channels", {"channel": self.channel_a, "shared": value})
			source.save()

		with self.assertRaises(frappe.ValidationError):
			share(0)
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.ValidationError):
			share(1)
		frappe.set_user("Administrator")
		share(1)
		frappe.set_user(MANAGER)
		source = frappe.get_doc("Cronbi Chat Source", "b-sirketi")
		source.title = "Ortak"
		source.save()
		self.assertEqual([row.shared for row in source.sso_channels], [0, 1])

	def test_an_approved_row_cannot_be_pointed_at_another_panels_channel(self):
		sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel_a)
		source = sso_source("b-sirketi", KEY_B, ORIGIN_B, self.channel_b)
		source.sso_channels[0].shared = 1
		source.save()
		frappe.set_user(MANAGER)
		source = frappe.get_doc("Cronbi Chat Source", "b-sirketi")
		source.sso_channels[0].channel = self.channel_a
		with self.assertRaises(frappe.ValidationError):
			source.save()

	# --- addresses ---

	def test_the_site_address_opens_raven(self):
		rule = frappe.get_hooks("website_redirects")[-1]
		self.assertTrue(re.match(rule["source"].strip("/ ") + "$", ""))
		self.assertFalse(re.match(rule["source"].strip("/ ") + "$", "login"))
		self.assertEqual((rule["target"], rule["redirect_http_status"]), ("/raven", 302))
		with self.assertRaises(frappe.Redirect):
			resolve_redirect("")

	def test_login_leads_to_raven(self):
		from frappe.website.utils import get_role_home_page_via_hooks

		for user in (MEMBER, MANAGER):
			frappe.set_user(user)
			self.assertEqual(get_role_home_page_via_hooks(), "raven")
