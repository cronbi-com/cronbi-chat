"""How long the texts of live support stay.

The project owner decided on 25 December 2026: at least three years. The texts of a
conversation are deleted for good three years after its last message, with the files in it.
A line without personal data stays as the proof of the deletion. A visitor may ask for an
earlier deletion; a chat manager then uses the button on the record of the conversation.

No scheduled job: this runs after live support requests and on every migrate.
"""

from __future__ import annotations

import json
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_years, now_datetime

from cronbi_chat.live import service
from cronbi_chat.live.messages import is_note
from cronbi_chat.people import CHAT_MANAGER
from cronbi_chat.sso import membership

YEARS = 3
# After this many days nobody can continue a conversation, so what ties it to a browser goes.
BROWSER_DAYS = 30
BATCH = 50
# Each one deletes many rows, and a visitor's request carries the work.
DELETE_BATCH = 3
# A conversation that could not be deleted is tried again after a day.
PAUSE_SECONDS = 24 * 60 * 60


def apply() -> None:
	_forget_browsers()
	_delete_old_texts()


def apply_on_migrate() -> None:
	"""`after_migrate` hook."""
	frappe.db.savepoint("cronbi_chat_retention")
	try:
		apply()
	except Exception:
		# A fault here must not fail a deployment. The error log has the details.
		frappe.db.rollback(save_point="cronbi_chat_retention")
		frappe.log_error(title="Cronbi Chat: old live support texts could not be deleted")


@frappe.whitelist(methods=["POST"])
def delete_now(conversation: str) -> None:
	"""A visitor asked for the deletion of the own texts."""
	if getattr(frappe.local, membership.SSO_REQUEST, False):
		frappe.throw(_("Conversations are deleted on the chat site only."), frappe.PermissionError)
	frappe.only_for((CHAT_MANAGER, "System Manager"))
	# The lock comes before the first ordinary read, so the list of messages below is complete.
	service._new_transaction()
	row = frappe.db.get_value(
		service.CONVERSATION,
		{"name": conversation, "status": ["!=", "Deleted"]},
		["name", "thread"],
		as_dict=True,
		for_update=True,
	)
	if not row:
		frappe.throw(_("The texts of this conversation are deleted already."))
	_delete_texts(row)


def holds_texts(channel: str) -> bool:
	"""Is this the thread of a conversation, or a channel with such threads? Then nobody deletes it by hand."""
	conversation, message = frappe.qb.DocType(service.CONVERSATION), frappe.qb.DocType("Raven Message")
	return bool(
		frappe.qb.from_(conversation)
		.left_join(message)
		.on(message.name == conversation.thread)
		.select(conversation.name)
		.where(conversation.thread.isnotnull() & (conversation.status != "Deleted"))
		.where((conversation.thread == channel) | (message.channel_id == channel))
		.limit(1)
		.run()
	)


def may_delete_message(doc, user=None, ptype=None) -> bool:
	"""`has_permission` of a message. In Raven an admin of the channel may delete what a bot wrote,
	and a bot writes the texts of the visitor.

	Files sent together stay inside if their last message is a note or answers one. That message
	goes together with them or after them.
	"""
	if ptype != "delete":
		return True
	if not doc.is_bot_message:
		return not (
			doc.message_batch_id
			and (
				is_note(doc.text)
				or (doc.linked_message and not frappe.db.exists(service.LINK, {"message": doc.linked_message}))
			)
			and frappe.db.exists(
				"Raven Message",
				{
					"channel_id": doc.channel_id,
					"message_batch_id": doc.message_batch_id,
					"name": ["!=", doc.name],
					"message_type": ["in", ["File", "Image"]],
				},
			)
			and frappe.db.exists(service.CONVERSATION, {"thread": doc.channel_id})
		)
	return not frappe.db.exists(
		service.CONVERSATION, {"thread": ["in", [doc.name, doc.channel_id]], "status": ["!=", "Deleted"]}
	)


def _forget_browsers() -> None:
	old = frappe.get_all(
		service.CONVERSATION,
		{"start_key": ["is", "set"], "last_seen": ["<", now_datetime() - timedelta(days=BROWSER_DAYS)]},
		pluck="name",
		limit=BATCH,
	)
	if not old:
		return
	frappe.db.delete(service.LINK, {"conversation": ["in", old]})
	frappe.db.set_value(
		service.CONVERSATION,
		{"name": ["in", old], "status": ["!=", "Deleted"]},
		{"status": "Closed", "token_hash": None, "start_key": None},
		update_modified=False,
	)


def _delete_old_texts() -> None:
	limit = add_years(now_datetime(), -YEARS)
	left = DELETE_BATCH
	for row in frappe.get_all(
		service.CONVERSATION,
		{"status": ["!=", "Deleted"], "last_seen": ["<", limit]},
		["name", "thread"],
		order_by="last_seen asc",
		limit=BATCH,
	):
		paused = f"cronbi_chat:retention_paused:{row.name}"
		if not left:
			return
		if frappe.cache.get_value(paused):
			continue
		# The team may have written after the visitor left. The last message counts.
		last = row.thread and frappe.db.get_value(
			"Raven Message", {"channel_id": row.thread}, "creation", order_by="creation desc"
		)
		if last and last >= limit:
			frappe.db.set_value(service.CONVERSATION, row.name, "last_seen", last, update_modified=False)
			continue
		left -= 1
		frappe.db.savepoint("cronbi_chat_old_texts")
		try:
			_delete_texts(row)
		except Exception:
			# One broken conversation must not keep the others.
			frappe.db.rollback(save_point="cronbi_chat_old_texts")
			frappe.cache.set_value(paused, 1, expires_in_sec=PAUSE_SECONDS)
			frappe.log_error(title="Cronbi Chat: old live support texts could not be deleted")


def _delete_texts(row) -> None:
	# A request of the visitor locks the conversation too. Whoever comes second sees what the first one did.
	if frappe.db.get_value(service.CONVERSATION, row.name, "status", for_update=True) in (None, "Deleted"):
		return
	if row.thread:
		messages = frappe.get_all("Raven Message", {"channel_id": row.thread}, pluck="name") + [row.thread]
		for file in frappe.get_all(
			"File", {"attached_to_doctype": "Raven Message", "attached_to_name": ["in", messages]}, pluck="name"
		):
			_delete("File", file)
		# The thread carries the name of the message it hangs on. That message quotes the visitor too.
		_delete("Raven Channel", row.thread)
		_delete("Raven Message", row.thread)
		_delete_copies(row.thread, messages)
		# A comment names the file that was attached.
		frappe.db.delete("Comment", {"reference_doctype": "Raven Message", "reference_name": ["in", messages]})
	frappe.db.delete(service.LINK, {"conversation": row.name})
	frappe.db.set_value(
		service.CONVERSATION,
		row.name,
		{"status": "Deleted", "deleted_on": now_datetime(), "thread": None, "token_hash": None, "start_key": None},
		update_modified=False,
	)


def _delete_copies(thread: str, messages: list[str]) -> None:
	"""Frappe keeps a copy of a message that a person deleted by hand, and a list of its old texts."""
	copies = frappe.get_all(
		"Deleted Document",
		{"deleted_doctype": "Raven Message", "data": ["like", f'%"channel_id": "{thread}"%']},
		["name", "deleted_name"],
	)
	names = messages + [copy.deleted_name for copy in copies]
	frappe.db.delete("Deleted Document", {"deleted_doctype": "Raven Message", "deleted_name": ["in", names]})
	frappe.db.delete("Version", {"ref_doctype": "Raven Message", "docname": ["in", names]})
	# A file that was deleted by hand left its name there. Its copy does not say which conversation it was in.
	files = frappe.get_all(
		"Deleted Document",
		{"deleted_doctype": "File", "data": ["like", '%"attached_to_doctype": "Raven Message"%']},
		["name", "data"],
	)
	gone = [file.name for file in files if json.loads(file.data).get("attached_to_name") in set(names)]
	if gone:
		frappe.db.delete("Deleted Document", {"name": ["in", gone]})


def _delete(doctype: str, name: str) -> None:
	if frappe.db.exists(doctype, name):
		frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)
