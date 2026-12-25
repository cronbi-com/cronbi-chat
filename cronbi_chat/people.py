"""Lets a chat manager open a new account from Raven's own "add people" window.

People are managed on the chat site only. In Raven that window saves a User, which
Frappe allows to a System Manager alone. A chat manager is not one, on purpose: a
System Manager cannot enter chat from a panel. So this function opens the account
for the chat manager, with the chat role and nothing else.

Hook: `override_whitelisted_methods` sends Raven's call here.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import validate_email_address

from cronbi_chat.sso import membership

CHAT_ROLE = "Raven User"
CHAT_MANAGER = "Raven Admin"


@frappe.whitelist(methods=["POST"])
def invite_user(
	email: str,
	first_name: str | None = None,
	last_name: str | None = None,
	workspaces: list[str] | str | None = None,
	channels: list[str] | str | None = None,
):
	from raven.api import raven_users

	# A broken panel server could open a session for the manager. It must not make accounts.
	if getattr(frappe.local, membership.SSO_REQUEST, False):
		frappe.throw(_("New people are added on the chat site only."), frappe.PermissionError)
	roles = frappe.get_roles()
	if "System Manager" in roles:
		return raven_users.invite_user(email, first_name, last_name, workspaces, channels)
	frappe.only_for(CHAT_MANAGER)

	workspaces, channels = raven_users._as_list(workspaces), raven_users._as_list(channels)
	for workspace in workspaces:
		frappe.has_permission("Raven Workspace", doc=workspace, ptype="write", throw=True)

	if "," in email:
		frappe.throw(_("Add one person at a time."))
	name = _open_account(validate_email_address(email, throw=True).lower(), first_name, last_name)
	# Raven's own rules decide about the workspaces and channels.
	raven_users.add_user_to_workspaces_and_channels(name, workspaces, channels)
	return {"success": True, "message": "User added to Raven"}


def _open_account(email: str, first_name: str | None, last_name: str | None) -> str:
	existing = frappe.db.get_value("User", {"email": email}, ["name", "enabled"], as_dict=True)
	if not existing:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": (first_name or "").strip() or email.split("@")[0],
				"last_name": (last_name or "").strip(),
				"send_welcome_email": _can_send_mail(),
				"roles": [{"role": CHAT_ROLE}],
			}
		)
		return user.insert(ignore_permissions=True).name

	if not existing.enabled or existing.name in frappe.STANDARD_USERS:
		frappe.throw(_("This account is closed. Open it again on the person's record."))
	if CHAT_ROLE not in frappe.get_roles(existing.name):
		user = frappe.get_doc("User", existing.name)
		user.flags.ignore_permissions = True
		user.add_roles(CHAT_ROLE)
	return existing.name


def _can_send_mail() -> int:
	return int(bool(frappe.db.exists("Email Account", {"enable_outgoing": 1, "default_outgoing": 1})))
