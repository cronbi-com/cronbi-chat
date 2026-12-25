"""Who may be signed in from a panel: the members of the source's sign-on channels.

People are managed in one place only, in Raven's own channel screen. There is no
second list. A source names its sign-on channels, a site administrator sets them.

A membership may open a panel only if it can be trusted. In Raven every member of
a private channel may add any person of the workspace. In a sign-on channel that
would let a member of one project bring in a person of another project, and that
project's panel could then sign in as that person. So in these channels only a
chat manager may add people, and only from the chat site itself: a session that a
panel opened never adds people, because a broken panel could open one for the
manager.

In every other channel a chat manager adds people too, there also from a panel.
"""

from __future__ import annotations

import frappe
from frappe import _

MANAGER_ROLES = ("Raven Admin", "System Manager")
# Set on `frappe.local` by the guard when a request carries a token that a panel opened.
SSO_REQUEST = "cronbi_chat_sso_request"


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
		private
		and frappe.db.exists("Raven User", {"name": user, "user": user})
		and frappe.db.exists("Raven Channel Member", {"channel_id": ["in", private], "user_id": user})
	)


def is_sign_on_channel(channel: str) -> bool:
	return bool(
		frappe.db.exists("Cronbi Chat SSO Channel", {"channel": channel, "parenttype": "Cronbi Chat Source"})
	)


def only_managers_add_people(doc, method=None) -> None:
	"""`validate` of a channel membership: a new one, or one moved to another person or channel."""
	if not (doc.is_new() or doc.has_value_changed("user_id") or doc.has_value_changed("channel_id")):
		return
	# A bot has no account. The type field is not used here: people can edit their own profile.
	if not frappe.db.exists("User", doc.user_id):
		return
	channel = frappe.db.get_value(
		"Raven Channel", doc.channel_id, ["is_thread", "is_direct_message", "dm_user_1", "dm_user_2"], as_dict=True
	)
	# These two rules hold for a manager too. Nobody enters the private conversation of others.
	if channel and channel.is_direct_message:
		if doc.user_id in (channel.dm_user_1, channel.dm_user_2):
			return
		frappe.throw(_("Nobody can be added to a direct message."), frappe.PermissionError)
	if channel and channel.is_thread:
		if _reads_the_channel_of(doc.channel_id, doc.user_id):
			return
		frappe.throw(_("Only people of the channel can be in its threads."), frappe.PermissionError)
	if is_manager() and not (getattr(frappe.local, SSO_REQUEST, False) and is_sign_on_channel(doc.channel_id)):
		return
	if not is_sign_on_channel(doc.channel_id):
		frappe.throw(_("Only a chat manager can add people to a channel."), frappe.PermissionError)
	frappe.throw(
		_("This channel opens a panel. Only a chat manager can add people to it, on the chat site."),
		frappe.PermissionError,
	)


def _reads_the_channel_of(thread: str, user: str) -> bool:
	"""A thread carries the name of the message it hangs on."""
	parent = frappe.db.get_value("Raven Message", thread, "channel_id")
	return bool(parent and frappe.has_permission("Raven Channel", "read", parent, user=user))


def is_manager() -> bool:
	return bool(set(MANAGER_ROLES) & set(frappe.get_roles()))


def only_managers_rename(doc, method=None, old=None, new=None, merge=False) -> None:
	"""`before_rename` of a channel and of a chat profile.

	Frappe rewrites the links of a renamed record without running `validate`. Merging a
	channel would move its members, and renaming a profile would hand its memberships to
	another name. Changing only the name of a channel stays free.
	"""
	if (merge or doc.doctype == "Raven User") and not is_manager():
		frappe.throw(_("Only a chat manager can rename this record"), frappe.PermissionError)
