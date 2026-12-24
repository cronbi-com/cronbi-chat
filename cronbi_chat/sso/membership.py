"""Who may be signed in from a panel: the members of the source's sign-on channels.

People are managed in one place only, in Raven's own channel screen. There is no
second list. A source names its sign-on channels, a site administrator sets them.

A membership may open a panel only if it can be trusted. In Raven every member of
a private channel may add any person of the workspace. In a sign-on channel that
would let a member of one project bring in a person of another project, and that
project's panel could then sign in as that person. So in these channels only a
chat manager may add people. Every other channel keeps Raven's own rule.
"""

from __future__ import annotations

import frappe
from frappe import _

MANAGER_ROLES = ("Raven Admin", "System Manager")


def may_sign_in(source_key: str, user: str) -> bool:
	"""Is the person a member of one of the source's sign-on channels right now?"""
	channels = frappe.get_all(
		"Cronbi Chat SSO Channel",
		filters={"parent": source_key, "parenttype": "Cronbi Chat Source"},
		pluck="channel",
	)
	if not channels:
		return False
	# Checked again here: a channel's own admin may have opened it to everybody since.
	private = frappe.get_all(
		"Raven Channel",
		filters={
			"name": ["in", channels],
			"type": "Private",
			"is_archived": 0,
			"is_thread": 0,
			"is_direct_message": 0,
		},
		pluck="name",
	)
	return bool(
		private and frappe.db.exists("Raven Channel Member", {"channel_id": ["in", private], "user_id": user})
	)


def is_sign_on_channel(channel: str) -> bool:
	return bool(
		frappe.db.exists("Cronbi Chat SSO Channel", {"channel": channel, "parenttype": "Cronbi Chat Source"})
	)


def only_managers_add_people(doc, method=None) -> None:
	"""`validate` of a channel membership: a new one, or one moved to another person or channel."""
	if not (doc.is_new() or doc.has_value_changed("user_id") or doc.has_value_changed("channel_id")):
		return
	if not is_sign_on_channel(doc.channel_id):
		return
	if frappe.db.get_value("Raven User", doc.user_id, "type") == "Bot":
		return
	if set(MANAGER_ROLES) & set(frappe.get_roles()):
		return
	frappe.throw(
		_("This channel opens a panel. Only a chat manager can add people to it."), frappe.PermissionError
	)
