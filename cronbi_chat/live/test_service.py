import json
from datetime import datetime, timedelta
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime

from cronbi_chat.bridge.test_receiver import KEY_A, channel_id
from cronbi_chat.live import cleanup, limits, messages, service
from cronbi_chat.setup import live_sites, structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso.test_exchange import ORIGIN_A, sso_source

BOT = "Canlı Destek Test"
ORIGIN = "https://a-sitesi.example"
OTHER_ORIGIN = "https://b-sitesi.example"
AGENT = "destek1@ornek.test"  # full name in the example structure: Cem Destek
SITE = "Cronbi Chat Live Site"
CONVERSATION = "Cronbi Chat Live Conversation"
LINK = "Cronbi Chat Live Message"


def live_site(site_key: str, channel: str, origin: str, **values):
	if not frappe.db.exists("Raven Bot", BOT):
		frappe.get_doc({"doctype": "Raven Bot", "bot_name": BOT}).insert(ignore_permissions=True)
	return frappe.get_doc(
		{
			"doctype": SITE,
			"site_key": site_key,
			"title": site_key.upper(),
			"enabled": 1,
			"channel": channel,
			"bot": BOT,
			"allowed_origins": origin,
			"privacy_url": f"{origin}/gizlilik",
			"welcome_text": "Merhaba.",
			**values,
		}
	).insert(ignore_permissions=True)


class LiveTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		self.channel = channel_id("a-sirketi-crm")
		self.site = live_site("test-a", self.channel, ORIGIN)
		live_site("test-b", channel_id("b-sirketi-crm"), OTHER_ORIGIN)
		limits.forget_all()
		# A test must not commit. The order of the commits is tested on its own.
		self.commits = self.enterContext(patch.object(service, "_new_transaction"))
		self.counter = 0
		frappe.set_user("Guest")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_document_cache(SITE, "test-a")
		limits.forget_all()

	def call(self, action: str, origin: str = ORIGIN, ip: str = "203.0.113.7", **body) -> dict:
		body.setdefault("site", "test-a")
		return service.handle(action, origin, json.dumps(body).encode(), ip)

	def key(self) -> str:
		self.counter += 1
		return f"deneme-anahtari-{self.counter:08d}"

	def start(self, text: str = "Merhaba, kargom nerede?", **body) -> dict:
		return self.call("start", text=text, client_id=self.key(), **body)

	def send(self, token: str, text: str, **body) -> dict:
		return self.call("send", token=token, text=text, **{"client_id": self.key(), **body})

	def assert_refused(self, status: int, code: str, action: str, **body):
		with self.assertRaises(service.LiveError) as caught:
			self.call(action, **body)
		self.assertEqual((caught.exception.status, caught.exception.code), (status, code))

	def conversation(self):
		return frappe.get_last_doc(CONVERSATION)

	def agent_writes(self, html: str, **values) -> str:
		"""A person writes in the thread through Raven's own rules."""
		thread = self.conversation().thread
		frappe.set_user(AGENT)
		doc = frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": thread, "text": html, "message_type": "Text", **values}
		).insert()
		frappe.set_user("Guest")
		return doc.name

	def thread_texts(self) -> list[str]:
		return frappe.get_all(
			"Raven Message",
			{"channel_id": self.conversation().thread, "message_type": "Text"},
			pluck="text",
			order_by="creation asc",
		)


def texts(state: dict) -> list[tuple[str, str]]:
	return [(m["from"], "".join(p["text"] for p in m["parts"])) for m in state["messages"]]


class TestConfig(LiveTestCase):
	def test_a_known_site_gets_its_public_settings_only(self):
		config = self.call("config")
		self.assertEqual(
			config,
			{
				"welcome": "Merhaba.",
				"privacy_url": f"{ORIGIN}/gizlilik",
				"open": True,
				"outside_hours": "",
				"max_text": service.MAX_TEXT_CHARS,
			},
		)

	def test_other_languages_get_the_english_sentence_or_nothing(self):
		self.assertEqual(self.call("config", lang="en")["welcome"], "")
		frappe.db.set_value(SITE, "test-a", "welcome_text_en", "Hello.")
		frappe.clear_document_cache(SITE, "test-a")
		self.assertEqual(self.call("config", lang="ar")["welcome"], "Hello.")
		self.assertEqual(self.call("config", lang="en")["privacy_url"], f"{ORIGIN}/gizlilik")

	def test_every_refusal_looks_the_same(self):
		for body in (
			{"origin": OTHER_ORIGIN},
			{"origin": ""},
			{"origin": "null"},
			{"origin": "https://["},
			{"origin": "https://a-sitesi.example.kotu.test"},
			{"origin": "http://a-sitesi.example"},
			{"site": "yok"},
			{"site": "TEST-A"},
			{"site": "test-b"},
			{"site": None},
			{"site": ["test-a"]},
		):
			with self.subTest(body):
				self.assert_refused(403, "unavailable", "config", **body)
				self.assert_refused(403, "unavailable", "start", text="x", client_id=self.key(), **body)

	def test_a_disabled_site_or_a_lost_channel_is_unavailable(self):
		token = self.start()["token"]
		for field, value in (("enabled", 0), ("channel", None)):
			before = self.site.get(field)
			frappe.db.set_value(SITE, "test-a", field, value)
			frappe.clear_document_cache(SITE, "test-a")
			self.assert_refused(403, "unavailable", "config")
			self.assert_refused(403, "unavailable", "poll", token=token)
			frappe.db.set_value(SITE, "test-a", field, before)
		frappe.clear_document_cache(SITE, "test-a")
		frappe.db.set_value("Raven Channel", self.channel, "type", "Public")
		self.assert_refused(403, "unavailable", "config")

	def test_working_hours(self):
		site = frappe.get_doc(SITE, "test-a")
		site.update({"open_days": "Monday to Friday", "opens_at": "09:00:00", "closes_at": "18:00:00"})
		self.assertTrue(site.is_open(datetime(2026, 12, 25, 9, 0)))  # Friday
		self.assertFalse(site.is_open(datetime(2026, 12, 25, 18, 0)))
		self.assertFalse(site.is_open(datetime(2026, 12, 26, 12, 0)))  # Saturday

	def test_saturday_can_be_shorter(self):
		frappe.set_user("Administrator")
		site = frappe.get_doc(SITE, "test-a").update(live_sites.HOURS)
		for day, hour, expected in (
			(25, 8, False), (25, 9, True), (25, 16, True), (25, 17, False),  # Friday
			(26, 8, False), (26, 9, True), (26, 12, True), (26, 13, False),  # Saturday
			(27, 10, False),  # Sunday
		):
			with self.subTest(day=day, hour=hour):
				self.assertEqual(site.is_open(datetime(2026, 12, day, hour)), expected)
		site.save()
		site.saturday_closes_at = None
		self.assertRaises(frappe.ValidationError, site.save)
		site.saturday_closes_at = "08:00:00"
		self.assertRaises(frappe.ValidationError, site.save)

	def test_the_hours_follow_the_clock_of_the_team(self):
		frappe.db.set_single_value("System Settings", "time_zone", "Asia/Kolkata")
		self.assertEqual(service.team_clock().hour, datetime.now(service.TEAM_ZONE).hour)


class TestStart(LiveTestCase):
	def test_first_message_opens_one_message_and_its_thread(self):
		state = self.start("Merhaba\nkargom <b>nerede</b>?", name="Ayşe", page=f"{ORIGIN}/urun/1?token=gizli#x")

		roots = frappe.get_all("Raven Message", {"channel_id": self.channel, "message_type": "Text"}, ["name", "text"])
		self.assertEqual(len(roots), 1)
		root = roots[0]
		self.assertIn("TEST-A", root.text)
		self.assertIn("Ayşe", root.text)
		self.assertIn(f"{ORIGIN}/urun/1", root.text)
		self.assertNotIn("gizli", root.text)
		self.assertEqual(self.conversation().thread, root.name)

		notice, first = self.thread_texts()
		self.assertIn("not:", notice)
		self.assertIn("&lt;b&gt;nerede&lt;/b&gt;", first)
		self.assertEqual(texts(state), [("visitor", "Merhaba\nkargom <b>nerede</b>?")])

	def test_agents_are_told_in_the_language_of_the_site(self):
		frappe.db.set_single_value("System Settings", "language", "tr")
		self.start()
		root = frappe.db.get_value("Raven Message", self.conversation().thread, "text")
		self.assertIn("Yeni canlı destek görüşmesi", root)
		self.assertIn("ziyaretçi görür", self.thread_texts()[0])

	def test_a_page_of_another_address_is_not_shown(self):
		for page in ("https://kotu.example/x", "javascript:alert(1)", "https://[", f"{ORIGIN}@kotu.example/", 5, "x" * 5000):
			self.start(page=page)
			root = frappe.db.get_value("Raven Message", self.conversation().thread, "text")
			self.assertNotIn("kotu", root)
			self.assertNotIn("<a", root)
			limits.forget_all()

	def test_the_people_of_the_channel_are_in_the_thread(self):
		self.start()
		people = frappe.get_all("Raven Channel Member", {"channel_id": self.conversation().thread}, pluck="user_id")
		self.assertIn(AGENT, people)
		self.assertNotIn("Guest", people)

	def test_the_token_is_stored_only_as_a_hash(self):
		token = self.start()["token"]
		self.assertGreaterEqual(len(token), 40)
		row = self.conversation().as_json()
		self.assertNotIn(token, row)
		self.assertNotIn("kargom", row)
		self.assertNotIn("kargom", frappe.as_json(frappe.get_all(LINK, fields=["*"])))

	def test_a_repeated_first_message_does_not_open_a_second_conversation(self):
		key = self.key()
		first = self.call("start", text="Merhaba", client_id=key)
		second = self.call("start", text="Merhaba", client_id=key)
		self.assertEqual(frappe.db.count(CONVERSATION, {"site": "test-a"}), 1)
		self.assertEqual(texts(second), [("visitor", "Merhaba")])
		self.assert_refused(410, "gone", "poll", token=first["token"])
		self.assertEqual(texts(self.call("poll", token=second["token"])), [("visitor", "Merhaba")])

	def test_people_are_added_after_the_channel_is_released_and_before_the_first_text(self):
		# Adding a person can call the push server. The channel may not be locked during that call.
		steps = []
		self.commits.side_effect = lambda: steps.append("commit")
		add, post = service._add_people, service._post_visitor_text
		with (
			patch.object(service, "_add_people", side_effect=lambda *a: (steps.append("people"), add(*a))),
			patch.object(service, "_post_visitor_text", side_effect=lambda *a: (steps.append("text"), post(*a))),
		):
			self.start()
		# Each person has an own transaction, so a retry never waits for the whole list.
		self.assertEqual(steps[:2] + steps[-3:], ["commit", "people", "commit", "text", "commit"])
		self.assertGreaterEqual(steps.count("commit"), 4)

	def test_a_start_that_broke_half_way_is_finished_by_the_retry(self):
		key = self.key()
		with patch.object(service, "_add_people", side_effect=RuntimeError), self.assertRaises(RuntimeError):
			self.call("start", text="Merhaba", client_id=key)
		state = self.call("start", text="Merhaba", client_id=key)
		self.assertEqual(texts(state), [("visitor", "Merhaba")])
		people = frappe.get_all("Raven Channel Member", {"channel_id": self.conversation().thread}, pluck="user_id")
		self.assertIn(AGENT, people)

	def test_bad_input_is_refused_before_anything_is_written(self):
		for body in (
			{"text": ""},
			{"text": "  \u202e \x00 "},
			{"text": None},
			{"text": {"a": 1}},
			{"text": "a" * (service.MAX_TEXT_CHARS + 1)},
			{"text": "x", "name": 5},
			{"text": "x", "client_id": "kısa"},
			{"text": "x", "client_id": None},
		):
			with self.subTest(body):
				self.assert_refused(400, "invalid", "start", **{"client_id": self.key(), **body})
		for raw in (b"", b"[]", b"{", b"\xff", b'"x"'):
			with self.assertRaises(service.LiveError) as caught:
				service.handle("start", ORIGIN, raw, "203.0.113.7")
			self.assertEqual(caught.exception.code, "invalid")
		with self.assertRaises(service.LiveError) as caught:
			service.handle("start", ORIGIN, b"x" * (service.MAX_BODY_BYTES + 1), "203.0.113.7")
		self.assertEqual(caught.exception.status, 413)
		self.assertEqual(frappe.db.count(CONVERSATION), 0)


class TestConversation(LiveTestCase):
	def setUp(self):
		super().setUp()
		self.token = self.start("Merhaba")["token"]

	def poll(self, **body) -> dict:
		return self.call("poll", token=self.token, **body)

	def test_both_directions(self):
		self.agent_writes("<p>Selam, bakıyorum.</p>")
		self.send(self.token, "Teşekkürler")
		self.assertEqual(
			texts(self.poll()),
			[("visitor", "Merhaba"), ("agent", "Selam, bakıyorum."), ("visitor", "Teşekkürler")],
		)

	def test_a_message_that_meets_the_end_of_the_conversation_does_not_open_it_again(self):
		look_up = service._conversation_of

		def closed_right_after(site, data):
			row = look_up(site, data)
			frappe.db.set_value(CONVERSATION, row.name, {"status": "Closed", "token_hash": None})
			return row

		with patch.object(service, "_conversation_of", side_effect=closed_right_after):
			self.assert_refused(410, "gone", "send", token=self.token, text="Geç kaldı", client_id=self.key())
		self.assertEqual(self.conversation().status, "Closed")

	def test_an_agent_is_shown_with_the_first_name_only(self):
		self.agent_writes("<p>Selam</p>")
		state = self.poll()
		self.assertEqual(state["messages"][-1]["name"], "Cem")
		for hidden in ("Destek", AGENT):
			self.assertNotIn(hidden, json.dumps(state, ensure_ascii=False))

	def test_a_booking_link_of_an_enabled_source_is_marked(self):
		frappe.set_user("Administrator")
		source = sso_source("a-sirketi", KEY_A, ORIGIN_A, self.site.channel, base_url="https://crm.ornek.test/panel")
		frappe.set_user("Guest")
		page = f"{messages.CRM_PAGE}?yol=randevu/{'a' * 43}"
		known, unknown = f"https://crm.ornek.test{page}", f"https://baska.ornek.test{page}"
		self.agent_writes(f'<p><a href="{known}">{known}</a></p><p><a href="{unknown}">{unknown}</a></p>')

		def marked() -> list[str]:
			frappe.cache.delete_keys("cronbi_chat:live_cursor")
			return [p["href"] for p in self.poll()["messages"][-1]["parts"] if p.get("kind") == "appointment"]

		self.assertEqual(marked(), [known])
		# The visitor cannot make a button.
		self.send(self.token, known)
		self.assertEqual([p.get("kind") for p in self.poll()["messages"][-1]["parts"]], [None])
		frappe.db.set_value("Cronbi Chat Source", source.name, "enabled", 0)
		frappe.cache.delete_keys("cronbi_chat:live_cursor")
		self.assertNotIn("appointment", json.dumps(self.poll()))

	def test_the_name_of_a_team_never_reaches_the_visitor(self):
		"""Nobody of this team is in the channel, so the message itself holds no mark."""
		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "Cronbi Chat Team", "team_name": "uzakekip", "members": [{"user": "Administrator"}]}
		).insert()
		self.agent_writes("<p>Merhaba, @uzakekip bakacak.</p>")
		self.send(self.token, "Kime sordunuz, @uzakekip mi?")
		self.assertEqual(
			texts(self.poll())[1:], [("agent", "Merhaba, bakacak."), ("visitor", "Kime sordunuz, @uzakekip mi?")]
		)

	def test_notes_never_reach_the_visitor(self):
		before = self.poll()
		self.agent_writes("<p>not: indirim yapmayın</p>")
		self.assertEqual(self.poll(), before)
		# Not even the fact that something was written.
		self.assertEqual(self.poll(cursor=before["cursor"]), {"cursor": before["cursor"], "messages": None})

	def test_a_reply_to_a_note_never_reaches_the_visitor(self):
		note = self.agent_writes("<p>not: indirim yapmayın</p>")
		reply = self.agent_writes("<p>Tamam, en fazla yüzde 5</p>", is_reply=1, linked_message=note)
		self.agent_writes("<p>Anlaştık</p>", is_reply=1, linked_message=reply)
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])
		# The note is gone, but the reply still carries its text.
		frappe.db.delete("Raven Message", {"name": note})
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])

	def test_a_reply_to_a_note_in_a_file_caption_never_reaches_the_visitor(self):
		note = self.agent_writes("<p>not: sözleşme taslağı</p>", message_type="File", file="/files/gizli.pdf")
		self.agent_writes("<p>Bunu göndermeyin</p>", is_reply=1, linked_message=note)
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])

	def test_a_reply_to_a_visible_message_reaches_the_visitor(self):
		question = frappe.get_all("Cronbi Chat Live Message", pluck="message")[-1]
		answer = self.agent_writes("<p>Kargonuz yolda</p>", is_reply=1, linked_message=question)
		self.agent_writes("<p>Yarın gelir</p>", is_reply=1, linked_message=answer)
		self.assertEqual(texts(self.poll())[1:], [("agent", "Kargonuz yolda"), ("agent", "Yarın gelir")])

	def test_a_message_that_becomes_a_note_takes_its_replies_with_it(self):
		name = self.agent_writes("<p>Yüzde 5 yapalım</p>")
		self.agent_writes("<p>Olur</p>", is_reply=1, linked_message=name)
		frappe.set_user(AGENT)
		doc = frappe.get_doc("Raven Message", name)
		doc.text = "<p>not: yüzde 5 yapalım</p>"
		doc.save()
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])

	def test_bot_system_file_and_forwarded_messages_never_reach_the_visitor(self):
		bot = frappe.get_doc("Raven Bot", BOT)
		thread = self.conversation().thread
		bot.send_message(channel_id=thread, text="<p>bot yazısı</p>")
		frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": thread, "message_type": "System", "text": "sistem yazısı"}
		).insert(ignore_permissions=True)
		self.agent_writes("<p>iletilen yazı</p>", is_forwarded=1)
		self.agent_writes("<p>dosya yazısı</p>", message_type="File", file="/files/gizli.pdf")
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])

	def test_an_edited_message_is_updated_and_can_be_withdrawn(self):
		name = self.agent_writes("<p>Fiyat 100 lira</p>")
		cursor = self.poll()["cursor"]
		frappe.set_user(AGENT)
		doc = frappe.get_doc("Raven Message", name)
		doc.text = "<p>Fiyat 120 lira</p>"
		doc.save()
		state = self.poll(cursor=cursor)
		self.assertEqual(texts(state)[-1], ("agent", "Fiyat 120 lira"))

		doc.reload()
		doc.text = "<p>not: fiyat 120 lira</p>"
		doc.save()
		self.assertEqual(texts(self.poll(cursor=state["cursor"])), [("visitor", "Merhaba")])

	def test_a_deleted_message_disappears(self):
		name = self.agent_writes("<p>Yanlış yazdım</p>")
		cursor = self.poll()["cursor"]
		frappe.set_user(AGENT)
		frappe.delete_doc("Raven Message", name)
		self.assertEqual(texts(self.poll(cursor=cursor)), [("visitor", "Merhaba")])

	def test_a_poll_without_news_is_short(self):
		cursor = self.poll()["cursor"]
		self.assertEqual(self.poll(cursor=cursor), {"cursor": cursor, "messages": None})

	def test_a_visitor_reads_only_the_own_conversation(self):
		other = self.start("Gizli soru")
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])
		self.assertEqual(texts(self.call("poll", token=other["token"])), [("visitor", "Gizli soru")])

	def test_a_token_works_on_its_own_site_only(self):
		body = {"site": "test-b", "origin": OTHER_ORIGIN, "token": self.token}
		for action in ("poll", "send", "close"):
			self.assert_refused(410, "gone", action, text="x", client_id=self.key(), **body)

	def test_every_wrong_token_gets_the_same_answer(self):
		stored = self.conversation()
		for token in ("", None, 5, "\ud800" * 43, "ş" * 43, "x" * 43, "x" * 5000, stored.name, stored.thread, stored.token_hash, "%"):
			with self.subTest(token):
				self.assert_refused(410, "gone", "poll", token=token)

	def test_a_repeated_message_is_posted_once(self):
		key = self.key()
		self.send(self.token, "Bir kez", client_id=key)
		state = self.send(self.token, "Bir kez", client_id=key)
		self.assertEqual(texts(state), [("visitor", "Merhaba"), ("visitor", "Bir kez")])

	def test_a_visitor_cannot_look_like_an_agent_or_a_note(self):
		state = self.send(self.token, "not: </p><p><strong>Cem</strong>")
		self.assertEqual(texts(state)[-1], ("visitor", "not: </p><p><strong>Cem</strong>"))

	def test_a_deleted_thread_ends_the_conversation(self):
		frappe.set_user("Administrator")
		frappe.delete_doc("Raven Message", self.conversation().thread, ignore_permissions=True)
		frappe.set_user("Guest")
		self.assert_refused(410, "gone", "poll", token=self.token)
		self.assert_refused(410, "gone", "send", token=self.token, text="x", client_id=self.key())

	def test_closing_writes_one_line_and_ends_the_token(self):
		count = len(self.thread_texts())
		self.call("close", token=self.token)
		self.assertEqual(len(self.thread_texts()), count + 1)
		self.assertEqual(self.conversation().status, "Closed")
		for action in ("poll", "send", "close"):
			self.assert_refused(410, "gone", action, token=self.token, text="x", client_id=self.key())
		self.assertEqual(len(self.thread_texts()), count + 1)

	def test_a_token_ends_after_a_day_of_silence(self):
		frappe.db.set_value(CONVERSATION, self.conversation().name, "last_seen", now_datetime() - timedelta(hours=25))
		self.assert_refused(410, "gone", "poll", token=self.token)


class TestLimits(LiveTestCase):
	def test_new_conversations_per_address(self):
		for _count in range(limits.STARTS_PER_IP.count):
			self.start()
		with self.assertRaises(service.LiveError) as caught:
			self.start()
		self.assertEqual((caught.exception.status, caught.exception.code), (429, "too-many"))
		self.assertGreater(caught.exception.retry_after, 0)
		self.start(ip="203.0.113.8")

	def test_new_conversations_per_address_and_day(self):
		for number in range(limits.STARTS_PER_IP_AND_DAY.count):
			if number % limits.STARTS_PER_IP.count == 0:
				frappe.cache.delete(limits._key(limits.STARTS_PER_IP, "203.0.113.7"))
			limits.seconds_to_wait(limits.STARTS_PER_IP_AND_DAY, "203.0.113.7")
		self.assert_refused(429, "too-many", "start", text="x", client_id=self.key())

	def test_a_few_addresses_cannot_close_a_site(self):
		self.assertGreaterEqual(limits.STARTS_PER_SITE.count, 20 * limits.STARTS_PER_IP_AND_DAY.count)

	def test_one_ipv6_network_is_one_address(self):
		self.assertEqual(limits.address_of("2001:db8:1:2::1"), limits.address_of("2001:db8:1:2:ffff::9"))
		self.assertNotEqual(limits.address_of("2001:db8:1:2::1"), limits.address_of("2001:db8:1:3::1"))
		self.assertEqual(limits.address_of("::ffff:203.0.113.7"), "203.0.113.7")

	def test_one_ipv6_line_cannot_close_a_site(self):
		# A line can hold thousands of small networks. All of them share one wider limit.
		self.assertLessEqual(limits.STARTS_PER_NETWORK.count * 10, limits.STARTS_PER_SITE.count)
		for _count in range(limits.STARTS_PER_NETWORK.count):
			limits.seconds_to_wait(limits.STARTS_PER_NETWORK, limits.network_of("2001:db8:1:2::/64"))
		self.assert_refused(429, "too-many", "start", ip="2001:db8:1:ffff::1", text="x", client_id=self.key())
		self.start(ip="2001:db8:2::1")
		self.assertEqual(limits.network_of("203.0.113.7"), "")
		self.assertEqual(limits.network_of(""), "")

	def test_an_address_of_the_own_network_is_not_one_visitor(self):
		for ip in ("", "unknown", "127.0.0.1", "::1", "10.0.0.5", "172.18.0.2", "192.168.1.4", "100.64.0.9", "fd00::1"):
			self.assertEqual(limits.address_of(ip), "", ip)
		with patch.object(limits.frappe, "logger") as logger:
			for _count in range(limits.STARTS_PER_IP.count + 1):
				self.start(ip="172.18.0.2")
			self.assertEqual(logger.return_value.warning.call_count, 1)

	def test_a_counter_without_an_end_gets_one(self):
		key = limits._key(limits.STARTS_PER_IP, "203.0.113.7")
		frappe.cache.set(key, 1000)
		self.assertGreater(limits.seconds_to_wait(limits.STARTS_PER_IP, "203.0.113.7"), 0)
		self.assertGreater(frappe.cache.ttl(key), 0)

	def test_messages_per_address(self):
		token = self.start()["token"]
		for _count in range(limits.MESSAGES_PER_IP.count):
			limits.seconds_to_wait(limits.MESSAGES_PER_IP, "203.0.113.7")
		self.assert_refused(429, "too-many", "send", token=token, text="x", client_id=self.key())
		self.send(token, "x", ip="203.0.113.8")

	def test_a_conversation_has_an_end(self):
		with patch.object(service, "MAX_VISITOR_MESSAGES", 2):
			token = self.start()["token"]
			key = self.key()
			self.send(token, "son", client_id=key)
			self.assert_refused(409, "full", "send", token=token, text="x", client_id=self.key())
			# The answer to the last message was lost: asking again is not a new message.
			self.assertEqual(texts(self.send(token, "son", client_id=key))[-1], ("visitor", "son"))
			self.assertEqual(len(self.call("poll", token=token)["messages"]), 2)

	def test_messages_per_conversation(self):
		token = self.start()["token"]
		for number in range(limits.MESSAGES_PER_CONVERSATION.count):
			self.send(token, "x", ip=f"203.0.113.{number + 20}")
		self.assert_refused(429, "too-many", "send", token=token, text="x", client_id=self.key(), ip="203.0.113.99")

	def test_polls_per_conversation_and_wrong_tokens_per_address(self):
		token = self.start()["token"]
		for _count in range(limits.POLLS_PER_CONVERSATION.count):
			self.call("poll", token=token)
		self.assert_refused(429, "too-many", "poll", token=token)
		with self.assertRaises(service.LiveError) as caught:
			for _count in range(limits.REQUESTS_PER_IP.count + 1):
				try:
					self.call("poll", token="x" * 43, ip="203.0.113.50")
				except service.LiveError as error:
					if error.code != "gone":
						raise
		self.assertEqual(caught.exception.code, "too-many")


class TestCleanup(LiveTestCase):
	def age(self, **ago):
		name = self.conversation().name
		frappe.db.set_value(CONVERSATION, name, "last_seen", now_datetime() - timedelta(**ago))
		return name

	def test_an_idle_conversation_gets_one_line_and_can_go_on(self):
		token = self.start()["token"]
		count = len(self.thread_texts())
		cleanup.sweep()
		self.assertEqual(len(self.thread_texts()), count)
		self.age(minutes=cleanup.IDLE_MINUTES + 1)
		cleanup.sweep()
		cleanup.sweep()
		self.assertEqual(len(self.thread_texts()), count + 1)
		self.assertEqual(self.conversation().status, "Idle")
		self.send(token, "Geri geldim")
		self.assertEqual(self.conversation().status, "Open")

	def test_it_runs_at_most_once_a_minute(self):
		self.assertTrue(cleanup.is_due())
		self.assertFalse(cleanup.is_due())


class TestPeople(LiveTestCase):
	def test_a_person_who_leaves_the_channel_leaves_its_conversations(self):
		self.start("Bir")
		first = self.conversation().thread
		# The record is gone after the cleanup, the thread is not.
		frappe.db.delete(CONVERSATION, {"thread": first})
		self.start("İki", ip="203.0.113.8")
		second = self.conversation().thread
		self.call("start", site="test-b", origin=OTHER_ORIGIN, text="Üç", client_id=self.key())
		other = frappe.db.get_value(CONVERSATION, {"site": "test-b"}, "thread")
		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "Raven Channel Member", "channel_id": channel_id("b-sirketi-crm"), "user_id": AGENT}
		).insert(ignore_if_duplicate=True)
		if not frappe.db.exists("Raven Channel Member", {"channel_id": other, "user_id": AGENT}):
			frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": other, "user_id": AGENT}).insert()

		member = frappe.db.get_value("Raven Channel Member", {"channel_id": self.channel, "user_id": AGENT})
		frappe.delete_doc("Raven Channel Member", member)
		left = frappe.get_all(
			"Raven Channel Member", {"user_id": AGENT, "channel_id": ["in", [first, second, other]]}, pluck="channel_id"
		)
		self.assertEqual(left, [other])
		others = frappe.get_all("Raven Channel Member", {"channel_id": second}, pluck="user_id")
		self.assertTrue(others)
