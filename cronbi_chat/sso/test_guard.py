import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge.test_receiver import KEY_A, channel_id
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso import cors, exchange, guard, membership
from cronbi_chat.sso.test_exchange import ORIGIN_A, USER_A, issue_request, remove_member, sso_source

REDEEM = "/api/method/cronbi_chat.sso.exchange.redeem_code"
RAVEN = "/api/method/raven.api.raven_channel.get_all_channels"


class TestGuard(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		setattr(frappe.local, membership.SSO_REQUEST, False)
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		exchange.ensure_oauth_client()
		sso_source("a-sirketi", KEY_A, ORIGIN_A, channel_id("a-sirketi-crm"))
		headers, raw = issue_request(USER_A, "g-1")
		self.token = exchange.redeem(exchange.issue(headers, raw)["code"], ORIGIN_A)["access_token"]

	def test_chat_paths_are_allowed(self):
		for path in (
			RAVEN,
			"/api/v2/method/raven.api.raven_message.send_message",
			"/api/method/cronbi_chat.ai.ticket_summary.summarize_ticket",
			"/api/method/cronbi_chat.products.search.search",
			"/api/method/frappe.realtime.get_user_info",
			"/api/method/upload_file",
			"/files/resim.png",
			"/private/files/belge.pdf",
		):
			self.assertEqual(guard.verdict(path, self.token), "allow", path)

	def test_everything_else_is_denied(self):
		for path in (
			"/api/method/frappe.integrations.oauth2.authorize",
			"/api/method/frappe.integrations.oauth2.get_token",
			"/api/resource/User/" + USER_A,
			"/api/method/frappe.client.get_list",
			"/api/v2/method/frappe.client.get_list",
			"/api/method/frappe.auth.get_logged_user",
			"/api/method/frappe.core.doctype.user.user.generate_keys",
			"/api/method/raven.webhook/abc",
			"/api/method/raven.api.raven_channel.get_all_channels/../frappe.client.get",
			"/app",
			"/",
			"/raven",
		):
			self.assertEqual(guard.verdict(path, self.token), "deny", path)

	def test_no_other_function_hides_behind_an_allowed_path(self):
		"""Frappe runs `cmd` before it looks at the path, and `upload_file` runs the `method` it is given."""
		upload = "/api/method/upload_file"
		for path, form, answer in (
			(RAVEN, {"cmd": "frappe.client.get_list"}, "deny"),
			(upload, {"method": "frappe.client.get_list"}, "deny"),
			(upload, {"is_private": "1"}, "allow"),
			(RAVEN, {}, "allow"),
		):
			self.assertEqual(guard.verdict(path, self.token, form), answer, (path, form))

	def test_other_tokens_are_not_touched(self):
		other_client = frappe.db.get_value("OAuth Client", {"app_name": ["!=", exchange.OAUTH_CLIENT_NAME]}, "name")
		token = frappe.get_doc(
			{
				"doctype": "OAuth Bearer Token",
				"access_token": "baska-istemci-belirteci-0123456789",
				"client": other_client,
				"user": USER_A,
				"scopes": "all",
				"expires_in": 600,
				"status": "Active",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(guard.verdict("/api/resource/User/x", token.name), "pass")
		self.assertEqual(guard.verdict("/api/resource/User/x", "yok-boyle-belirtec"), "pass")

	def test_person_removed_from_the_channel_loses_the_session(self):
		remove_member(channel_id("a-sirketi-crm"), USER_A)
		self.assertEqual(guard.verdict(RAVEN, self.token), "deny")

	def test_source_switched_off_ends_its_sessions(self):
		frappe.db.set_value("Cronbi Chat Source", "a-sirketi", "sso_enabled", 0)
		self.assertEqual(guard.verdict(RAVEN, self.token), "deny")
		frappe.db.set_value("Cronbi Chat Source", "a-sirketi", {"sso_enabled": 1, "enabled": 0})
		self.assertEqual(guard.verdict(RAVEN, self.token), "deny")

	def test_person_disabled_in_raven_loses_the_session(self):
		frappe.db.set_value("Raven User", {"user": USER_A}, "enabled", 0)
		self.assertEqual(guard.verdict(RAVEN, self.token), "deny")

	def test_person_who_became_site_admin_loses_the_session(self):
		frappe.get_doc("User", USER_A).add_roles("System Manager")
		self.assertEqual(guard.verdict(RAVEN, self.token), "deny")

	def test_sso_client_cannot_start_another_login_flow(self):
		client = frappe.get_doc("OAuth Client", {"app_name": exchange.OAUTH_CLIENT_NAME})
		self.assertEqual(client.skip_authorization, 0)
		self.assertEqual(client.default_redirect_uri, exchange.OAUTH_REDIRECT)
		self.assertEqual(frappe.db.count("OAuth Client", {"app_name": exchange.OAUTH_CLIENT_NAME}), 1)
		exchange.ensure_oauth_client()
		self.assertEqual(frappe.db.count("OAuth Client", {"app_name": exchange.OAUTH_CLIENT_NAME}), 1)


class TestCors(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		setattr(frappe.local, membership.SSO_REQUEST, False)
		frappe.db.rollback()
		frappe.cache.delete_value(cors.ORIGINS_CACHE_KEY)

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		sso_source("a-sirketi", KEY_A, ORIGIN_A, channel_id("a-sirketi-crm"))
		frappe.cache.delete_value(cors.ORIGINS_CACHE_KEY)

	def allowed(self, origin=ORIGIN_A, path=RAVEN, method="GET", headers=None, cookies=None):
		return cors.should_allow(origin, path, method, headers or {}, cookies or {})

	def test_redeem_path_is_open_to_a_listed_address(self):
		self.assertTrue(self.allowed(path=REDEEM, method="POST"))
		self.assertTrue(self.allowed(path=REDEEM, method="OPTIONS"))

	def test_token_requests_are_open_to_a_listed_address(self):
		self.assertTrue(self.allowed(headers={"Authorization": "Bearer x"}))
		self.assertTrue(
			self.allowed(method="OPTIONS", headers={"Access-Control-Request-Headers": "content-type, Authorization"})
		)

	def test_plain_and_cookie_requests_stay_closed(self):
		self.assertFalse(self.allowed())
		self.assertFalse(self.allowed(method="OPTIONS", headers={"Access-Control-Request-Headers": "content-type"}))
		self.assertFalse(self.allowed(headers={"Authorization": "Bearer x"}, cookies={"sid": "abc123"}))
		self.assertFalse(self.allowed(path=REDEEM, method="POST", cookies={"sid": "abc123"}))
		self.assertTrue(self.allowed(path=REDEEM, method="POST", cookies={"sid": "Guest"}))

	def test_unknown_address_stays_closed(self):
		self.assertFalse(self.allowed(origin="https://kotu-site.example", path=REDEEM, method="POST"))
		self.assertFalse(self.allowed(origin="", path=REDEEM, method="POST"))

	def test_source_without_sso_opens_nothing(self):
		frappe.db.set_value("Cronbi Chat Source", "a-sirketi", "sso_enabled", 0)
		frappe.cache.delete_value(cors.ORIGINS_CACHE_KEY)
		self.assertFalse(self.allowed(path=REDEEM, method="POST"))
