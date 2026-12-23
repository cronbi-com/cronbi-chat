import json
import time
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge import receiver, signature
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config

KEY_A = "test-key-for-company-a-0123456789abcdef"  # noqa: S105 - made-up values used only in tests
KEY_B = "test-key-for-company-b-0123456789abcdef"  # noqa: S105
BOT = "Destek Bildirimi Test"


def channel_id(name: str) -> str:
	return frappe.db.get_value("Raven Channel", {"workspace": "Test Helpdesk", "channel_name": name}, "name")


def ensure_source(source_key: str, signing_key: str, base_url: str, project: str, channel: str, enabled=1):
	if not frappe.db.exists("Raven Bot", BOT):
		frappe.get_doc({"doctype": "Raven Bot", "bot_name": BOT}).insert(ignore_permissions=True)
	if frappe.db.exists("Cronbi Chat Source", source_key):
		frappe.delete_doc("Cronbi Chat Source", source_key, force=True)
	frappe.get_doc(
		{
			"doctype": "Cronbi Chat Source",
			"source_key": source_key,
			"title": source_key,
			"enabled": enabled,
			"base_url": base_url,
			"signing_key": signing_key,
			"bot": BOT,
			"routes": [{"project": project, "channel": channel}],
		}
	).insert(ignore_permissions=True)


def event(event_id: str, type_: str = "ticket.created", **overrides) -> dict:
	body = {
		"event_id": event_id,
		"type": type_,
		"project": "a-projesi",
		"occurred_at": "2026-12-23T14:00:00+03:00",
		"ticket": {
			"code": "TLP-0001",
			"subject": "Fatura adresi yanlış",
			"status": "Açık",
			"url": "https://a-sirketi.example/panel/crm/destek/TLP-0001",
		},
		"customer": {"name": "Örnek Müşteri"},
	}
	body.update(overrides)
	return body


def signed(body: dict, source: str = "a-sirketi", key: str = KEY_A, timestamp: str | None = None):
	raw = json.dumps(body, ensure_ascii=False).encode()
	timestamp = timestamp or str(int(time.time()))
	headers = {
		signature.HEADER_SOURCE: source,
		signature.HEADER_TIMESTAMP: timestamp,
		signature.HEADER_EVENT_ID: body.get("event_id", ""),
		signature.HEADER_SIGNATURE: signature.sign(key, source, timestamp, body.get("event_id", ""), raw),
	}
	return headers, raw


def messages_in(channel: str) -> list[dict]:
	return frappe.get_all(
		"Raven Message",
		{"channel_id": channel, "message_type": "Text"},
		["name", "text", "is_bot_message", "is_thread"],
		order_by="creation asc",
	)


class TestReceiver(IntegrationTestCase):
	def tearDown(self):
		# Each test starts from a clean site: nothing a test wrote is kept.
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		self.channel_a = channel_id("a-sirketi-crm")
		self.channel_b = channel_id("b-sirketi-crm")
		ensure_source("a-sirketi", KEY_A, "https://a-sirketi.example", "a-projesi", self.channel_a)
		ensure_source("b-sirketi", KEY_B, "https://b-sirketi.example", "b-projesi", self.channel_b)

	def post(self, body: dict, **kwargs) -> dict:
		headers, raw = signed(body, **kwargs)
		return receiver.handle(headers, raw)

	def assert_rejected(self, status: int, code: str, headers: dict, raw: bytes):
		with self.assertRaises(receiver.BridgeError) as caught:
			receiver.handle(headers, raw)
		self.assertEqual(caught.exception.status, status)
		self.assertEqual(caught.exception.code, code)

	def test_new_ticket_is_posted_to_the_mapped_channel(self):
		result = self.post(event("e-100"))

		self.assertEqual(result["status"], "posted")
		posted = messages_in(self.channel_a)
		self.assertEqual(len(posted), 1)
		self.assertEqual(posted[0]["is_bot_message"], 1)
		self.assertIn("TLP-0001", posted[0]["text"])
		self.assertIn("Fatura adresi yanlış", posted[0]["text"])
		self.assertIn('href="https://a-sirketi.example/panel/crm/destek/TLP-0001"', posted[0]["text"])
		self.assertEqual(messages_in(self.channel_b), [])

	def test_same_event_twice_posts_once(self):
		first = self.post(event("e-200"))
		second = self.post(event("e-200"))

		self.assertEqual(first["status"], "posted")
		self.assertEqual(second["status"], "duplicate")
		self.assertEqual(second["message"], first["message"])
		self.assertEqual(len(messages_in(self.channel_a)), 1)

	def test_follow_up_events_go_into_the_ticket_thread(self):
		root = self.post(event("e-300"))["message"]
		self.post(event("e-301", "ticket.customer_message", text="Adresi düzeltir misiniz?"))
		self.post(event("e-302", "ticket.assigned", assignee={"name": "Cem Destek"}))
		self.post(event("e-303", "ticket.status_changed"))

		self.assertEqual(len(messages_in(self.channel_a)), 1)
		replies = messages_in(root)
		self.assertEqual(len(replies), 3)
		self.assertIn("Adresi düzeltir misiniz?", replies[0]["text"])
		self.assertIn("Cem Destek", replies[1]["text"])
		self.assertIn("Açık", replies[2]["text"])

	def test_first_event_of_an_old_ticket_still_gets_a_root_message(self):
		self.post(event("e-400", "ticket.customer_message", text="Merhaba"))

		posted = messages_in(self.channel_a)
		self.assertEqual(len(posted), 1)
		self.assertIn("TLP-0001", posted[0]["text"])
		self.assertEqual(len(messages_in(posted[0]["name"])), 1)

	def test_wrong_signature_is_rejected(self):
		headers, raw = signed(event("e-500"), key="not-the-key")
		self.assert_rejected(401, "unauthorized", headers, raw)
		self.assertEqual(messages_in(self.channel_a), [])

	def test_changed_body_is_rejected(self):
		headers, raw = signed(event("e-510"))
		self.assert_rejected(401, "unauthorized", headers, raw.replace(b"TLP-0001", b"TLP-9999"))

	def test_old_timestamp_is_rejected(self):
		headers, raw = signed(event("e-520"), timestamp=str(int(time.time()) - 3600))
		self.assert_rejected(401, "unauthorized", headers, raw)

	def test_unknown_and_disabled_sources_look_the_same(self):
		headers, raw = signed(event("e-530"), source="yok-boyle-kaynak")
		self.assert_rejected(401, "unauthorized", headers, raw)

		ensure_source("a-sirketi", KEY_A, "https://a-sirketi.example", "a-projesi", self.channel_a, enabled=0)
		headers, raw = signed(event("e-531"))
		self.assert_rejected(401, "unauthorized", headers, raw)

	def test_a_source_cannot_post_into_another_source_project(self):
		headers, raw = signed(event("e-600", project="b-projesi"))
		self.assert_rejected(422, "no-route", headers, raw)
		self.assertEqual(messages_in(self.channel_a), [])
		self.assertEqual(messages_in(self.channel_b), [])

	def test_link_outside_the_source_address_is_rejected(self):
		body = event("e-610")
		body["ticket"]["url"] = "https://kotu-site.example/panel/crm/destek/TLP-0001"
		headers, raw = signed(body)
		self.assert_rejected(422, "bad-link", headers, raw)

		body["ticket"]["url"] = "https://a-sirketi.example.kotu-site.example/x"
		headers, raw = signed(body)
		self.assert_rejected(422, "bad-link", headers, raw)

	def test_changed_event_id_header_is_rejected(self):
		headers, raw = signed(event("e-620"))
		headers[signature.HEADER_EVENT_ID] = "e-621"
		self.assert_rejected(401, "unauthorized", headers, raw)

	def test_validly_signed_body_with_another_event_id_is_invalid(self):
		raw = json.dumps(event("e-622")).encode()
		timestamp = str(int(time.time()))
		headers = {
			signature.HEADER_SOURCE: "a-sirketi",
			signature.HEADER_TIMESTAMP: timestamp,
			signature.HEADER_EVENT_ID: "e-623",
			signature.HEADER_SIGNATURE: signature.sign(KEY_A, "a-sirketi", timestamp, "e-623", raw),
		}
		self.assert_rejected(400, "invalid", headers, raw)

	def test_request_signed_by_one_source_cannot_be_sent_as_another(self):
		# Both sources hold one key here, written past the form's own check.
		# The signature must still name its source.
		from frappe.utils.password import set_encrypted_password

		set_encrypted_password("Cronbi Chat Source", "b-sirketi", KEY_A, "signing_key")
		frappe.db.set_value("Cronbi Chat Route", {"parent": "b-sirketi"}, "project", "a-projesi")
		headers, raw = signed(event("e-624"))
		headers[signature.HEADER_SOURCE] = "b-sirketi"
		self.assert_rejected(401, "unauthorized", headers, raw)

	def test_non_ascii_signature_is_a_plain_refusal(self):
		headers, raw = signed(event("e-625"))
		headers[signature.HEADER_SIGNATURE] = "v1=\xff"
		self.assert_rejected(401, "unauthorized", headers, raw)

	def test_wrong_field_types_are_invalid_not_a_crash(self):
		for index, change in enumerate(
			({"text": 123}, {"customer": "ad"}, {"assignee": ["x"]}, {"project": "a:b"}, {"event_id": "x" * 200})
		):
			body = event(f"e-63{index}")
			body.update(change)
			headers, raw = signed(body)
			self.assert_rejected(400, "invalid", headers, raw)

		body = event("e-639")
		body["ticket"]["status"] = 5
		headers, raw = signed(body)
		self.assert_rejected(400, "invalid", headers, raw)

	def test_too_large_body_is_rejected(self):
		headers, raw = signed(event("e-640", text="a" * (70 * 1024)))
		self.assert_rejected(413, "too-large", headers, raw)

	def test_link_with_parent_path_or_userinfo_is_rejected(self):
		ensure_source("a-sirketi", KEY_A, "https://a-sirketi.example/panel", "a-projesi", self.channel_a)
		for index, url in enumerate(
			(
				"https://a-sirketi.example/panel/../admin",
				"https://a-sirketi.example@kotu-site.example/panel/x",
				"https://a-sirketi.example:8443/panel/x",
				"javascript:alert(1)",
				"https://a-sirketi.example/panel-kotu/x",
				"https://a-sirketi.example/panel/%2e%2e/admin",
				"https://a-sirketi.example/panel/..%2fadmin",
				"https://a-sirketi.example/panel\\..\\admin",
			)
		):
			body = event(f"e-65{index}")
			body["ticket"]["url"] = url
			headers, raw = signed(body)
			self.assert_rejected(422, "bad-link", headers, raw)

	def test_every_sender_field_is_escaped(self):
		mark = '<img src=x onerror=alert(1)>'
		root = self.post(event("e-660", customer={"name": mark}))["message"]
		self.post(event("e-661", "ticket.customer_message", text=mark))
		self.post(event("e-662", "ticket.agent_reply", actor={"name": mark}, text="tamam"))
		self.post(event("e-663", "ticket.assigned", assignee={"name": mark}))
		body = event("e-664", "ticket.status_changed")
		body["ticket"]["status"] = mark
		self.post(body)

		texts = [frappe.db.get_value("Raven Message", root, "text")] + [row["text"] for row in messages_in(root)]
		self.assertEqual(len(texts), 5)
		for text in texts:
			self.assertNotIn("<img", text)
			self.assertIn("&lt;img", text)

	def test_guest_request_posts_and_threads(self):
		frappe.set_user("Guest")
		root = self.post(event("e-670"))["message"]
		self.post(event("e-671", "ticket.customer_message", text="Merhaba"))
		frappe.set_user("Administrator")

		self.assertEqual(len(messages_in(self.channel_a)), 1)
		self.assertEqual(len(messages_in(root)), 1)

	def test_thread_started_by_a_person_is_reused(self):
		from raven.api.threads import create_thread

		root = self.post(event("e-680"))["message"]
		frappe.set_user("yonetici@ornek.test")
		create_thread(root)
		frappe.set_user("Administrator")

		self.post(event("e-681", "ticket.customer_message", text="Merhaba"))
		self.post(event("e-682", "ticket.status_changed"))

		self.assertEqual(len(messages_in(root)), 2)

	def test_changed_route_moves_the_ticket_to_the_new_channel(self):
		self.post(event("e-690"))
		ensure_source("a-sirketi", KEY_A, "https://a-sirketi.example", "a-projesi", self.channel_b)

		self.post(event("e-691", "ticket.customer_message", text="Yeni kanala gitmeli"))

		self.assertEqual(len(messages_in(self.channel_a)), 1)
		in_new_channel = messages_in(self.channel_b)
		self.assertEqual(len(in_new_channel), 1)
		self.assertIn("TLP-0001", in_new_channel[0]["text"])
		self.assertIn("Yeni kanala gitmeli", messages_in(in_new_channel[0]["name"])[0]["text"])

	def test_deleted_root_message_gets_a_new_root(self):
		root = self.post(event("e-700a"))["message"]
		frappe.delete_doc("Raven Message", root, force=True, ignore_permissions=True)

		self.post(event("e-701a", "ticket.customer_message", text="Hâlâ bekliyorum"))

		roots = messages_in(self.channel_a)
		self.assertEqual(len(roots), 1)
		self.assertNotEqual(roots[0]["name"], root)
		self.assertEqual(len(messages_in(roots[0]["name"])), 1)

	def test_concurrent_copy_of_the_same_event_is_a_duplicate(self):
		first = self.post(event("e-710"))
		real = frappe.db.get_value

		def lookup(doctype, *args, **kwargs):
			if doctype == "Cronbi Chat Event" and not getattr(lookup, "called", False):
				lookup.called = True
				return None  # the other copy has not committed yet
			return real(doctype, *args, **kwargs)

		with patch.object(frappe.db, "get_value", side_effect=lookup):
			second = self.post(event("e-710"))

		self.assertEqual(second["status"], "duplicate")
		self.assertEqual(second["message"], first["message"])
		self.assertEqual(len(messages_in(self.channel_a)), 1)

	def test_unknown_event_type_is_rejected(self):
		headers, raw = signed(event("e-630", "ticket.deleted"))
		self.assert_rejected(400, "invalid", headers, raw)

	def test_html_in_customer_text_is_escaped(self):
		self.post(event("e-700", ticket={
			"code": "TLP-0002",
			"subject": "<script>alert(1)</script>",
			"status": "Açık",
			"url": "https://a-sirketi.example/panel/crm/destek/TLP-0002",
		}))

		text = messages_in(self.channel_a)[0]["text"]
		self.assertNotIn("<script>", text)
		self.assertIn("&lt;script&gt;", text)

	def test_turkish_site_gets_turkish_labels(self):
		# The language comes from the site setting, not from the caller's request.
		frappe.db.set_single_value("System Settings", "language", "tr")
		with patch.object(frappe.local, "lang", "en"):
			root = self.post(event("e-900"))["message"]
			self.post(event("e-901", "ticket.customer_message", text="Merhaba"))
			self.post(event("e-902", "ticket.assigned", assignee={"name": "Cem Destek"}))
			self.post(event("e-903", "ticket.status_changed"))

		root_text = frappe.db.get_value("Raven Message", root, "text")
		self.assertIn("Yeni destek talebi: TLP-0001", root_text)
		self.assertIn("Müşteri: Örnek Müşteri", root_text)
		self.assertIn("Talebi panelde açın", root_text)
		replies = [row["text"] for row in messages_in(root)]
		self.assertIn("Müşteri yeni mesaj yazdı.", replies[0])
		self.assertIn("Talep Cem Destek kişisine atandı.", replies[1])
		self.assertIn("Talebin durumu “Açık” oldu.", replies[2])

	def test_same_ticket_code_in_two_sources_gets_two_threads(self):
		self.post(event("e-800"))
		body = event("e-800", project="b-projesi")
		body["ticket"]["url"] = "https://b-sirketi.example/panel/crm/destek/TLP-0001"
		self.post(body, source="b-sirketi", key=KEY_B)

		self.assertEqual(len(messages_in(self.channel_a)), 1)
		self.assertEqual(len(messages_in(self.channel_b)), 1)
