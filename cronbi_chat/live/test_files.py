import io
import json
from unittest.mock import patch

import frappe
from PIL import Image
from pypdf import PdfWriter
from raven.api.raven_message import delete_messages, send_message_with_attachments

from cronbi_chat.live import api, files, limits, service
from cronbi_chat.live.test_service import AGENT, CONVERSATION, LiveTestCase, texts


def pdf_file(width: int) -> bytes:
	buffer, writer = io.BytesIO(), PdfWriter()
	writer.add_blank_page(width=width, height=50)
	writer.write(buffer)
	return buffer.getvalue()


PDF = pdf_file(50)


def picture(kind: str = "PNG", colour: str = "red") -> bytes:
	buffer = io.BytesIO()
	Image.new("RGB", (8, 6), colour).save(buffer, kind)
	return buffer.getvalue()


class TestFiles(LiveTestCase):
	def setUp(self):
		super().setUp()
		self.token = self.start("Merhaba")["token"]
		self.thread = self.conversation().thread

	def poll(self, **body) -> dict:
		return self.call("poll", token=self.token, **body)

	def fetch(self, message: str, **body) -> dict:
		return self.call("file", **{"token": self.token, "message": message, **body})

	def upload(self, name: str, content: bytes, **values) -> dict:
		file = frappe.get_doc(
			{"doctype": "File", "file_name": name, "content": content, "is_private": 1, **values}
		).insert()
		return {"file_url": file.file_url, "file_size": file.file_size}

	def agent_sends(self, *uploads: tuple[str, bytes], text: str = "", reply_to: str = "", thread: str = "") -> list[str]:
		"""The way Raven's own page sends files: every file is a message, the text comes last."""
		frappe.set_user(AGENT)
		created = send_message_with_attachments(
			channel_id=thread or self.thread,
			content=text,
			files=[self.upload(name, content) for name, content in uploads],
			client_id=self.key(),
			is_reply=bool(reply_to),
			linked_message=reply_to or None,
		)
		frappe.set_user("Guest")
		return [message.name for message in created]

	def shown_files(self) -> list[str]:
		return [message["file"]["name"] for message in self.poll()["messages"] if "file" in message]

	def assert_no_file(self, message, **body):
		self.assert_refused(404, "no-file", "file", **{"token": self.token, "message": message, **body})

	def test_the_visitor_sees_and_gets_a_pdf_and_a_picture(self):
		pdf, png, text = self.agent_sends(("Teklif şubat.pdf", PDF), ("ürün.png", picture()), text="<p>İkisi ekte</p>")
		shown = self.poll()["messages"][1:]
		self.assertEqual([message["id"] for message in shown], [pdf, png, text])
		self.assertEqual([message["from"] for message in shown], ["agent"] * 3)
		self.assertEqual(shown[0]["file"], {"name": "Teklif şubat.pdf", "kind": "pdf", "size": len(PDF)})
		self.assertEqual(shown[1]["file"], {"name": "ürün.png", "kind": "image", "size": len(picture())})
		self.assertEqual(shown[0]["parts"], [])
		self.assertEqual(self.fetch(pdf), {"content": PDF, "type": "application/pdf"})
		self.assertEqual(self.fetch(png), {"content": picture(), "type": "image/png"})
		# The address of the file and the full name of the person stay here.
		for hidden in ("/files/", AGENT, "Destek"):
			self.assertNotIn(hidden, json.dumps(shown, ensure_ascii=False))

	def test_every_kind_of_picture_that_browsers_show(self):
		for name, kind, mime in (("a.jpg", "JPEG", "image/jpeg"), ("b.webp", "WEBP", "image/webp"), ("c.gif", "GIF", "image/gif")):
			with self.subTest(name):
				(message,) = self.agent_sends((name, picture(kind)))
				self.assertEqual(self.fetch(message)["type"], mime)

	def test_a_file_alone_and_a_caption_on_the_file_itself(self):
		"""Raven's older clients write the caption on the message of the file."""
		frappe.set_user(AGENT)
		url = self.upload("a.pdf", PDF)["file_url"]
		name = self.agent_writes("<p>Teklifiniz</p>", message_type="File", file=url)
		message = self.poll()["messages"][-1]
		self.assertEqual((message["parts"], message["file"]["name"]), ([{"text": "Teklifiniz"}], "a.pdf"))
		self.assertEqual(self.fetch(name)["content"], PDF)

	def test_files_sent_with_a_note_stay_inside(self):
		before = self.poll()
		names = self.agent_sends(("a.pdf", PDF), ("b.png", picture()), text="<p>not: müşteriye göstermeyin</p>")
		self.assertEqual(self.poll(cursor=before["cursor"])["messages"], None)
		for name in names:
			self.assert_no_file(name)
		frappe.set_user(AGENT)
		url = self.upload("c.pdf", pdf_file(61))["file_url"]
		self.assert_no_file(self.agent_writes("<p>not: taslak</p>", message_type="File", file=url))

	def test_files_that_answer_a_note_stay_inside(self):
		# Raven links only the last message of the send to the note.
		note = self.agent_writes("<p>not: maliyet tablosu nerede?</p>")
		names = self.agent_sends(("a.pdf", PDF), ("b.png", picture()), reply_to=note)
		self.assertEqual(self.shown_files(), [])
		self.assert_no_file(names[0])
		frappe.db.delete("Raven Message", {"name": note})
		self.assertEqual(self.shown_files(), [])

	def test_a_note_is_not_deleted_while_its_files_are_there(self):
		pdf, note = self.agent_sends(("a.pdf", PDF), text="<p>not: taslak</p>")
		frappe.set_user(AGENT)
		self.assertRaises(frappe.PermissionError, delete_messages, [note])
		delete_messages([pdf, note])
		self.assertFalse(frappe.db.exists("Raven Message", {"name": ["in", [pdf, note]]}))
		# Any other text next to a file may go.
		pdf, text = self.agent_sends(("b.pdf", pdf_file(62)), text="<p>Teklifiniz</p>")
		frappe.set_user(AGENT)
		delete_messages([text])
		self.assertEqual(self.shown_files(), ["b.pdf"])

	def test_the_answer_to_a_note_is_not_deleted_in_part(self):
		"""Only the last message of the send knows the note. Without it the other files would look ordinary."""
		note = self.agent_writes("<p>not: maliyet tablosu nerede?</p>")
		for number, text in enumerate(("", "<p>İşte tablo</p>")):
			with self.subTest(text):
				names = self.agent_sends((f"a{number}.pdf", PDF), (f"b{number}.png", picture()), text=text, reply_to=note)
				frappe.set_user(AGENT)
				self.assertRaises(frappe.PermissionError, delete_messages, [names[-1]])
				self.assertEqual(self.shown_files(), [])
				frappe.set_user(AGENT)
				delete_messages(names)

	def test_a_text_that_answers_the_visitor_is_deleted_and_its_file_stays(self):
		question = self.poll()["messages"][0]["id"]
		pdf, text = self.agent_sends(("a.pdf", PDF), text="<p>Yanlış yazı</p>", reply_to=question)
		frappe.set_user(AGENT)
		delete_messages([text])
		self.assertEqual(self.shown_files(), ["a.pdf"])
		self.assertEqual(self.fetch(pdf)["content"], PDF)

	def test_an_answer_to_a_file_of_a_note_stays_inside_after_the_file_is_deleted(self):
		for whole in (False, True):
			with self.subTest(whole=whole):
				pdf, note = self.agent_sends(("gizli.pdf", PDF), text="<p>not: taslak</p>")
				self.agent_sends(("ek.pdf", pdf_file(66)), text="<p>Maliyeti 40 lira</p>", reply_to=pdf)
				before = self.poll()["messages"]
				frappe.set_user(AGENT)
				delete_messages([pdf, note] if whole else [pdf])
				self.assertEqual(self.poll()["messages"], before)
				self.assertEqual(len(before), 1)

	def test_an_answer_to_a_note_that_is_too_old_for_the_list_stays_inside(self):
		pdf, _note = self.agent_sends(("gizli.pdf", PDF), text="<p>not: taslak</p>")
		question = self.poll()["messages"][0]["id"]
		self.agent_writes("<p>Maliyeti 40 lira</p>", linked_message=pdf)
		answer = self.agent_writes("<p>Yanıtımız</p>", linked_message=question)
		with patch.object(service, "MAX_SHOWN_MESSAGES", 2):
			self.assertEqual([message["id"] for message in self.poll()["messages"]], [answer])

	def test_a_text_that_becomes_a_note_takes_its_files_with_it(self):
		pdf, text = self.agent_sends(("a.pdf", PDF), text="<p>Teklifiniz</p>")
		self.assertEqual(self.shown_files(), ["a.pdf"])
		frappe.set_user(AGENT)
		doc = frappe.get_doc("Raven Message", text)
		doc.text = "<p>not: teklif yanlış</p>"
		doc.save()
		self.assertEqual(self.shown_files(), [])
		self.assert_no_file(pdf)

	def test_a_deleted_file_is_gone(self):
		(pdf,) = self.agent_sends(("a.pdf", PDF))
		frappe.set_user(AGENT)
		delete_messages([pdf])
		self.assertEqual(self.shown_files(), [])
		self.assert_no_file(pdf)

	def test_other_files_do_not_reach_the_visitor(self):
		before = self.poll()
		for name, content in (("liste.csv", b"ad,tutar\n"), ("sayfa.html", b"<script>1</script>"), ("cizim.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>")):
			with self.subTest(name):
				try:
					names = self.agent_sends((name, content))
				except frappe.ValidationError:
					continue  # Raven or Frappe refuses this kind already.
				self.assertEqual(self.poll(cursor=before["cursor"])["messages"], None)
				self.assert_no_file(names[0])
		with patch.object(files, "MAX_BYTES", len(PDF) - 1):
			(large,) = self.agent_sends(("buyuk.pdf", PDF))
			self.assertEqual(self.shown_files(), [])
			self.assert_no_file(large)

	def test_the_content_decides_not_the_name(self):
		(name,) = self.agent_sends(("sahte.png", b"<html><script>alert(1)</script></html>"))
		self.assert_no_file(name)

	def test_a_file_that_the_sender_did_not_upload_does_not_reach_the_visitor(self):
		frappe.set_user("Administrator")
		url = self.upload("bordro.pdf", pdf_file(63))["file_url"]
		frappe.set_user(AGENT)
		name = self.agent_writes("<p>Merhaba</p>")
		# Even if the field was written past Raven's own check.
		frappe.db.set_value("Raven Message", name, {"message_type": "File", "file": url})
		self.assert_no_file(name)
		frappe.db.set_value("File", {"file_url": url}, {"attached_to_doctype": "Raven Message", "attached_to_name": name})
		self.assert_no_file(name)
		self.assertEqual(self.shown_files(), [])

	def test_the_address_of_a_file_of_somebody_else_brings_no_file(self):
		"""Raven's own way to write a message, with the address of a private file the sender may not read."""
		frappe.set_user("Administrator")
		for number, attached in enumerate(({}, {"attached_to_doctype": "User", "attached_to_name": "Administrator"})):
			with self.subTest(attached):
				frappe.set_user("Administrator")
				url = self.upload(f"bordro{number}.pdf", pdf_file(90 + number), **attached)["file_url"]
				frappe.set_user(AGENT)
				try:
					name = self.agent_writes("<p>Bakın</p>", message_type="File", file=url)
				except frappe.PermissionError:
					continue
				self.assert_no_file(name)

	def test_the_same_content_from_two_people(self):
		frappe.set_user("Administrator")
		self.upload("baska-ad.pdf", pdf_file(95))
		(name,) = self.agent_sends(("teklif.pdf", pdf_file(95)))
		self.assertEqual(self.shown_files(), ["teklif.pdf"])
		self.assertEqual(self.fetch(name)["content"], pdf_file(95))

	def test_a_pdf_may_begin_with_an_empty_line(self):
		(name,) = self.agent_sends(("a.pdf", b"\r\n" + PDF))
		self.assertEqual(self.fetch(name)["type"], "application/pdf")

	def test_a_file_that_is_missing_on_the_disk_is_refused(self):
		(name,) = self.agent_sends(("a.pdf", pdf_file(64)))
		with patch.object(files.Path, "read_bytes", side_effect=FileNotFoundError):
			self.assert_no_file(name)

	def test_a_visitor_gets_files_of_the_own_open_conversation_only(self):
		(pdf,) = self.agent_sends(("a.pdf", PDF))
		other = self.start("Başka soru")["token"]
		self.assert_no_file(pdf, token=other)
		(outside,) = self.agent_sends(("b.pdf", pdf_file(65)), thread=self.channel)
		for wrong in (outside, "yok", "", None, 5, ["a"], {"a": 1}):
			with self.subTest(wrong):
				self.assert_no_file(wrong)
		self.assert_refused(410, "gone", "file", token="x" * 43, message=pdf)
		self.call("close", token=self.token)
		self.assert_refused(410, "gone", "file", token=self.token, message=pdf)

	def test_downloads_have_a_limit(self):
		(pdf,) = self.agent_sends(("a.pdf", PDF))
		for _try in range(limits.FILES_PER_CONVERSATION.count):
			self.fetch(pdf)
		self.assert_refused(429, "too-many", "file", token=self.token, message=pdf)

	def test_the_name_is_one_clean_line_and_says_the_kind(self):
		for given, extension, expected in (
			("fatura\u202efdp.pdf", "pdf", "faturafdp.pdf"),
			("a\nb.PDF", "pdf", "a b.PDF"),
			("resim", "png", "resim.png"),
			("x" * 300 + ".pdf", "pdf", "x" * (files.MAX_NAME_CHARS - 4) + ".pdf"),
			("", "pdf", "dosya.pdf"),
		):
			with self.subTest(given):
				self.assertEqual(files.shown_name(given, extension), expected)

	def test_a_second_file_of_the_same_name_keeps_its_name(self):
		"""Frappe adds six letters to the name of the second file on the disk."""
		self.agent_sends(("Aylık teklif.pdf", pdf_file(80)))
		(second,) = self.agent_sends(("Aylık teklif.pdf", pdf_file(81)))
		stored = frappe.db.get_value("File", {"attached_to_name": second}, "file_name")
		self.assertNotEqual(stored, "Aylık teklif.pdf")
		self.assertEqual(self.shown_files(), ["Aylık teklif.pdf"] * 2)

	def test_the_answer_is_a_download_that_a_browser_never_opens_as_a_page(self):
		with (
			patch.object(service, "handle", return_value={"content": PDF, "type": "application/pdf"}),
			patch.object(frappe, "request", frappe._dict(args={}, headers={}, get_data=lambda: b"{}", after_response=set())),
			patch.object(frappe.local, "request_ip", "203.0.113.7", create=True),
			patch.object(frappe.local, "response", frappe._dict()),
			patch.object(frappe.local, "response_headers", {}, create=True),
		):
			self.assertIsNone(api.file())
			response, headers = frappe.local.response, frappe.local.response_headers
		self.assertEqual((response.type, response.filecontent, response.content_type), ("download", PDF, "application/pdf"))
		self.assertEqual(response.get("display_content_as", "attachment"), "attachment")
		self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
		self.assertEqual(headers["Cache-Control"], "no-store")

	def test_deleting_the_conversation_deletes_the_files(self):
		self.agent_sends(("a.pdf", PDF))
		self.assertTrue(frappe.db.count("File", {"attached_to_doctype": "Raven Message"}))
		from cronbi_chat.live import retention

		row = frappe.db.get_value(CONVERSATION, self.conversation().name, ["name", "thread"], as_dict=True)
		frappe.set_user("Administrator")
		retention._delete_texts(row)
		self.assertFalse(frappe.db.count("File", {"attached_to_doctype": "Raven Message"}))

	def test_the_team_is_told_what_reaches_the_visitor(self):
		notice = self.thread_texts()[0]
		self.assertIn("PDF", notice)
		self.assertIn("10 MB", notice)
		self.assertEqual(texts(self.poll()), [("visitor", "Merhaba")])
