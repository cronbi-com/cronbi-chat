"""No mail of this site makes the reader's program fetch anything.

Every mail template of every installed app goes the real way: `frappe.sendmail`, the queue, and the
message as it leaves for one person. A new template that Frappe or Raven adds is tested by itself.
"""

import base64
import email
import io
import os
import re
from email import policy
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from bs4 import BeautifulSoup
from frappe.email.doctype.email_queue.email_queue import SendMailContext
from frappe.tests import IntegrationTestCase
from jinja2 import meta
from PIL import Image

from cronbi_chat.setup import brand
from cronbi_chat.setup.mail import attach_pictures

PERSON = "deniz.logo@ornek.test"
# Our own logo is the only picture a mail may carry. It travels as a part of the mail (cid).
# Outlook warns about a picture written into the HTML (data:), and Gmail and SOGo do not show it.
ATTACHED = r'src="cid:[A-Za-z0-9]+"'
REMOTE = {
	"img": rf"<img(?![^>]*\s{ATTACHED})",
	"background attribute": r"\sbackground\s*=",
	"css url()": r"url\s*\(",
	"@import": r"@import",
	"link tag": r"<link\b",
	"other media": r"<(?:image|picture|source|video|audio|iframe|object|embed|use)\b|\ssrcset\s*=|\ssrc\s*=(?!\s*\"cid:)",
	"picture inside the HTML": r"data:image",
}
# These are pieces of a mail, not mails.
PIECES = {"standard", "auth_email", "email_header", "email_footer", "print_link", "macros", "brand"}
SHELLS = ("templates/emails/standard.html", "templates/emails/auth_email.html")


class Anything(str):
	"""Stands for every value a template asks for."""

	def __getattr__(self, name):
		if name.startswith("__") or name in ("unsafe_callable", "alters_data"):
			raise AttributeError(name)
		return Anything(self)

	def __getitem__(self, key):
		return Anything(str.__getitem__(self, key)) if isinstance(key, int | slice) else Anything(self)

	def __iter__(self):
		return iter([Anything("Örnek")])

	def __call__(self, *args, **kwargs):
		return Anything(self)


def templates() -> list[str]:
	names = set()
	for app in frappe.get_installed_apps():
		folder = frappe.get_app_path(app, "templates", "emails")
		if os.path.isdir(folder):
			names |= {file[:-5] for file in os.listdir(folder) if file.endswith(".html")}
	return sorted(names - PIECES)


def values_for(name: str) -> dict:
	env = frappe.get_jenv()
	source = env.loader.get_source(env, f"templates/emails/{name}.html")[0]
	return {key: Anything("Örnek") for key in meta.find_undeclared_variables(env.parse(source)) - set(env.globals)}


class TestMailImages(IntegrationTestCase):
	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.local.lang = "tr"
		brand.apply_on_migrate()
		if not frappe.db.exists("User", PERSON):
			frappe.get_doc(
				{"doctype": "User", "email": PERSON, "first_name": "Deniz", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		self.account = self.open_account()
		self.letter = frappe.get_doc(
			{"doctype": "Communication", "communication_medium": "Email", "subject": "x", "content": "x"}
		).insert(ignore_permissions=True)

	def open_account(self):
		"""The worst account: it asks for a read receipt and carries pictures of its own."""
		# Sending commits, so this puts the site back by hand.
		for name in frappe.get_all("Email Account", {"default_outgoing": 1}, pluck="name"):
			frappe.db.set_value("Email Account", name, "default_outgoing", 0)
			self.addCleanup(frappe.db.set_value, "Email Account", name, "default_outgoing", 1)
		self.addCleanup(frappe.db.delete, "Email Account", {"name": "Logo deneme"})
		frappe.db.delete("Email Account", {"name": "Logo deneme"})
		account = frappe.get_doc(
			{"doctype": "Email Account", "email_account_name": "Logo deneme", "email_id": "sohbet@ornek.test"}
		)
		account.flags.ignore_validate = True
		account.insert(ignore_permissions=True)
		account.db_set(
			{
				"enable_outgoing": 1,
				"default_outgoing": 1,
				"awaiting_password": 0,
				"track_email_status": 1,
				"brand_logo": "/files/hesap-logosu.png",
				"footer": '<p>Alt yazı <img src="https://ornek.test/imza.png" alt="İmza"></p>',
			}
		)
		frappe.clear_document_cache("Email Account", account.name)
		for name in ("outgoing_email_account", "default_outgoing_email_account"):
			if hasattr(frappe.local, name):
				delattr(frappe.local, name)
		return account

	def name_site(self, name: str, logo: str):
		settings = frappe.get_doc("Website Settings")
		settings.update({"app_name": name, "app_logo": logo})
		settings.save()

	def sent(self, **kwargs) -> str:
		"""The HTML that leaves the site for this person."""
		frappe.db.delete("Email Queue")
		frappe.sendmail(**{"recipients": [PERSON], "subject": "Konu", "communication": self.letter.name, **kwargs})
		queue = frappe.get_last_doc("Email Queue")
		context = SendMailContext(queue)
		context.email_account_doc = frappe.get_doc("Email Account", self.account.name)
		raw = context.build_message(PERSON)
		message = email.message_from_bytes(raw if isinstance(raw, bytes) else raw.encode(), policy=policy.default)
		html = next(p for p in message.walk() if p.get_content_type() == "text/html").get_content()
		self.assert_every_picture_is_attached(message, html)
		text = next(p for p in message.walk() if p.get_content_type() == "text/plain").get_content()
		self.assertNotRegex(text, r"data:image|cid:|assets/")
		return html

	def assert_every_picture_is_attached(self, message, html: str):
		"""Each `cid:` address has its PNG next to the HTML, and no PNG is left over as a visible attachment."""
		pictures = {}
		for related in (p for p in message.walk() if p.get_content_type() == "multipart/related"):
			for part in related.iter_parts():
				if part.get_content_maintype() == "image":
					self.assertEqual(part.get_content_type(), "image/png")
					self.assertEqual(part.get_content_disposition(), "inline")
					self.assertEqual(part.get_content()[:8], b"\x89PNG\r\n\x1a\n")
					self.assertLess(len(part.get_content()), 40_000)
					pictures[part["Content-ID"].strip("<>")] = part
		self.assertEqual(set(re.findall(r'src="cid:([^"]+)"', html)), set(pictures))
		self.assertEqual(sum(p.get_content_maintype() == "image" for p in message.walk()), len(pictures))

	def assert_nothing_is_fetched(self, html: str):
		for name, pattern in REMOTE.items():
			self.assertNotRegex(html, re.compile(pattern, re.I), name)

	def assert_logo_and_name(self, html: str):
		page = BeautifulSoup(html, "html.parser")
		logos = page.select("[data-brand-logo]")
		self.assertEqual(len(logos), 1)
		self.assertEqual(len(page.find_all("img")), 1)
		picture = logos[0].find("img")
		# Without the picture the reader sees this name in its place, and a screen reader reads it once.
		self.assertEqual(picture["alt"], "CronBI")
		self.assertEqual(logos[0].get_text(strip=True), "")
		# Old Outlook ignores CSS sizes. Without these it shows the picture at twice its size.
		self.assertEqual((picture["width"], picture["height"]), ("193", "52"))
		self.assertNotIn("frappe", re.sub(r'\s(class|style)="[^"]*"', "", html).lower())

	def test_no_template_of_any_app_fetches_anything(self):
		names = templates()
		self.assertGreater(len(names), 20)
		for shell in SHELLS:
			for name in names:
				with self.subTest(mail=name, shell=shell):
					html = self.sent(template=name, args=values_for(name), with_container=True, wrapper=shell)
					self.assert_nothing_is_fetched(html)
					self.assert_logo_and_name(html)

	def test_a_mail_without_a_frame_fetches_nothing(self):
		html = self.sent(message="<p>Merhaba</p>", attachments=[{"fname": "not.txt", "fcontent": "Not"}])
		self.assert_nothing_is_fetched(html)
		self.assertIn("Merhaba", html)

	def test_a_fault_does_not_hold_the_mail_back(self):
		root = MIMEMultipart("alternative", policy=policy.SMTP)
		root.attach(MIMEText('<p>Kod</p><img src="data:image/png;base64,AAAA">', "html", "utf-8"))
		before = root.as_string()
		with patch("cronbi_chat.setup.mail.MIMEImage", side_effect=RuntimeError("deneme")):
			attach_pictures(SimpleNamespace(msg_root=root))
		self.assertEqual(root.as_string(), before)

	def test_the_link_to_unsubscribe_survives(self):
		"""The hook writes the body anew, and Frappe looks for the place of the link in it."""
		html = self.sent(
			message="<p>Merhaba çğı</p>",
			with_container=True,
			reference_doctype="User",
			reference_name=PERSON,
			add_unsubscribe_link=1,
			unsubscribe_message="Ayrıl",
			unsubscribe_method="/api/method/frappe.email.queue.unsubscribe",
		)
		self.assertEqual(html.count("data-brand-logo"), 1)
		self.assertRegex(html, r'href="https?://[^"]+unsubscribe\?[^"]*_signature=')
		self.assertNotIn("<!--unsubscribe", html)

	def test_the_logo_lies_on_a_white_plate(self):
		"""Its letters are dark. In dark mode they stay readable on the plate that the picture carries."""
		with open(frappe.get_app_path("cronbi_chat", "templates", "emails", "brand.html")) as file:
			data = re.search(r"base64,([A-Za-z0-9+/=]+)", file.read())[1]
		image = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGBA")
		width, height = image.size
		self.assertEqual((width // 2, height // 2), (193, 52))
		self.assertEqual(image.getpixel((0, 0))[3], 0)
		for box in ((16, 0, width - 16, 24), (16, height - 24, width - 16, height), (0, 16, 30, height - 16)):
			self.assertEqual(image.crop(box).getcolors(), [((box[2] - box[0]) * (box[3] - box[1]), (255,) * 4)])

	def test_a_broken_picture_does_not_stop_the_mail(self):
		root = MIMEMultipart("alternative", policy=policy.SMTP)
		root.attach(MIMEText('<p>Merhaba çğı</p><img src="data:image/png;base64,A">', "html", "utf-8"))
		attach_pictures(SimpleNamespace(msg_root=root))
		self.assertIn("Merhaba çğı", root.get_payload()[0].get_payload(decode=True).decode())

	def test_a_picture_that_the_sender_attached_survives(self):
		html = self.sent(
			message='<p>Selam çğıöşü</p><img embed="ek.png" alt="Ek">',
			inline_images=[{"filename": "ek.png", "filecontent": b"\x89PNG\r\n\x1a\nEK"}],
			raw_html=True,
			reference_doctype="User",
			reference_name=PERSON,
		)
		self.assertIn("Selam çğıöşü", html)
		self.assertIn("cid:", html)

	def test_a_picture_in_the_text_becomes_its_description(self):
		html = self.sent(
			message='<p style="background:url(https://ornek.test/a.png);color:red">Ek: <img src="https://ornek.test/ekran.png" alt="ekran görüntüsü"></p>'
			'<table background="https://ornek.test/b.png"><tr><td>Hücre</td></tr></table><style>@import "x.css";</style>',
			header="Başlık",
		)
		self.assert_nothing_is_fetched(html)
		self.assertIn("ekran görüntüsü", html)
		self.assertIn("Hücre", html)
		self.assertIn("Alt yazı", html)

	def test_another_name_is_written_and_our_logo_is_not_shown(self):
		settings = frappe.get_doc("Website Settings")
		self.addCleanup(self.name_site, settings.app_name, settings.app_logo)
		settings.update({"app_name": "Ekip", "app_logo": "/files/ekip.png"})
		settings.save()
		html = self.sent(template="password_reset", args=values_for("password_reset"), with_container=True)
		self.assert_nothing_is_fetched(html)
		self.assertNotIn("<img", html)
		self.assertIn("Ekip", BeautifulSoup(html, "html.parser").get_text())
