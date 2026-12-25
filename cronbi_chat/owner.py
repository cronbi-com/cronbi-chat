"""Only the chat owner opens channels, workspaces and direct messages.

The project owner decided this on 25 December 2026: people talk in the channels they were
added to and nowhere else. The owner may write to a person directly, and only after that
the person can write back. Raven has no such setting, so these rules stand in its way.

Three things stay free, because they open nothing new between people: a thread under a
message, notes to oneself, and what a bot of this site sends.

A chat manager ("Raven Admin") adds and removes people and closes accounts. A manager opens
and deletes no channel, so one mistake cannot wipe a team's conversation.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint

from cronbi_chat.live import retention
from cronbi_chat.sso.membership import is_manager

OWNER_ROLE = "Cronbi Chat Owner"
KIND_FIELDS = ("is_direct_message", "is_self_message", "is_thread", "is_dm_thread")


def is_owner() -> bool:
	"""The built-in Administrator carries every role, so the setup passes too."""
	return OWNER_ROLE in frappe.get_roles()


def only_owner_opens(doc, method=None) -> None:
	"""`before_insert` of a channel and of a workspace."""
	if doc.doctype == "Raven Channel":
		# A browser may send "0". Python takes that for true, the database for false.
		for field in KIND_FIELDS:
			doc.set(field, cint(doc.get(field)))
	if is_owner():
		return
	if doc.doctype == "Raven Workspace":
		frappe.throw(_("Only the chat owner can open a workspace."), frappe.PermissionError)
	# Set by server code only. A browser cannot send flags.
	if doc.flags.is_created_by_bot:
		return
	# Checked before the thread field: a browser may send both.
	if doc.is_direct_message or doc.is_self_message:
		if set((doc.channel_name or "").split(" _ ")) == {frappe.session.user}:
			return
		frappe.throw(
			_("Only the chat owner can start a direct message. Write in your channel instead."), frappe.PermissionError
		)
	if doc.is_thread:
		# Raven lets only people of the channel open one. The channel decides who reads it.
		doc.type = "Private"
		return
	frappe.throw(_("Only the chat owner can open a channel."), frappe.PermissionError)


def kind_stays(doc, method=None) -> None:
	"""`validate` of a channel: a channel, a thread and a direct message never turn into each other.

	The two people of a direct message stay the same too. Only a manager opens a private channel
	to everybody, because Raven makes the oldest member the admin when the last admin leaves.
	"""
	if doc.is_new():
		return
	fixed = [*KIND_FIELDS, "dm_user_1", "dm_user_2"] + ([] if is_manager() or is_owner() else ["type"])
	if any(doc.has_value_changed(field) for field in fixed):
		frappe.throw(_("The kind of a channel cannot be changed."), frappe.PermissionError)


def may(doc, user=None, ptype=None) -> bool:
	"""`has_permission` of a channel and of a workspace: this app only narrows who deletes one."""
	if ptype != "delete":
		return True
	if doc.doctype == "Raven Channel" and retention.holds_texts(doc.name):
		return False
	return bool(doc.get("is_thread")) or OWNER_ROLE in frappe.get_roles(user)


def ensure_role() -> None:
	"""`after_install` and `after_migrate` hook."""
	if not frappe.db.exists("Role", OWNER_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": OWNER_ROLE, "desk_access": 1}).insert(ignore_permissions=True)


def ensure_owner(emails: list[str]) -> None:
	"""Without an owner nobody could open a channel. An owner chosen on the site is kept."""
	ensure_role()
	holders = frappe.get_all(
		"Has Role", {"role": OWNER_ROLE, "parenttype": "User", "parent": ["!=", "Administrator"]}, pluck="parent"
	)
	if holders and frappe.db.exists("User", {"name": ["in", holders], "enabled": 1}):
		return
	for email in emails:
		if frappe.db.exists("User", {"name": email, "enabled": 1}):
			frappe.get_doc("User", email).add_roles(OWNER_ROLE)
			return
	print("Cronbi Chat: this site has no chat owner. A System Manager gives somebody the role Cronbi Chat Owner.")
