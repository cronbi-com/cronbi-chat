"""The mails of the sign-in page find a person who still writes the former address.

`bench migrate` moves an account when the people list gives a person a new address. Frappe then
knows nobody under the old one. It sends nothing and, on purpose, says the same as always.
The mail goes to the account's own address, never to the one somebody wrote on the page.
"""

import frappe
from frappe.core.doctype.user import user as frappe_user
from frappe.www import login as frappe_login

from cronbi_chat.sso.exchange import account_address


@frappe.whitelist(allow_guest=True, methods=["POST"])
def reset_password(user: str) -> None:
	# Frappe's own function keeps its rate limit and its one answer for everybody.
	return frappe_user.reset_password(user=account_address(user))


@frappe.whitelist(allow_guest=True, methods=["POST"])
def send_login_link(email: str, redirect_to: str | None = None) -> None:
	return frappe_login.send_login_link(email=account_address(email), redirect_to=redirect_to)
