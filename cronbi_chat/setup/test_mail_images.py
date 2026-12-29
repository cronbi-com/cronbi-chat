"""No mail of this site makes the reader's program fetch anything.

Every mail template of every installed app goes the real way: `frappe.sendmail`, the queue, and the
message as it leaves for one person. A new template that Frappe or Raven adds is tested by itself.
"""

import base64
import email
import os
import re
from email import policy

import frappe
from bs4 import BeautifulSoup
from frappe.email.doctype.email_queue.email_queue import SendMailContext
from frappe.tests import IntegrationTestCase
from jinja2 import meta

from cronbi_chat.setup import brand

PERSON = "deniz.logo@ornek.test"
# Our own logo is the only picture a mail may carry. Its bytes are in the mail.
EMBEDDED = r'src="data:image/png;base64,[A-Za-z0-9+/=]+"'
REMOTE = {
	"img": rf"<img(?![^>]*\s{EMBEDDED})",
	"background attribute": r"\sbackground\s*=",
	"css url()": r"url\s*\(",
	"@import": r"@import",
	"link tag": r"<link\b",
	"other media": r"<(?:image|picture|source|video|audio|iframe|object|embed|use)\b|\ssrcset\s*=|\ssrc\s*=(?!\s*\"data:image/png;base64,)",
	"cid attachment": r"cid:",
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
		self.assertEqual([p for p in message.walk() if p.get_content_maintype() == "image"], [])
		return next(p for p in message.walk() if p.get_content_type() == "text/html").get_content()

	def assert_nothing_is_fetched(self, html: str):
		for name, pattern in REMOTE.items():
			self.assertNotRegex(html, re.compile(pattern, re.I), name)

	def assert_logo_and_name(self, html: str):
		page = BeautifulSoup(html, "html.parser")
		logos = page.select("[data-brand-logo]")
		self.assertEqual(len(logos), 1)
		self.assertEqual(len(page.find_all("img")), 1)
		picture = logos[0].find("img")
		# A screen reader skips the picture and reads the name once.
		self.assertEqual(picture["alt"], "")
		# With a fixed size an empty frame would stay where the picture is not shown.
		self.assertFalse(picture.has_attr("width") or picture.has_attr("height"))
		self.assertNotRegex(picture["style"], r"(?<!max-)(?:width|height)\s*:")
		data = base64.b64decode(picture["src"].split(",", 1)[1])
		self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
		self.assertEqual(logos[0].get_text(strip=True), "CronBI")
		# The box has the height of the picture, so the name below it is not seen.
		self.assertRegex(logos[0]["style"].replace(" ", ""), r"height:\d+px;.*overflow:hidden")
		self.assertNotIn("frappe", re.sub(r'\s(class|style)="[^"]*"', "", html).lower())
		# Gmail does not show the picture. The name must still be there.
		picture.decompose()
		self.assertIn("CronBI", page.get_text())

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
		html = self.sent(message="<p>Merhaba</p>")
		self.assert_nothing_is_fetched(html)
		self.assertIn("Merhaba", html)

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
