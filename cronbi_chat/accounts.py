"""A chat manager closes, reopens and starts accounts without being a System Manager.

Closing ends every session of the person, in chat and in the panels. The channels stay
written down, so an account that is opened again finds its place. Nothing is deleted.

A manager reaches ordinary people only. The owner also reaches managers. Nobody here
reaches a System Manager. The buttons are on the person's record in the desk.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint

from cronbi_chat.owner import OWNER_ROLE, is_owner
from cronbi_chat.people import CHAT_MANAGER
from cronbi_chat.sso import membership


@frappe.whitelist(methods=["POST"])
def close(user: str) -> None:
	_set_enabled(user, 0)


@frappe.whitelist(methods=["POST"])
def reopen(user: str) -> None:
	_set_enabled(user, 1)


@frappe.whitelist(methods=["POST"])
def password_link(user: str) -> dict:
	"""A link that works once. The manager hands it to the person.

	Whoever has the link has the account and its conversations. So a manager gets it only for
	an account that nobody has used yet. In every other case the person asks the owner.
	"""
	doc = _person(user)
	if not doc.enabled:
		frappe.throw(_("This account is closed. Open it first."))
	if not is_owner():
		if has_password(doc.name):
			frappe.throw(
				_("This person already has a password. Only the chat owner can renew it."), frappe.PermissionError
			)
		if _was_used(doc):
			frappe.throw(
				_("This account is in use. Only the chat owner can give it a password."), frappe.PermissionError
			)
	seconds = cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration"))
	return {"link": doc._reset_password(send_email=False), "minutes": seconds // 60}


def has_password(user: str) -> bool:
	auth = frappe.qb.Table("__Auth")
	return bool(
		frappe.qb.from_(auth)
		.select(auth.name)
		.where((auth.doctype == "User") & (auth.name == user) & (auth.fieldname == "password"))
		.run()
	)


def _was_used(doc) -> bool:
	"""Somebody who comes in from a panel has conversations here, but no password."""
	return bool(
		doc.last_login
		or doc.last_active
		or frappe.db.exists("Cronbi Chat SSO Code", {"email": doc.name, "status": "Redeemed"})
	)


def _set_enabled(user: str, enabled: int) -> None:
	doc = _person(user)
	doc.enabled = enabled
	doc.flags.ignore_permissions = True
	doc.save()


def _person(user: str):
	# A broken panel server could open a session for the manager. It must not reach accounts.
	if getattr(frappe.local, membership.SSO_REQUEST, False):
		frappe.throw(_("Accounts are managed on the chat site only."), frappe.PermissionError)
	frappe.only_for((CHAT_MANAGER, OWNER_ROLE))
	refused = _("This account cannot be changed here.")
	# The database finds "guest" and "Guest" alike, so the checks need the stored name.
	user = frappe.db.get_value("User", user, "name")
	if not user or user in (*frappe.STANDARD_USERS, frappe.session.user):
		frappe.throw(refused, frappe.PermissionError)
	roles = frappe.get_roles(user)
	if "System Manager" in roles or ({CHAT_MANAGER, OWNER_ROLE} & set(roles) and not is_owner()):
		frappe.throw(refused, frappe.PermissionError)
	return frappe.get_doc("User", user)
