"""Acceptance: a person who writes the former address on the sign-in page gets the mail at the
present one, and nobody learns from the answer whether an address has an account.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat import sign_in_mail

PERSON = "yeni-adres@ornek.test"
FORMER = "eski-adres@ornek.test"
RESET = "frappe.core.doctype.user.user.reset_password"
LINK = "frappe.www.login.send_login_link"


class SignInMailTestCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		if not frappe.db.exists("User", PERSON):
			frappe.get_doc(
				{"doctype": "User", "email": PERSON, "first_name": "Yeni", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		self.people({"email": PERSON, "former_email": FORMER})
		self.enterContext(patch.object(frappe.local, "request_ip", "192.0.2.77", create=True))

	def people(self, *rows):
		self.enterContext(patch.dict(frappe.local.conf, {"cronbi_chat_people": list(rows)}))

	def ask(self, address: str) -> tuple[list, list]:
		"""Who gets the mail, and what the page says."""
		frappe.clear_messages()
		with patch("frappe.sendmail") as sendmail:
			sign_in_mail.reset_password(address)
		said = [m.get("message") for m in frappe.get_message_log()]
		return [call.kwargs["recipients"] for call in sendmail.call_args_list], said

	def test_the_former_address_sends_the_mail_to_the_present_one(self):
		self.assertEqual(self.ask(FORMER)[0], [PERSON])
		self.assertEqual(self.ask(f" {FORMER.upper()} ")[0], [PERSON])

	def test_the_present_address_works_as_before(self):
		self.assertEqual(self.ask(PERSON)[0], [PERSON])

	def test_an_unknown_address_gets_no_mail_and_the_same_answer(self):
		sent, said = self.ask("hic-yok@ornek.test")
		self.assertEqual(sent, [])
		self.assertEqual(said, self.ask(FORMER)[1])

	def test_a_former_address_that_two_people_had_gets_no_mail(self):
		self.people({"email": PERSON, "former_email": FORMER}, {"email": "b@ornek.test", "former_email": FORMER})
		self.assertEqual(self.ask(FORMER)[0], [])

	def test_the_login_link_goes_to_the_present_address_too(self):
		with patch("frappe.www.login.send_login_link") as send:
			sign_in_mail.send_login_link(FORMER, redirect_to="/raven")
		send.assert_called_once_with(email=PERSON, redirect_to="/raven")

	def test_the_sign_in_page_reaches_these_functions(self):
		for method in (RESET, LINK):
			with self.subTest(method=method):
				ours = frappe.get_hooks("override_whitelisted_methods")[method][-1]
				self.assertIn(frappe.get_attr(ours), frappe.guest_methods)
