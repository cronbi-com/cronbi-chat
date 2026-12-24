"""Who can read the live support conversations of a channel: its people, and nobody else.

Every person of the channel is put into the thread of each conversation. Raven
keeps those memberships apart from the channel, so they must end together.
"""

from __future__ import annotations

import frappe

CONVERSATION = "Cronbi Chat Live Conversation"
MEMBER = "Raven Channel Member"


def leave_conversations(doc, method=None) -> None:
	"""`after_delete` of a channel membership: the person leaves the channel's conversations."""
	threads = _conversations_of(doc.channel_id, doc.user_id)
	if not threads:
		return
	from raven.utils import delete_channel_members_cache

	# Without Raven's own delete: it writes a line into each thread and calls the push server each time.
	frappe.db.delete(MEMBER, {"user_id": doc.user_id, "channel_id": ["in", threads]})
	for thread in threads:
		delete_channel_members_cache(thread)
	frappe.enqueue(
		"cronbi_chat.live.people.stop_push", user=doc.user_id, threads=threads, enqueue_after_commit=True
	)


def stop_push(user: str, threads: list[str]) -> None:
	from raven.notification import unsubscribe_user_to_topic

	for thread in threads:
		if not frappe.db.exists(MEMBER, {"channel_id": thread, "user_id": user}):
			unsubscribe_user_to_topic(thread, user)


def _conversations_of(channel: str, user: str) -> list[str]:
	"""Threads of live support in this channel that the person is in.

	A conversation record is removed after some time, its thread stays. The bot
	that opened the thread still tells what it is.
	"""
	threads = frappe.get_all(MEMBER, {"user_id": user}, pluck="channel_id")
	if not threads:
		return []
	roots = frappe.get_all(
		"Raven Message",
		{"name": ["in", threads], "channel_id": channel, "is_thread": 1, "is_bot_message": 1},
		["name", "bot"],
	)
	if not roots:
		return []
	bots = set(frappe.get_all("Cronbi Chat Live Site", pluck="bot"))
	known = set(
		frappe.get_all(CONVERSATION, {"thread": ["in", [root.name for root in roots]]}, pluck="thread")
	)
	return [root.name for root in roots if root.bot in bots or root.name in known]
