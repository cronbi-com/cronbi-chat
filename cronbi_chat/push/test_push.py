"""Browser notifications: the content is sealed, the right people hear of a message, and a fault stops no message."""

import json
from unittest.mock import patch

import frappe
import requests
from frappe.sessions import hash_sid

from cronbi_chat import accounts
from cronbi_chat.push import crypto, sender, subscriptions
from cronbi_chat.push.subscriptions import SETTINGS, SUBSCRIPTION
from cronbi_chat.sso import membership
from cronbi_chat.test_owner import MANAGER, MEMBER, OTHER, OWNER, OwnerTestCase

# The example of RFC 8291, appendix A.
RFC = {
	"text": b"When I grow up, I want to be a watermelon",
	"sender": "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw",
	"p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
	"auth": "BTBZMqHH6r4Tts7J_aSIgg",
	"salt": "DGv6ra1nlYgDCS1FRnbzlw",
	"sealed": "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8w"
	"EqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN",
}


class PushTestCase(OwnerTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete(SUBSCRIPTION)
		subscriptions.ensure_keys()
		self.enterContext(patch("raven.notification.push_disabled", return_value=False))
		self.enterContext(patch.object(frappe, "enqueue"))

	def tearDown(self):
		setattr(frappe.local, membership.SSO_REQUEST, False)
		super().tearDown()

	def browser(self, user: str, number: int = 1) -> str:
		before, endpoint = frappe.session.user, f"https://fcm.googleapis.com/fcm/send/{user}-{number}"
		frappe.set_user(user)
		subscriptions.subscribe(endpoint, RFC["p256dh"], RFC["auth"])
		self.sign_in(user)
		frappe.set_user(before)
		return endpoint

	def device(self, user: str, environment: str) -> None:
		"""A device that Raven's own service reaches. `db_insert` skips the call to that service."""
		frappe.get_doc(
			{"doctype": "Raven Push Token", "name": frappe.generate_hash(), "user": user,
				"environment": environment, "fcm_token": f"{user}-{environment}"}
		).db_insert()  # fmt: skip

	def sign_in(self, user: str) -> None:
		"""In a test the name of the person is the id of the session."""
		frappe.db.delete("Sessions", {"user": user})
		frappe.db.sql(
			"insert into tabSessions (user, sid, status, lastupdate) values (%s, %s, 'Active', now())",
			(user, hash_sid(user)),
		)

	def message(self, user: str, channel: str | None = None, **values):
		frappe.set_user(user)
		doc = frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": channel or self.channel, "text": "<p>Merhaba <b>ekip</b></p>",
				"message_type": "Text", **values}
		).insert()  # fmt: skip
		frappe.set_user("Administrator")
		return doc

	def deliver(self, doc, *answers) -> list:
		"""The requests that left the site. Without `answers` each push service says 201."""
		answers = iter(answers)

		def post(url, **kwargs):
			answer = next(answers, 201)
			if isinstance(answer, Exception):
				raise answer
			return frappe._dict(status_code=answer)

		with patch.object(sender.requests, "post", side_effect=post) as sent, patch.object(sender.time, "sleep"):
			sender.deliver(doc.name)
		return sent.call_args_list


class TestCrypto(PushTestCase):
	def test_the_example_of_the_rfc(self):
		sealed = crypto.encrypt(
			RFC["text"], RFC["p256dh"], RFC["auth"],
			salt=crypto.decode(RFC["salt"]), sender=crypto.private_key(RFC["sender"]),
		)  # fmt: skip
		self.assertEqual(crypto.encode(sealed), RFC["sealed"])

	def test_the_site_signs_for_one_push_service(self):
		import jwt

		public, private = crypto.new_key_pair()
		header = crypto.vapid_header("https://web.push.apple.com/abc", public, private, "https://chat.example")
		token = header.removeprefix("vapid t=").split(", k=")[0]
		claims = jwt.decode(
			token, crypto.browser_key(public), algorithms=["ES256"], audience="https://web.push.apple.com"
		)
		self.assertEqual(claims["sub"], "https://chat.example")
		self.assertTrue(header.endswith(public))


class TestSubscriptions(PushTestCase):
	def test_a_browser_belongs_to_the_person_who_is_signed_in_now(self):
		endpoint = "https://fcm.googleapis.com/fcm/send/ortak"
		for user in (MEMBER, OTHER):
			frappe.set_user(user)
			subscriptions.subscribe(endpoint, RFC["p256dh"], RFC["auth"])
		self.assertEqual(frappe.get_all(SUBSCRIPTION, pluck="user"), [OTHER])

	def test_a_browser_without_a_live_session_hears_nothing(self):
		"""Signing out, a session that ran out, a new password and a closed account all end the session."""
		self.browser(MANAGER)
		doc = self.message(MEMBER)
		self.assertEqual(len(self.deliver(doc)), 1)
		frappe.db.delete("Sessions", {"user": MANAGER})
		self.assertEqual(self.deliver(doc), [])
		self.assertEqual(frappe.db.count(SUBSCRIPTION), 0)

	def test_a_session_that_ran_out_is_no_session(self):
		"""Frappe removes its row up to a day later."""
		self.browser(MANAGER)
		frappe.db.set_value("Sessions", {"user": MANAGER}, "lastupdate", "2020-01-01", update_modified=False)
		self.assertEqual(self.deliver(self.message(MEMBER)), [])

	def test_a_session_of_somebody_else_does_not_count(self):
		self.browser(MANAGER)
		frappe.db.set_value("Sessions", {"user": MANAGER}, "user", OTHER, update_modified=False)
		self.assertEqual(self.deliver(self.message(MEMBER)), [])

	def test_a_manager_keeps_the_own_browser_after_closing_an_account(self):
		self.browser(MANAGER)
		frappe.set_user(MANAGER)
		accounts.close(OTHER)
		self.assertEqual(frappe.db.count(SUBSCRIPTION, {"user": MANAGER}), 1)

	def test_a_manager_turns_it_off_but_does_not_touch_the_keys(self):
		key = frappe.db.get_single_value(SETTINGS, "public_key")
		frappe.set_user(MANAGER)
		doc = frappe.get_doc(SETTINGS)
		doc.update({"enabled": 0, "public_key": "kotu", "private_key": "kotu"})
		doc.save()
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "enabled"), 0)
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "public_key"), key)
		self.assertNotEqual(frappe.get_single(SETTINGS).get_password("private_key"), "kotu")

	def test_only_the_push_services_of_browsers_are_called(self):
		frappe.set_user(MEMBER)
		for endpoint in (
			"http://fcm.googleapis.com/x", "https://127.0.0.1/x", "https://kotu.example/x",
			"https://fcm.googleapis.com.kotu.example/x", "https://fcm.googleapis.com:8000/x",
			"https://a@fcm.googleapis.com/x", "https://kotu.example/fcm.googleapis.com", "https://[", "",
			"https://fcm.googleapis.com/" + "x" * 1000,
		):  # fmt: skip
			with self.subTest(endpoint=endpoint[:60]), self.assertRaises(frappe.ValidationError):
				subscriptions.subscribe(endpoint, RFC["p256dh"], RFC["auth"])
		for endpoint in (
			"https://fcm.googleapis.com/fcm/send/a", "https://web.push.apple.com/a",
			"https://updates.push.services.mozilla.com/wpush/v2/a", "https://wns2-par02p.notify.windows.com/w/?token=a",
		):  # fmt: skip
			subscriptions.subscribe(endpoint, RFC["p256dh"], RFC["auth"])
		for p256dh, auth in (("kotu", RFC["auth"]), (RFC["p256dh"], "a"), (RFC["auth"], RFC["auth"])):
			with self.assertRaises(frappe.ValidationError):
				subscriptions.subscribe("https://web.push.apple.com/b", p256dh, auth)

	def test_a_person_keeps_ten_browsers(self):
		for number in range(subscriptions.MAX_PER_PERSON + 2):
			self.browser(MEMBER, number)
		self.assertEqual(frappe.db.count(SUBSCRIPTION, {"user": MEMBER}), subscriptions.MAX_PER_PERSON)

	def test_guests_and_panel_sessions_get_nothing(self):
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			subscriptions.settings()
		frappe.set_user(MEMBER)
		setattr(frappe.local, membership.SSO_REQUEST, True)
		with self.assertRaises(frappe.PermissionError):
			self.browser(MEMBER)

	def test_the_private_key_stays_on_the_site_and_does_not_change(self):
		key = frappe.db.get_single_value(SETTINGS, "public_key")
		subscriptions.ensure_keys()
		self.assertEqual(frappe.db.get_single_value(SETTINGS, "public_key"), key)
		frappe.set_user(MEMBER)
		self.assertEqual(subscriptions.settings(), {"key": key})
		private = frappe.get_single(SETTINGS).get_password("private_key")
		self.assertNotIn(private, frappe.get_single(SETTINGS).as_json())


class TestDelivery(PushTestCase):
	def test_the_others_of_the_channel_hear_of_a_message_and_the_writer_does_not(self):
		mine, others = self.browser(MEMBER), self.browser(MANAGER)
		outside = self.browser("destek1@ornek.test")
		calls = self.deliver(self.message(MEMBER))
		urls = [call.args[0] for call in calls]
		self.assertEqual(urls, [others])
		self.assertNotIn(mine, urls)
		self.assertNotIn(outside, urls)
		call = calls[0].kwargs
		self.assertNotIn(b"Merhaba", call["data"])
		self.assertFalse(call["allow_redirects"])
		self.assertEqual(call["headers"]["Content-Encoding"], "aes128gcm")

	def test_a_muted_channel_and_a_closed_account_stay_silent(self):
		self.browser(MANAGER)
		member = frappe.get_doc("Raven Channel Member", {"channel_id": self.channel, "user_id": MANAGER})
		member.db_set("muted", 1)
		frappe.cache.delete_value(f"raven:channel_members:{self.channel}")
		self.assertEqual(self.deliver(self.message(MEMBER)), [])
		member.db_set("muted", 0)
		frappe.cache.delete_value(f"raven:channel_members:{self.channel}")
		frappe.db.set_value("Raven User", MANAGER, "enabled", 0)
		self.assertEqual(self.deliver(self.message(MEMBER)), [])

	def test_what_the_notification_says(self):
		doc = self.message(MEMBER, text="<p>" + "uzun " * 200 + "</p>")
		content = sender.content_of(doc)
		self.assertIn("b-sirketi-crm", content["title"])
		self.assertLessEqual(len(content["body"]), sender.MAX_BODY_CHARS)
		self.assertEqual(content["tag"], self.channel)
		self.assertTrue(content["url"].endswith("/" + self.channel))
		self.assertLess(len(json.dumps(content).encode()), crypto.MAX_CONTENT_BYTES)

	def test_a_direct_message_names_the_person_only(self):
		from raven.api.raven_channel import create_direct_message_channel

		self.browser(MEMBER)
		frappe.set_user(OWNER)
		channel = create_direct_message_channel(MEMBER)
		doc = self.message(OWNER, channel)
		self.assertEqual(len(self.deliver(doc)), 1)
		content = sender.content_of(doc)
		self.assertEqual(content["title"], frappe.db.get_value("Raven User", OWNER, "full_name"))
		self.assertEqual(content["url"], f"/raven/dm-channel/{channel}".replace("@", "%40").replace(" ", "%20"))

	def test_a_browser_that_is_gone_is_forgotten_and_a_busy_service_is_tried_again(self):
		self.browser(MANAGER)
		doc = self.message(MEMBER)
		self.assertEqual(len(self.deliver(doc, 503, 201)), 2)
		self.assertEqual(len(self.deliver(doc, *[requests.Timeout()] * sender.TRIES)), sender.TRIES)
		self.assertEqual(frappe.db.count(SUBSCRIPTION), 1)
		frappe.db.set_value(SUBSCRIPTION, {}, "modified", "2026-01-01", update_modified=False)
		self.assertEqual(len(self.deliver(doc, 410)), 1)
		self.assertEqual(frappe.db.count(SUBSCRIPTION), 0)

	def test_a_new_browser_that_the_service_does_not_know_yet_is_tried_again_and_kept(self):
		"""Google was seen to answer 410 in the first second after a browser signed up."""
		self.browser(MANAGER)
		doc = self.message(MEMBER)
		self.assertEqual(len(self.deliver(doc, 410, 201)), 2)
		self.assertEqual(len(self.deliver(doc, *[410] * sender.TRIES)), sender.TRIES)
		self.assertEqual(frappe.db.count(SUBSCRIPTION), 1)

	def test_a_fault_here_never_stops_a_message(self):
		"""The queue is down, or the code is newer than the database."""
		frappe.enqueue.side_effect = ConnectionError
		sender._queue(self.message(MEMBER).name)
		with patch.object(sender, "is_on", side_effect=frappe.DoesNotExistError):
			self.assertTrue(self.message(MEMBER).name)

	def test_a_browser_still_hears_when_raven_serves_the_phones(self):
		"""Raven's account reaches the phone app. Without this the browser of the same person would go silent."""
		self.browser(MANAGER)
		frappe.db.set_single_value(
			"Raven Settings", {"push_notification_service": "Raven", "push_notification_api_key": "anahtar"}
		)
		frappe.clear_document_cache("Raven Settings", "Raven Settings")
		self.assertTrue(sender.is_on())
		doc = self.message(MEMBER)
		self.device(MANAGER, "Mobile")
		self.assertEqual(len(self.deliver(doc)), 1)
		# This person turned on Raven's own browser notification. Nobody wants two.
		self.device(MANAGER, "Web")
		self.assertEqual(self.deliver(doc), [])

	def test_it_stays_silent_when_it_is_off_or_raven_sends_its_own(self):
		def queued() -> int:
			with patch.object(sender, "_queue") as queue:
				frappe.db.after_commit.reset()
				self.message(MEMBER)
				frappe.db.after_commit.run()
			return queue.call_count

		frappe.db.set_single_value("Raven Settings", "push_notification_service", "Frappe Cloud")
		frappe.clear_document_cache("Raven Settings", "Raven Settings")
		self.assertEqual(queued(), 1)
		with patch.dict(frappe.conf, {"push_relay_server_url": "https://relay.example"}):
			self.assertEqual(queued(), 0)
		frappe.db.set_single_value(SETTINGS, "enabled", 0)
		self.assertEqual(queued(), 0)
