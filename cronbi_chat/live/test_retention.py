"""The texts of live support stay three years, then they are gone for good.

Acceptance: nothing is deleted earlier. Afterwards no copy of a text, a name or a file is left,
and a line without personal data proves the deletion.
"""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_years, now_datetime

from cronbi_chat.live import cleanup, retention, service
from cronbi_chat.live.test_service import AGENT, CONVERSATION, LINK, LiveTestCase
from cronbi_chat.sso import membership

MANAGER = "yonetici@ornek.test"
SECRET = "Zeytinburnu"


class RetentionTestCase(LiveTestCase):
	def tearDown(self):
		setattr(frappe.local, membership.SSO_REQUEST, False)
		super().tearDown()

	def talk(self) -> tuple[str, str]:
		"""A conversation with an answer, a file and a message that somebody deleted by hand."""
		self.start(f"Adresim {SECRET}", name="Ayşe")
		row = self.conversation()
		self.agent_writes(f"<p>{SECRET} için baktık</p>")
		gone = self.agent_writes(f"<p>{SECRET} silinen yanıt</p>")
		frappe.set_user("Administrator")
		frappe.delete_doc("Raven Message", gone)
		self.file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{SECRET}.txt",
				"content": SECRET,
				"is_private": 1,
				"attached_to_doctype": "Raven Message",
				"attached_to_name": frappe.db.get_value("Raven Message", {"channel_id": row.thread}),
			}
		).insert(ignore_permissions=True)
		frappe.set_user("Guest")
		return row.name, row.thread

	def age(self, name: str, thread: str, when) -> None:
		frappe.db.set_value(CONVERSATION, name, "last_seen", when, update_modified=False)
		frappe.db.sql("update `tabRaven Message` set creation=%s where channel_id=%s", (when, thread))

	def traces(self) -> list[str]:
		"""Every table of the site that still holds the word."""
		found = []
		for doctype, field in (
			("Raven Message", "text"), ("Raven Message", "content"), ("Raven Message", "replied_message_details"),
			("Raven Channel", "last_message_details"), ("Deleted Document", "data"), ("Comment", "content"),
			("Version", "data"), ("File", "file_name"),
		):  # fmt: skip
			if frappe.db.exists(doctype, {field: ["like", f"%{SECRET}%"]}):
				found.append(f"{doctype}.{field}")
		return found


class TestRetention(RetentionTestCase):
	def test_the_owner_asked_for_three_years(self):
		self.assertGreaterEqual(retention.YEARS, 3)

	def test_after_a_month_only_the_link_to_the_browser_goes(self):
		name, thread = self.talk()
		before = frappe.db.count("Raven Message", {"channel_id": thread})
		self.age(name, thread, now_datetime() - timedelta(days=retention.BROWSER_DAYS + 1))
		cleanup.sweep()
		row = frappe.get_doc(CONVERSATION, name)
		self.assertEqual((row.status, row.token_hash, row.start_key, row.thread), ("Closed", None, None, thread))
		self.assertFalse(frappe.db.exists(LINK, {"conversation": name}))
		self.assertGreaterEqual(frappe.db.count("Raven Message", {"channel_id": thread}), before)

	def test_nothing_goes_before_three_years(self):
		name, thread = self.talk()
		self.age(name, thread, add_years(now_datetime(), -retention.YEARS) + timedelta(days=1))
		retention.apply()
		self.assertTrue(frappe.db.exists("Raven Channel", thread))
		self.assertNotEqual(frappe.db.get_value(CONVERSATION, name, "status"), "Deleted")

	def test_after_three_years_no_copy_is_left_but_the_proof(self):
		name, thread = self.talk()
		self.assertIn("Deleted Document.data", self.traces())
		self.age(name, thread, add_years(now_datetime(), -retention.YEARS) - timedelta(days=1))
		retention.apply()
		self.assertEqual(self.traces(), [])
		for doctype in ("Raven Message", "Raven Channel"):
			self.assertFalse(frappe.db.exists(doctype, thread))
		self.assertFalse(frappe.db.exists("Raven Channel Member", {"channel_id": thread}))
		row = frappe.get_doc(CONVERSATION, name)
		self.assertEqual((row.status, row.thread), ("Deleted", None))
		self.assertTrue(row.deleted_on and row.site and row.last_seen)
		first = row.deleted_on
		retention.apply()
		self.assertEqual(frappe.db.get_value(CONVERSATION, name, "deleted_on"), first)

	def test_the_name_of_a_file_deleted_by_hand_goes_too(self):
		name, thread = self.talk()
		frappe.set_user("Administrator")
		frappe.delete_doc("File", self.file.name)
		self.age(name, thread, add_years(now_datetime(), -retention.YEARS) - timedelta(days=1))
		retention.apply()
		self.assertEqual(self.traces(), [])

	def test_one_conversation_that_cannot_be_deleted_does_not_stop_the_others(self):
		old = add_years(now_datetime(), -retention.YEARS) - timedelta(days=1)
		names = []
		for number in range(2):
			self.start(f"Yazı {number}", ip=f"203.0.113.{20 + number}")
			row = self.conversation()
			self.age(row.name, row.thread, old - timedelta(days=5 - number))
			names.append((row.name, row.thread))
		real = retention._delete

		def broken(doctype, name):
			if name == names[0][1]:
				raise frappe.ValidationError
			real(doctype, name)

		with patch.object(retention, "_delete", side_effect=broken), patch.object(frappe, "log_error") as log:
			retention.apply()
			retention.apply()
		self.assertEqual(
			[frappe.db.get_value(CONVERSATION, row, "status") == "Deleted" for row, _ in names], [False, True]
		)
		# Not once a minute for ever.
		self.assertEqual(log.call_count, 1)

	def test_an_answer_written_later_counts_as_the_last_message(self):
		name, thread = self.talk()
		self.age(name, thread, add_years(now_datetime(), -retention.YEARS) - timedelta(days=9))
		self.agent_writes("<p>Sonradan yazdım</p>")
		retention.apply()
		self.assertTrue(frappe.db.exists("Raven Channel", thread))

	def test_a_thread_that_is_gone_already_does_not_stop_the_rest(self):
		name, thread = self.talk()
		old = add_years(now_datetime(), -retention.YEARS) - timedelta(days=1)
		self.age(name, thread, old)
		frappe.set_user("Administrator")
		frappe.delete_doc("Raven Channel", thread)
		self.start("İkinci", ip="203.0.113.9")
		second = self.conversation()
		self.age(second.name, second.thread, old)
		retention.apply()
		self.assertEqual({frappe.db.get_value(CONVERSATION, row, "status") for row in (name, second.name)}, {"Deleted"})
		self.assertFalse(frappe.db.exists("Raven Channel", second.thread))

	def test_the_texts_of_a_visitor_cannot_be_deleted_one_by_one(self):
		_name, thread = self.talk()
		channel = frappe.db.get_value("Raven Message", thread, "channel_id")
		text = frappe.db.get_value("Raven Message", {"channel_id": thread, "is_bot_message": 1})
		for target in (channel, thread):
			frappe.db.set_value("Raven Channel Member", {"channel_id": target, "user_id": MANAGER}, "is_admin", 1)
			frappe.cache.delete_value(f"raven:channel_members:{target}")
		frappe.set_user(MANAGER)
		for message in (thread, text):
			with self.subTest(message=message), self.assertRaises(frappe.PermissionError):
				frappe.delete_doc("Raven Message", message)

	def test_a_channel_with_conversations_cannot_be_deleted(self):
		name, thread = self.talk()
		channel = frappe.db.get_value("Raven Message", thread, "channel_id")
		frappe.set_user("Administrator")
		frappe.get_doc("User", MANAGER).add_roles("Cronbi Chat Owner")
		self.assertFalse(frappe.has_permission("Raven Channel", "delete", channel, user=MANAGER))
		frappe.set_user(MANAGER)
		with self.assertRaises(frappe.PermissionError):
			frappe.delete_doc("Raven Workspace", frappe.db.get_value("Raven Channel", channel, "workspace"))
		frappe.set_user("Administrator")
		retention.delete_now(name)
		self.assertTrue(frappe.has_permission("Raven Channel", "delete", channel, user=MANAGER))

	def test_nobody_deletes_the_thread_by_hand_before_that(self):
		"""Raven would leave its files behind, and the texts must stay for three years."""
		_name, thread = self.talk()
		for user in (AGENT, MANAGER):
			frappe.set_user(user)
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				frappe.delete_doc("Raven Channel", thread)
		self.assertTrue(frappe.db.exists("Raven Channel", thread))


class TestDeletionOnRequest(RetentionTestCase):
	def test_a_manager_deletes_one_conversation_at_once(self):
		name, _thread = self.talk()
		frappe.set_user(MANAGER)
		retention.delete_now(name)
		self.assertEqual(self.traces(), [])
		with self.assertRaises(frappe.ValidationError):
			retention.delete_now(name)

	def test_a_request_that_was_waiting_writes_nothing_afterwards(self):
		"""The visitor's request found its conversation, then a manager deleted the texts."""
		answer = self.start(f"Adresim {SECRET}")
		row = self.conversation()
		found = service._conversation_of

		def deleted_meanwhile(site, data):
			conversation = found(site, data)
			frappe.set_user(MANAGER)
			retention.delete_now(row.name)
			frappe.set_user("Guest")
			return conversation

		with patch.object(service, "_conversation_of", side_effect=deleted_meanwhile):
			self.assert_refused(410, "gone", "send", token=answer["token"], text=SECRET, client_id=self.key())
		self.assertEqual(self.traces(), [])
		self.assertEqual(frappe.db.get_value(CONVERSATION, row.name, "status"), "Deleted")

	def test_closing_does_not_hide_a_deletion(self):
		answer = self.start(f"Adresim {SECRET}")
		row = self.conversation()
		found = service._conversation_of

		def deleted_meanwhile(site, data):
			conversation = found(site, data)
			frappe.set_user(MANAGER)
			retention.delete_now(row.name)
			frappe.set_user("Guest")
			return conversation

		with patch.object(service, "_conversation_of", side_effect=deleted_meanwhile):
			self.call("close", token=answer["token"])
		self.assertEqual(frappe.db.get_value(CONVERSATION, row.name, "status"), "Deleted")

	def test_others_and_panel_sessions_cannot(self):
		name, thread = self.talk()
		frappe.set_user(AGENT)
		with self.assertRaises(frappe.PermissionError):
			retention.delete_now(name)
		frappe.set_user(MANAGER)
		setattr(frappe.local, membership.SSO_REQUEST, True)
		with self.assertRaises(frappe.PermissionError):
			retention.delete_now(name)
		self.assertTrue(frappe.db.exists("Raven Channel", thread))

	def test_the_proof_cannot_be_deleted_by_hand(self):
		name, _thread = self.talk()
		frappe.set_user(MANAGER)
		self.assertTrue(frappe.has_permission(CONVERSATION, "read", name))
		self.assertFalse(frappe.has_permission(CONVERSATION, "delete", name))
