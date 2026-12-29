import os
import re

import frappe
from frappe.email.email_body import get_formatted_html
from frappe.tests import IntegrationTestCase
from frappe.utils import strip_html

from cronbi_chat.setup import brand

LINK = "https://sohbet.ornek.test/update-password?key=deneme"
MAILS = {
	"password_reset": {"link": LINK, "expiry_minutes": 20},
	"login_with_email_link": {"link": LINK, "minutes": 10, "app_name": "CronBI"},
	"new_user": {
		"link": LINK,
		"site_url": "https://sohbet.ornek.test",
		"app_name": "CronBI",
		"first_name": "Deniz",
		"email": "deniz@ornek.test",
	},
}
ENGLISH = re.compile(r"\b(the|your|you|click|below|link|reset|password|copy|login|account|welcome)\b", re.I)


class TestBrand(IntegrationTestCase):
	def setUp(self):
		self.enterContext(self.set_user("Administrator"))
		self.addCleanup(setattr, frappe.local, "lang", frappe.local.lang)
		frappe.local.lang = "tr"
		self.write({"app_name": "Frappe", "app_logo": "", "favicon": "", "footer_powered": ""})

	def write(self, values: dict):
		settings = frappe.get_doc("Website Settings")
		settings.update(values)
		settings.save()

	def mail(self, name: str) -> str:
		body = frappe.get_template(f"templates/emails/{name}.html").render(MAILS[name])
		return get_formatted_html(
			"Konu", body, with_container=True, wrapper="templates/emails/auth_email.html"
		)

	def test_an_untouched_site_gets_the_brand_and_a_second_run_changes_nothing(self):
		brand.apply_on_migrate()
		settings = frappe.get_doc("Website Settings")
		self.assertEqual({field: settings.get(field) for field in brand.BRAND}, brand.BRAND)

		brand.apply_on_migrate()
		self.assertEqual(frappe.get_doc("Website Settings").modified, settings.modified)

	def test_what_somebody_chose_stays(self):
		self.write({"app_name": "Ekip", "app_logo": "/files/ekip.png"})
		brand.apply_on_migrate()
		settings = frappe.get_doc("Website Settings")
		self.assertEqual((settings.app_name, settings.app_logo), ("Ekip", "/files/ekip.png"))
		self.assertEqual(settings.favicon, brand.BRAND["favicon"])

	def test_the_files_of_the_brand_exist(self):
		for field in ("app_logo", "favicon"):
			name = brand.BRAND[field].removeprefix(brand.FILES)
			self.assertTrue(os.path.isfile(frappe.get_app_path("cronbi_chat", "public", "marka", name)), name)

	def test_account_mails_show_the_logo_and_never_name_frappe(self):
		brand.apply_on_migrate()
		for name in MAILS:
			with self.subTest(mail=name):
				html = self.mail(name)
				self.assertIn('src="data:image/png;base64,', html)
				self.assertNotIn(brand.BRAND["app_logo"], html)
				# Class names of the style sheet are not read by anybody.
				self.assertNotIn("frappe", re.sub(r'\s(class|style)="[^"]*"', "", html).lower())

	def test_account_mails_are_turkish_from_top_to_bottom(self):
		for name in MAILS:
			with self.subTest(mail=name):
				text = strip_html(
					re.sub(r"<style.*?</style>|<head.*?</head>", "", self.mail(name), flags=re.S)
				)
				self.assertEqual(ENGLISH.findall(text.replace(LINK, "")), [])
