"""The chat inside a panel: files, search and editing. Nobody gets more than in Raven itself."""

import io

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import set_request
from PIL import Image
from raven.api.raven_channel import create_direct_message_channel
from raven.api.raven_message import delete_messages, send_message
from raven.api.reactions import react
from raven.api.threads import create_thread

from cronbi_chat.bridge.test_receiver import channel_id
from cronbi_chat.panel import files, messages
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso.test_exchange import USER_A, USER_B, remove_member

COLLEAGUE = "saha1@ornek.test"


def picture() -> bytes:
	buffer = io.BytesIO()
	Image.new("RGB", (8, 6), "red").save(buffer, "PNG")
	return buffer.getvalue()


class PanelTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		self.channel = channel_id("a-sirketi-crm")
		self.other = channel_id("b-sirketi-crm")
		frappe.set_user(USER_A)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def as_user(self, user: str | None, call, *args, **kwargs):
		before = frappe.session.user
		frappe.set_user(user or before)
		try:
			return call(*args, **kwargs)
		finally:
			frappe.set_user(before)

	def say(self, text: str, channel: str | None = None, user: str | None = None, **values):
		return self.as_user(user, send_message, channel or self.channel, f"<p>{text}</p>", **values)

	def thread_under(self, message, user: str | None = None) -> str:
		self.as_user(user, create_thread, message.name)
		return message.name

	def leave(self):
		remove_member(self.channel, USER_A)
		frappe.clear_cache()

	def refused(self, call, *args):
		with self.assertRaises(frappe.PermissionError):
			call(*args)


class TestEdit(PanelTestCase):
	def test_a_person_edits_the_own_message(self):
		doc = self.say("Eski metin", json_content={"type": "doc"})
		messages.edit(doc.name, "<p>Yeni metin</p>")
		row = frappe.db.get_value(
			"Raven Message", doc.name, ["text", "content", "is_edited", "json"], as_dict=True
		)
		self.assertEqual((row.text, row.content, row.is_edited), ("<p>Yeni metin</p>", "Yeni metin", 1))
		self.assertFalse(row.json)

	def test_a_script_does_not_survive_an_edit(self):
		doc = self.say("Eski")
		messages.edit(doc.name, '<p>Yeni<script>alert(1)</script><img src=x onerror="alert(1)"></p>')
		text = frappe.db.get_value("Raven Message", doc.name, "text")
		self.assertNotIn("<script", text)
		self.assertNotIn("onerror", text)

	def test_the_mark_of_a_markdown_text_does_not_switch_the_cleaning_off(self):
		doc = self.say("Eski")
		messages.edit(doc.name, '<p>x</p><!-- markdown --><img src=x onerror="alert(1)">')
		self.assertNotIn("onerror", frappe.db.get_value("Raven Message", doc.name, "text"))

	def test_a_mention_survives_an_edit(self):
		doc = self.say("Eski")
		span = f'<span class="mention" data-type="userMention" data-id="{COLLEAGUE}" data-label="Saha">@Saha</span>'
		messages.edit(doc.name, f"<p>{span}</p>")
		doc.reload()
		self.assertEqual([row.user for row in doc.mentions], [COLLEAGUE])
		self.assertIn('data-type="userMention"', doc.text)

	def test_nobody_edits_the_message_of_another_person(self):
		doc = self.say("Benim", self.other, USER_B)
		self.refused(messages.edit, doc.name, "<p>x</p>")
		self.refused(self.as_user, COLLEAGUE, messages.edit, doc.name, "<p>x</p>")
		self.assertEqual(frappe.db.get_value("Raven Message", doc.name, "content"), "Benim")

	def test_a_person_who_left_the_channel_edits_nothing_there(self):
		doc = self.say("Eski")
		self.leave()
		self.refused(messages.edit, doc.name, "<p>x</p>")

	def test_a_person_who_left_the_channel_edits_nothing_in_its_threads(self):
		reply = self.say("Eski", self.thread_under(self.say("Ana mesaj")))
		self.leave()
		self.refused(messages.edit, reply.name, "<p>x</p>")

	def test_a_missing_message_looks_like_a_forbidden_one(self):
		theirs = self.say("Benim", self.other, USER_B)
		for call in (lambda name: messages.edit(name, "<p>x</p>"), files.read):
			answers = []
			for name in ("yok-boyle-mesaj", theirs.name):
				frappe.flags.error_message = None
				frappe.clear_messages()
				self.refused(call, name)
				answers.append((frappe.flags.error_message, frappe.get_message_log()))
			self.assertEqual(answers[0], answers[1])

	def test_the_words_under_a_file_are_not_edited(self):
		doc = self.say("resim")
		frappe.db.set_value("Raven Message", doc.name, "message_type", "File")
		self.refused(messages.edit, doc.name, "<p>x</p>")

	def test_a_message_of_a_bot_is_not_edited(self):
		doc = self.say("Bot metni")
		frappe.db.set_value("Raven Message", doc.name, "is_bot_message", 1)
		self.refused(messages.edit, doc.name, "<p>x</p>")

	def test_an_empty_or_a_huge_text_is_refused(self):
		doc = self.say("Eski")
		for text in ("", "<p> </p>", "<p>" + "a" * messages.MAX_HTML_CHARS + "</p>"):
			with self.assertRaises(frappe.ValidationError):
				messages.edit(doc.name, text)


class TestDeleteAndReact(PanelTestCase):
	"""These two are Raven's own methods. The panel leans on their checks, so they are checked here."""

	def test_only_the_author_deletes(self):
		mine, theirs = self.say("Benim"), self.say("Onun", self.other, USER_B)
		self.refused(delete_messages, [theirs.name])
		delete_messages([mine.name])
		self.assertFalse(frappe.db.exists("Raven Message", mine.name))
		self.assertTrue(frappe.db.exists("Raven Message", theirs.name))

	def test_nobody_reacts_in_a_channel_of_others(self):
		theirs = self.say("Onun", self.other, USER_B)
		self.refused(react, theirs.name, "👍")


class TestSearch(PanelTestCase):
	def found(self, text: str) -> list[str]:
		return [row["name"] for row in messages.search(text)["messages"]]

	def test_only_the_own_channels_are_searched(self):
		mine = self.say("fatura gizlikelime bizde")
		self.say("fatura gizlikelime onlarda", self.other, USER_B)
		self.assertEqual(self.found("gizlikelime"), [mine.name])

	def test_an_open_channel_the_person_did_not_join_is_not_searched(self):
		self.say("gizlikelime açık kanalda", self.other, USER_B)
		frappe.db.set_value("Raven Channel", self.other, "type", "Public")
		frappe.clear_cache()
		self.assertEqual(self.found("gizlikelime"), [])

	def test_a_person_who_left_finds_nothing(self):
		self.say("gizlikelime")
		self.leave()
		self.assertEqual(messages.search("gizlikelime"), {"messages": [], "more": False})

	def test_an_archived_channel_and_the_lines_of_the_system_are_left_out(self):
		line = self.say("gizlikelime")
		frappe.db.set_value("Raven Message", line.name, "message_type", "System")
		self.assertEqual(self.found("gizlikelime"), [])
		frappe.db.set_value("Raven Message", line.name, "message_type", "Text")
		self.assertEqual(self.found("gizlikelime"), [line.name])
		frappe.db.set_value("Raven Channel", self.channel, "is_archived", 1)
		frappe.clear_cache()
		self.assertEqual(self.found("gizlikelime"), [])

	def test_each_person_has_a_limit(self):
		frappe.local.request = frappe._dict(method="POST")
		frappe.local.request_ip = "203.0.113.9"
		key = frappe.cache.make_key(f"rl:cronbi_chat.panel.messages.search:{USER_A}:60")
		frappe.cache.delete(key)
		self.addCleanup(lambda: (frappe.cache.delete(key), setattr(frappe.local, "request", None)))
		for _turn in range(messages.SEARCHES_PER_MINUTE):
			messages.search("gizlikelime")
		with self.assertRaises(frappe.RateLimitExceededError):
			messages.search("gizlikelime")

	def test_a_thread_belongs_to_its_channel(self):
		thread = self.thread_under(self.say("Ana mesaj"))
		reply = self.say("dizideki gizlikelime", thread)
		theirs = self.thread_under(self.say("Onların mesajı", self.other, USER_B), USER_B)
		self.say("dizideki gizlikelime", theirs, USER_B)
		[row] = messages.search("gizlikelime")["messages"]
		self.assertEqual((row["name"], row["channel_id"], row["thread"]), (reply.name, self.channel, thread))

	def test_notes_to_oneself_are_left_out(self):
		"""The panel has no page for a direct message."""
		self.say("gizlikelime", create_direct_message_channel(USER_A))
		self.assertEqual(self.found("gizlikelime"), [])

	def test_the_signs_of_the_database_are_plain_letters(self):
		percent, line = self.say("indirim %50 oldu"), self.say("dosya_adi burada")
		slash = self.say("klasör C:\\belge")
		self.say("dosyaXadi 150")
		self.assertEqual(self.found("%50"), [percent.name])
		self.assertEqual(self.found("dosya_adi"), [line.name])
		self.assertEqual(self.found("C:\\"), [slash.name])

	def test_turkish_letters_do_not_hide_a_message(self):
		capital, small = self.say("KIRMIZI KALEM"), self.say("kırmızı kalem")
		city = self.say("İSTANBUL deposu")
		self.assertEqual(set(self.found("kırmızı")), {capital.name, small.name})
		self.assertEqual(set(self.found("KIRMIZI")), {capital.name, small.name})
		self.assertEqual(self.found("istanbul"), [city.name])

	def test_the_excerpt_shows_the_place(self):
		self.say("a " * 200 + "gizlikelime" + " b" * 200)
		[row] = messages.search("GizliKelime")["messages"]
		self.assertIn("gizlikelime", row["excerpt"])
		self.assertLessEqual(len(row["excerpt"]), messages.EXCERPT_CHARS + 2)
		self.assertNotIn("content", row)

	def test_the_list_ends_and_says_so(self):
		for number in range(messages.MAX_FOUND + 1):
			self.say(f"gizlikelime {number}")
		result = messages.search("gizlikelime")
		self.assertEqual((len(result["messages"]), result["more"]), (messages.MAX_FOUND, True))
		self.assertIn(str(messages.MAX_FOUND), result["messages"][0]["excerpt"])

	def test_a_too_short_and_a_too_long_text_are_refused(self):
		for text in ("", " a ", "a" * (messages.MAX_SEARCH_CHARS + 1)):
			with self.assertRaises(frappe.ValidationError):
				messages.search(text)


class TestRead(PanelTestCase):
	def setUp(self):
		super().setUp()
		set_request(method="GET", path="/api/method/cronbi_chat.panel.files.read")
		self.addCleanup(setattr, frappe.local, "request", None)

	def send(self, name: str, content: bytes, channel: str | None = None, user: str | None = None) -> str:
		"""The way `upload_file_with_message` stores a file: the record hangs on the message."""
		return self.as_user(user, self._send, name, content, channel or self.channel)

	def _send(self, name: str, content: bytes, channel: str) -> str:
		values = {"doctype": "Raven Message", "channel_id": channel, "message_type": "File", "content": name}
		doc = frappe.get_doc(values).insert()
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": name,
				"content": content,
				"is_private": 1,
				"attached_to_doctype": "Raven Message",
				"attached_to_name": doc.name,
				"attached_to_field": "file",
			}
		).insert()
		doc.reload()
		doc.file = file.file_url
		doc.save()
		return doc.name

	def body(self, response) -> bytes:
		response.direct_passthrough = False
		return response.get_data()

	def test_a_member_gets_the_file(self):
		response = files.read(self.send("resim.png", picture()))
		self.assertEqual((self.body(response), response.mimetype), (picture(), "image/png"))
		self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
		self.assertIn("no-store", response.headers["Cache-Control"])
		self.assertIn("sandbox", response.headers["Content-Security-Policy"])
		self.assertTrue(response.headers["Content-Disposition"].startswith("attachment"))

	def test_the_name_does_not_decide_the_type(self):
		for name in ("sayfa.txt", "sayfa.html"):
			response = files.read(self.send(name, b"<b>" + name.encode()))
			self.assertEqual(response.mimetype, files.UNKNOWN_TYPE, name)

	def test_nobody_gets_a_file_of_another_channel(self):
		self.refused(files.read, self.send("teklif.txt", b"gizli", self.other, USER_B))
		self.refused(files.read, "yok-boyle-mesaj")

	def test_a_person_who_left_gets_no_file(self):
		mine = self.send("teklif.txt", b"gizli")
		self.leave()
		self.refused(files.read, mine)

	def test_a_message_that_names_a_strange_file_opens_nothing(self):
		"""The field of a message is only an address. Its writer may not be allowed to read that file."""
		theirs = self.send("teklif.txt", b"gizli", self.other, USER_B)
		mine = self.say("x").name
		address = frappe.db.get_value("Raven Message", theirs, "file")
		frappe.db.set_value("Raven Message", mine, "file", address)
		self.refused(files.read, mine)

	def test_a_message_without_a_file_and_an_outside_address(self):
		mine = self.say("x").name
		for address in (None, "https://ornek.test/a.png", "/private/backups/site.sql", "/private/files/../x"):
			frappe.db.set_value("Raven Message", mine, "file", address)
			with self.assertRaises((frappe.DoesNotExistError, frappe.PermissionError)):
				files.read(mine)
