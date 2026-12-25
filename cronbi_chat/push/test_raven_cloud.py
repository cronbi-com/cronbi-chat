"""The chat owner connects the phone app's notifications without being a System Manager."""

from unittest.mock import patch

import frappe
import requests

from cronbi_chat.push import raven_cloud
from cronbi_chat.sso import membership
from cronbi_chat.test_owner import MANAGER, MEMBER, OWNER, OwnerTestCase

ANSWER = {"message": {"config": '{"projectId": "deneme"}', "vapid_public_key": "acik-anahtar"}}


class TestRavenCloud(OwnerTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.after_commit.reset()
		frappe.db.set_single_value(
			"Raven Settings",
			{"push_notification_service": "Frappe Cloud", "push_notification_api_key": "", "config": ""},
		)
		frappe.clear_document_cache("Raven Settings", "Raven Settings")
		self.queue = self.enterContext(patch.object(frappe, "enqueue"))

	def tearDown(self):
		setattr(frappe.local, membership.SSO_REQUEST, False)
		frappe.set_user("Administrator")
		super().tearDown()

	def connect(
		self, user: str, status: int = 200, answer=ANSWER, key: str = " anahtar ", secret: str = " gizli "
	):
		frappe.set_user(user)
		reply = frappe._dict(status_code=status, ok=200 <= status < 300, json=lambda: answer)
		effect = answer if isinstance(answer, Exception) else None
		with patch.object(raven_cloud.requests, "post", return_value=reply, side_effect=effect) as sent:
			try:
				return raven_cloud.connect(key, secret), sent
			finally:
				self.sent = sent
				frappe.set_user("Administrator")

	def settings(self):
		return frappe.get_single("Raven Settings")

	def test_the_owner_connects_the_site(self):
		answer, sent = self.connect(OWNER)
		self.assertIsNone(answer)
		settings = self.settings()
		self.assertEqual(settings.push_notification_service, "Raven")
		self.assertEqual(settings.push_notification_server_url, raven_cloud.SERVER)
		self.assertEqual(settings.push_notification_api_key, "anahtar")
		self.assertEqual(settings.get_password("push_notification_api_secret"), "gizli")
		self.assertEqual(settings.vapid_public_key, "acik-anahtar")
		self.assertTrue(sent.call_args.args[0].startswith("https://cloud.ravenchat.ai/"))
		self.assertFalse(sent.call_args.kwargs["allow_redirects"])
		self.assertEqual(sent.call_args.kwargs["auth"], ("anahtar", "gizli"))
		# Phones that signed in before the account existed are sent along.
		self.queue.assert_not_called()
		frappe.db.after_commit.run()
		self.assertIn("sync_users_tokens", str(self.queue.call_args))

	def test_a_stopped_queue_does_not_undo_the_connection(self):
		self.queue.side_effect = ConnectionError
		self.connect(OWNER)
		frappe.db.after_commit.run()
		self.assertEqual(self.settings().push_notification_service, "Raven")

	def test_the_secret_stays_out_of_every_log(self):
		self.connect(OWNER, secret="cok-gizli-deger")
		with self.assertRaises(frappe.ValidationError):
			self.connect(OWNER, status=500, secret="cok-gizli-deger")
		for doctype, field in (("Version", "data"), ("Error Log", "error"), ("Singles", "value")):
			with self.subTest(doctype=doctype):
				self.assertFalse(
					frappe.db.sql(f"select 1 from `tab{doctype}` where `{field}` like '%cok-gizli-deger%'")
				)

	def test_nobody_else_may(self):
		for user in (MANAGER, MEMBER, "Guest"):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.connect(user)
			self.sent.assert_not_called()

	def test_a_panel_session_may_not(self):
		setattr(frappe.local, membership.SSO_REQUEST, True)
		with self.assertRaises(frappe.PermissionError):
			self.connect(OWNER)
		self.sent.assert_not_called()

	def test_a_refused_key_changes_nothing(self):
		faults = [
			({"status": 401}, "accept the keys"),
			({"status": 403}, "accept the keys"),
			({"status": 417}, "refused this site"),
			({"status": 302}, "did not answer"),
			({"status": 500}, "did not answer"),
			({"answer": requests.ConnectionError()}, "did not answer"),
			({"answer": {"message": {}}}, "did not answer"),
			({"answer": {}}, "did not answer"),
			({"key": "anahtar“"}, "accept the keys"),
		]
		for fault, text in faults:
			with self.subTest(fault=fault), self.assertRaisesRegex(frappe.ValidationError, text):
				self.connect(OWNER, **fault)
			self.assertEqual(self.settings().push_notification_service, "Frappe Cloud")
			self.assertFalse(self.settings().push_notification_api_key)
		self.queue.assert_not_called()

	def test_both_keys_are_needed(self):
		for keys in ({"key": " "}, {"secret": ""}):
			with self.subTest(keys=keys), self.assertRaises(frappe.ValidationError):
				self.connect(OWNER, **keys)
			self.sent.assert_not_called()
