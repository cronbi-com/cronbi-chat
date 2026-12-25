"""Who can read and write in the threads of a channel: its people, and nobody else.

Raven keeps the people of a thread apart from the people of its channel. Somebody who
was taken out of a channel would go on writing in its threads, live support included.
So both memberships end together.
"""

from __future__ import annotations

import frappe

MEMBER = "Raven Channel Member"


def leave_threads(doc, method=None) -> None:
	"""`after_delete` of a channel membership: the person leaves the channel's threads."""
	threads = _threads_of(doc.channel_id, doc.user_id)
	if not threads:
		return
	from raven.utils import delete_channel_members_cache

	# Without Raven's own delete: it writes a line into each thread and calls the push server each time.
	frappe.db.delete(MEMBER, {"user_id": doc.user_id, "channel_id": ["in", threads]})
	for thread in threads:
		delete_channel_members_cache(thread)
	frappe.enqueue(
		"cronbi_chat.thread_people.stop_push", user=doc.user_id, threads=threads, enqueue_after_commit=True
	)


def stop_push(user: str, threads: list[str]) -> None:
	from raven.notification import unsubscribe_user_to_topic

	for thread in threads:
		if not frappe.db.exists(MEMBER, {"channel_id": thread, "user_id": user}):
			unsubscribe_user_to_topic(thread, user)


def _threads_of(channel: str, user: str) -> list[str]:
	"""Threads of this channel that the person is in. A thread carries the name of the message it hangs on."""
	threads = frappe.get_all(MEMBER, {"user_id": user}, pluck="channel_id")
	return frappe.get_all(
		"Raven Message", {"name": ["in", threads or [""]], "channel_id": channel, "is_thread": 1}, pluck="name"
	)
