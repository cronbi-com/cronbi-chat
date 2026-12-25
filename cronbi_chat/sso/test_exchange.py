import json
import time
from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_to_date, get_datetime, now_datetime

from cronbi_chat.bridge import signature
from cronbi_chat.bridge.test_receiver import BOT, KEY_A, KEY_B, channel_id
from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import stored_key
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso import exchange, guard, membership

OLD_KEY = "old-test-key-for-company-a-0123456789abcd"  # noqa: S105 - made-up test value
ORIGIN_A = "https://panel.a-sirketi.example"
ORIGIN_B = "https://panel.b-sirketi.example"
USER_A = "destek1@ornek.test"
USER_B = "destek2@ornek.test"


def add_member(channel, user):
	member = frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": channel, "user_id": user})
	member.flags.ignore_system_message = True
	return member.insert(ignore_permissions=True)


def remove_member(channel, user):
	frappe.db.delete("Raven Channel Member", {"channel_id": channel, "user_id": user})


def join_workspace(user, workspace="Test Helpdesk"):
	if not frappe.db.exists("Raven Workspace Member", {"workspace": workspace, "user": user}):
		frappe.get_doc({"doctype": "Raven Workspace Member", "workspace": workspace, "user": user}).insert(
			ignore_permissions=True
		)


def sso_source(source_key, signing_key, origin, channel, **extra):
	if not frappe.db.exists("Raven Bot", BOT):
		frappe.get_doc({"doctype": "Raven Bot", "bot_name": BOT}).insert(ignore_permissions=True)
	if frappe.db.exists("Cronbi Chat Source", source_key):
		frappe.delete_doc("Cronbi Chat Source", source_key, force=True)
	values = {
		"doctype": "Cronbi Chat Source",
		"source_key": source_key,
		"enabled": 1,
		"base_url": origin,
		"signing_key": signing_key,
		"bot": BOT,
		"routes": [{"project": source_key, "channel": channel}],
		"sso_enabled": 1,
		"allowed_origins": origin,
		"sso_channels": [{"channel": channel}],
	}
	values.update(extra)
	return frappe.get_doc(values).insert(ignore_permissions=True)


def issue_request(email, request_id, source="a-sirketi", key=KEY_A, origin=ORIGIN_A, timestamp=None, **extra):
	body = {"purpose": "sso.issue", "request_id": request_id, "email": email, "origin": origin}
	body.update(extra)
	raw = json.dumps(body).encode()
	timestamp = timestamp or str(int(time.time()))
	headers = {
		signature.HEADER_SOURCE: source,
		signature.HEADER_TIMESTAMP: timestamp,
		signature.HEADER_EVENT_ID: request_id,
		signature.HEADER_SIGNATURE: signature.sign(key, source, timestamp, request_id, raw),
	}
	return headers, raw


class TestExchange(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		exchange.ensure_oauth_client()
		sso_source("a-sirketi", KEY_A, ORIGIN_A, channel_id("a-sirketi-crm"))
		sso_source("b-sirketi", KEY_B, ORIGIN_B, channel_id("b-sirketi-crm"))
		frappe.set_user("Guest")

	def issue(self, email=USER_A, request_id="r-1", **kwargs) -> dict:
		headers, raw = issue_request(email, request_id, **kwargs)
		return exchange.issue(headers, raw)

	def assert_issue_refused(self, status, code, email=USER_A, request_id="r-x", **kwargs):
		headers, raw = issue_request(email, request_id, **kwargs)
		with self.assertRaises(exchange.SSOError) as caught:
			exchange.issue(headers, raw)
		self.assertEqual((caught.exception.status, caught.exception.code), (status, code))

	def assert_redeem_refused(self, code, origin=ORIGIN_A, now=None):
		with self.assertRaises(exchange.SSOError) as caught:
			exchange.redeem(code, origin, now=now)
		self.assertEqual((caught.exception.status, caught.exception.code), (401, "invalid-code"))

	def test_code_then_session_for_the_listed_person(self):
		issued = self.issue()
		self.assertEqual(issued["expires_in"], exchange.CODE_LIFETIME_SECONDS)
		self.assertEqual(set(issued), {"code", "expires_in"})

		session = exchange.redeem(issued["code"], ORIGIN_A)

		self.assertEqual(session["user"], USER_A)
		self.assertEqual(session["expires_in"], exchange.SESSION_LIFETIME_SECONDS)
		self.assertEqual(set(session), {"access_token", "expires_in", "user"})
		token = frappe.db.get_value(
			"OAuth Bearer Token", session["access_token"], ["user", "status", "expires_in"], as_dict=True
		)
		self.assertEqual((token.user, token.status, token.expires_in), (USER_A, "Active", 3600))

	def test_code_works_once(self):
		before = frappe.db.count("OAuth Bearer Token", {"user": USER_A})
		code = self.issue()["code"]
		exchange.redeem(code, ORIGIN_A)
		self.assert_redeem_refused(code)
		self.assertEqual(frappe.db.count("OAuth Bearer Token", {"user": USER_A}), before + 1)

	def test_code_expires(self):
		code = self.issue()["code"]
		late = now_datetime() + timedelta(seconds=exchange.CODE_LIFETIME_SECONDS + 1)
		self.assert_redeem_refused(code, now=late)

	def test_code_is_bound_to_the_panel_address(self):
		code = self.issue()["code"]
		self.assert_redeem_refused(code, origin=ORIGIN_B)
		self.assert_redeem_refused(self.issue(request_id="r-bos")["code"], origin="")

	def test_failed_attempt_burns_the_code_and_is_logged(self):
		code = self.issue(request_id="r-yak")["code"]
		self.assert_redeem_refused(code, origin=ORIGIN_B)

		row = frappe.db.get_value(
			"Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-yak"}, ["status", "reason"], as_dict=True
		)
		self.assertEqual((row.status, row.reason), ("Refused", "bad-origin"))
		self.assert_redeem_refused(code, origin=ORIGIN_A)

		late_code = self.issue(request_id="r-gec")["code"]
		late = now_datetime() + timedelta(seconds=exchange.CODE_LIFETIME_SECONDS + 1)
		self.assert_redeem_refused(late_code, now=late)
		self.assertEqual(
			frappe.db.get_value("Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-gec"}, "reason"), "expired"
		)

	def test_session_token_is_stored_as_a_hash_on_the_log_row(self):
		token = exchange.redeem(self.issue(request_id="r-ozet")["code"], ORIGIN_A)["access_token"]
		row = frappe.db.get_value("Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-ozet"}, "*", as_dict=True)
		self.assertEqual(row.status, "Redeemed")
		self.assertTrue(row.token_hash)
		self.assertNotIn(token, frappe.as_json(row))

	def test_redeem_stops_if_the_oauth_client_is_missing(self):
		code = self.issue(request_id="r-istemci")["code"]
		frappe.db.delete("OAuth Client", {"app_name": exchange.OAUTH_CLIENT_NAME})
		with self.assertRaises(exchange.SSOError) as caught:
			exchange.redeem(code, ORIGIN_A)
		self.assertEqual((caught.exception.status, caught.exception.code), (503, "not-ready"))
		self.assertEqual(frappe.db.count("OAuth Client", {"app_name": exchange.OAUTH_CLIENT_NAME}), 0)

	def test_site_can_set_its_own_limit_per_person(self):
		with patch.dict(frappe.local.conf, {"cronbi_chat_sso_codes_per_person": 2}):
			self.issue(request_id="r-ayar-1")
			self.issue(request_id="r-ayar-2")
			self.assert_issue_refused(429, "too-many", request_id="r-ayar-3")
		with patch.dict(frappe.local.conf, {"cronbi_chat_sso_codes_per_person": "bozuk"}):
			self.assertEqual(exchange.codes_per_person(), exchange.MAX_CODES_PER_PERSON)
		with patch.dict(frappe.local.conf, {"cronbi_chat_sso_codes_per_person": 0}):
			self.assertEqual(exchange.codes_per_person(), exchange.MAX_CODES_PER_PERSON)

	def test_one_site_cannot_use_up_the_limit_of_another_site(self):
		frappe.set_user("Administrator")
		join_workspace(USER_A)
		add_member(channel_id("b-sirketi-crm"), USER_A)
		frappe.set_user("Guest")
		# The limit is pinned here: a developer site may have set its own number.
		with patch.dict(frappe.local.conf, {"cronbi_chat_sso_codes_per_person": 3}):
			for index in range(3):
				self.issue(request_id=f"r-a-{index}")

			self.assert_issue_refused(429, "too-many", request_id="r-a-son")
			self.assertIn("code", self.issue(request_id="r-b-1", source="b-sirketi", key=KEY_B, origin=ORIGIN_B))

	def test_unknown_code_is_refused(self):
		self.assert_redeem_refused("not-a-code")
		self.assert_redeem_refused("")

	def test_a_site_cannot_sign_in_a_person_of_another_site(self):
		before = frappe.db.count("OAuth Bearer Token", {"user": USER_B})
		self.assert_issue_refused(403, "not-allowed", email=USER_B)
		self.assertEqual(frappe.db.count("OAuth Bearer Token", {"user": USER_B}), before)

	def test_a_code_of_one_site_cannot_be_redeemed_from_another_site(self):
		code = self.issue()["code"]
		self.assert_redeem_refused(code, origin=ORIGIN_B)

	def test_address_outside_the_source_list_is_refused(self):
		self.assert_issue_refused(422, "bad-origin", origin="https://kotu-site.example")

	def test_person_without_an_account_gets_no_account(self):
		users_before = frappe.db.count("User")
		self.assert_issue_refused(403, "not-allowed", email="yeni-kisi@ornek.test")
		self.assertEqual(frappe.db.count("User"), users_before)

	def test_disabled_person_cannot_sign_in(self):
		frappe.db.set_value("User", USER_A, "enabled", 0)
		self.assert_issue_refused(403, "disabled")

	def test_person_disabled_after_the_code_cannot_redeem_it(self):
		code = self.issue()["code"]
		frappe.db.set_value("User", USER_A, "enabled", 0)
		self.assert_redeem_refused(code)

	def test_person_removed_from_the_channel_after_the_code_cannot_redeem_it(self):
		code = self.issue()["code"]
		remove_member(channel_id("a-sirketi-crm"), USER_A)
		self.assert_redeem_refused(code)

	def test_disabling_a_person_revokes_the_sessions(self):
		token = exchange.redeem(self.issue()["code"], ORIGIN_A)["access_token"]
		frappe.set_user("Administrator")
		user = frappe.get_doc("User", USER_A)
		user.enabled = 0
		user.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("OAuth Bearer Token", token, "status"), "Revoked")

	def test_site_admin_accounts_are_never_signed_in(self):
		frappe.set_user("Administrator")
		frappe.get_doc("User", USER_A).add_roles("System Manager")
		frappe.set_user("Guest")

		self.assert_issue_refused(403, "not-allowed", email=USER_A, request_id="r-adm-1")
		self.assert_issue_refused(403, "not-allowed", email="Administrator", request_id="r-adm-2")
		self.assert_issue_refused(403, "not-allowed", email="administrator", request_id="r-adm-3")

	def test_email_match_ignores_letter_case(self):
		issued = self.issue(email="Destek1@Ornek.TEST")
		self.assertEqual(exchange.redeem(issued["code"], ORIGIN_A)["user"], USER_A)

	def people(self, *rows):
		"""The site's own people list, for one test."""
		self.enterContext(patch.dict(frappe.local.conf, {"cronbi_chat_people": list(rows)}))

	def test_a_panel_that_still_sends_the_former_address_opens_the_moved_account(self):
		self.addCleanup(setattr, frappe.local, membership.SSO_REQUEST, False)
		self.people({"email": "Destek1@ornek.test", "former_email": "Eski@ornek.test"})
		token = exchange.redeem(self.issue(email="eski@Ornek.test")["code"], ORIGIN_A)
		self.assertEqual(token["user"], USER_A)
		# The log row holds the account, so the guard checks the right person on every request.
		row = frappe.db.get_value(exchange.LOG, {"request_key": "a-sirketi:r-1"}, "email")
		self.assertEqual(row, USER_A)
		self.assertEqual(guard.verdict("/api/method/raven.api.chat.x", token["access_token"]), "allow")

	def test_a_former_address_gives_no_right_the_account_does_not_have(self):
		self.people(
			{"email": USER_B, "former_email": "eski-b@ornek.test"},
			{"email": USER_A, "former_email": "eski-a@ornek.test"},
			{"email": "Administrator", "former_email": "eski-y@ornek.test"},
			{"email": "yok@ornek.test", "former_email": "eski-yok@ornek.test"},
		)
		for name in ("eski-b", "eski-y", "eski-yok", "hic-olmadi"):
			with self.subTest(name=name):
				self.assert_issue_refused(403, "not-allowed", email=f"{name}@ornek.test", request_id=f"r-{name}")
		frappe.db.set_value("User", USER_A, "enabled", 0)
		self.assert_issue_refused(403, "disabled", email="eski-a@ornek.test", request_id="r-kapali")

	def test_the_limit_counts_both_addresses_of_a_person_together(self):
		self.people({"email": USER_A, "former_email": "eski@ornek.test"})
		self.enterContext(patch.dict(frappe.local.conf, {"cronbi_chat_sso_codes_per_person": 2}))
		self.issue(request_id="r-s1")
		self.issue(email="eski@ornek.test", request_id="r-s2")
		self.assert_issue_refused(429, "too-many", email="eski@ornek.test", request_id="r-s3")

	def test_a_former_address_with_an_account_of_its_own_is_not_moved(self):
		self.people({"email": USER_A, "former_email": USER_B})
		self.assert_issue_refused(403, "not-allowed", email=USER_B)

	def test_a_former_address_given_to_a_new_person_does_not_open_the_old_account(self):
		# The new person has no account until the next migrate.
		self.people(
			{"email": USER_A, "former_email": "eski@ornek.test"},
			{"email": "Eski@ornek.test", "full_name": "Yeni"},
		)
		self.assert_issue_refused(403, "not-allowed", email="eski@ornek.test")

	def test_a_former_address_of_two_people_opens_neither(self):
		self.people(
			{"email": USER_A, "former_email": "eski@ornek.test"},
			{"email": "baska@ornek.test", "former_email": "eski@ornek.test"},
		)
		self.assert_issue_refused(403, "not-allowed", email="eski@ornek.test")

	def test_a_broken_people_list_refuses_and_does_not_fail(self):
		for number, rows in enumerate((["metin", None, {"former_email": 5}, {"former_email": "eski@ornek.test"}], {"a": 1}, 5)):
			with self.subTest(number=number), patch.dict(frappe.local.conf, {"cronbi_chat_people": rows}):
				self.assert_issue_refused(403, "not-allowed", email="eski@ornek.test", request_id=f"r-bozuk-{number}")
		with patch.dict(frappe.local.conf, {"cronbi_chat_people_file": "/yok/boyle-dosya.json"}):
			self.assert_issue_refused(403, "not-allowed", email="eski@ornek.test", request_id="r-bozuk-dosya")

	def test_same_signed_request_cannot_be_used_twice(self):
		headers, raw = issue_request(USER_A, "r-replay")
		exchange.issue(headers, raw)
		with self.assertRaises(exchange.SSOError) as caught:
			exchange.issue(headers, raw)
		self.assertEqual((caught.exception.status, caught.exception.code), (409, "replay"))
		# Counted by this request only: a developer site may hold rows of its own.
		self.assertEqual(frappe.db.count("Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-replay"}), 1)

	def test_wrong_signature_old_request_and_wrong_source_are_refused(self):
		self.assert_issue_refused(401, "unauthorized", key="not-the-key-0123456789abcdefghijkl")
		self.assert_issue_refused(401, "unauthorized", timestamp=str(int(time.time()) - 3600))
		self.assert_issue_refused(401, "unauthorized", source="b-sirketi")
		self.assert_issue_refused(401, "unauthorized", source="yok-boyle-kaynak")

	def test_source_with_sso_off_is_refused(self):
		frappe.db.set_value("Cronbi Chat Source", "a-sirketi", "sso_enabled", 0)
		self.assert_issue_refused(401, "unauthorized")

	def test_a_ticket_event_cannot_be_replayed_as_a_sign_in(self):
		self.assert_issue_refused(400, "invalid", purpose="ticket.created")
		raw = json.dumps({"request_id": "r-nop", "email": USER_A, "origin": ORIGIN_A}).encode()
		timestamp = str(int(time.time()))
		headers = {
			signature.HEADER_SOURCE: "a-sirketi",
			signature.HEADER_TIMESTAMP: timestamp,
			signature.HEADER_EVENT_ID: "r-nop",
			signature.HEADER_SIGNATURE: signature.sign(KEY_A, "a-sirketi", timestamp, "r-nop", raw),
		}
		with self.assertRaises(exchange.SSOError) as caught:
			exchange.issue(headers, raw)
		self.assertEqual(caught.exception.code, "invalid")

	def test_changing_the_key_keeps_the_old_one_for_a_while(self):
		new_key = "new-test-key-for-company-a-0123456789abcd"
		frappe.set_user("Administrator")
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.signing_key = new_key
		source.save(ignore_permissions=True)
		frappe.set_user("Guest")

		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertEqual(stored_key(source.name, "previous_signing_key"), KEY_A)
		self.assertGreater(get_datetime(source.previous_key_valid_until), now_datetime())
		self.assertIn("code", self.issue(request_id="r-old-1", key=KEY_A))
		self.assertIn("code", self.issue(request_id="r-new-1", key=new_key))

		frappe.db.set_value(
			"Cronbi Chat Source", "a-sirketi", "previous_key_valid_until", add_to_date(now_datetime(), hours=-1)
		)
		self.assert_issue_refused(401, "unauthorized", request_id="r-old-2", key=KEY_A)

	def test_expired_previous_key_is_removed_on_the_next_save(self):
		frappe.set_user("Administrator")
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.signing_key = "new-test-key-for-company-a-0123456789abcd"
		source.save(ignore_permissions=True)
		frappe.db.set_value(
			"Cronbi Chat Source", "a-sirketi", "previous_key_valid_until", add_to_date(now_datetime(), hours=-1)
		)

		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.previous_key_valid_until = add_to_date(now_datetime(), hours=2)
		source.save(ignore_permissions=True)

		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertFalse(stored_key(source.name, "previous_signing_key"))
		frappe.set_user("Guest")
		self.assert_issue_refused(401, "unauthorized", request_id="r-old-3", key=KEY_A)

	def test_previous_key_cannot_stay_valid_for_long(self):
		frappe.set_user("Administrator")
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.signing_key = "new-test-key-for-company-a-0123456789abcd"
		source.previous_key_valid_until = add_to_date(now_datetime(), days=30)
		with self.assertRaises(frappe.ValidationError):
			source.save(ignore_permissions=True)

	def test_source_rules_for_keys_and_addresses(self):
		frappe.set_user("Administrator")
		# A channel that no other source uses yet.
		channel = frappe.db.get_value(
			"Raven Channel", {"workspace": "Test Departmanlar", "channel_name": "dev"}, "name"
		)
		with self.assertRaises(frappe.ValidationError):
			sso_source("c-sirketi", "*" * 40, "https://panel.c-sirketi.example", channel)
		with self.assertRaises(frappe.ValidationError):
			sso_source("c-sirketi", KEY_A, "https://panel.c-sirketi.example", channel)
		for bad in ("http://panel.c-sirketi.example", "https://pänel.example", "https://panel.example./", "https://a.example/yol"):
			with self.assertRaises(frappe.ValidationError):
				sso_source("c-sirketi", "c-test-key-0123456789abcdefghijklmnop", "https://c.example", channel, allowed_origins=bad)
		source = sso_source(
			"c-sirketi", "c-test-key-0123456789abcdefghijklmnop", "https://c.example", channel,
			allowed_origins="https://Panel.C-Sirketi.example:443/\nhttp://panel.localhost:8530",
		)
		self.assertEqual(source.origins(), ["https://panel.c-sirketi.example", "http://panel.localhost:8530"])

	def test_refusals_are_logged_and_the_code_is_never_stored(self):
		self.assert_issue_refused(403, "not-allowed", email=USER_B, request_id="r-log-1")
		log = frappe.db.get_value(
			"Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-log-1"}, ["status", "reason", "email"], as_dict=True
		)
		self.assertEqual((log.status, log.reason, log.email), ("Refused", "not-allowed", USER_B))

		code = self.issue(request_id="r-log-2")["code"]
		row = frappe.db.get_value("Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-log-2"}, "*", as_dict=True)
		self.assertEqual(row.status, "Issued")
		self.assertNotIn(code, frappe.as_json(row))
		exchange.redeem(code, ORIGIN_A)
		self.assertEqual(
			frappe.db.get_value("Cronbi Chat SSO Code", {"request_key": "a-sirketi:r-log-2"}, "status"), "Redeemed"
		)

