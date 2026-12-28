"""What the chat inside a panel needs and Raven has no fitting address for.

Raven's own web page edits a message through Frappe's general record API. A session that a panel
opened may not use that API (see `cronbi_chat.sso.guard`), so there is one narrow way to edit.

Raven's search also finds messages of open channels the person never joined. A panel shows only
the channels of the person, so this search starts from the memberships.
"""

from __future__ import annotations

import frappe
from bs4 import BeautifulSoup
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint
from raven.api.raven_channel import get_channel_list

MAX_HTML_CHARS = 60_000
MIN_SEARCH_CHARS, MAX_SEARCH_CHARS = 2, 100
MAX_FOUND = 30
SEARCHES_PER_MINUTE = 60
EXCERPT_CHARS = 160
BEFORE_CHARS = 40
# Two letters that the database and Python compare differently. Each stays one character long.
TURKISH_LOWER = str.maketrans({"I": "ı", "İ": "i"})
TURKISH_UPPER = str.maketrans({"i": "İ", "ı": "I"})
FOLD = str.maketrans({"I": "i", "İ": "i", "ı": "i"})


def refuse():
	"""One answer for a missing and for a forbidden message, so nobody learns which messages exist."""
	frappe.clear_messages()  # Frappe has written down why it refused.
	raise frappe.PermissionError


@frappe.whitelist(methods=["POST"])
def edit(message: str, text: str) -> None:
	"""POST /api/method/cronbi_chat.panel.messages.edit

	Changes the text of the person's own message. Raven's rule decides who may write.
	"""
	if not frappe.db.exists("Raven Message", message):
		refuse()
	doc = frappe.get_doc("Raven Message", message)
	# Raven's write rule looks at the thread only, its read rule also at the channel of the thread.
	if not (doc.has_permission("read") and doc.has_permission("write")):
		refuse()
	# A bot's message is stored under the person whose request made the bot write.
	if doc.is_bot_message or doc.owner != frappe.session.user or doc.message_type != "Text":
		frappe.throw(_("Only your own text messages can be edited."), frappe.PermissionError)
	if len(text) > MAX_HTML_CHARS:
		frappe.throw(_("The message is too long."))
	if not BeautifulSoup(text, "html.parser").get_text(strip=True):
		frappe.throw(_("The message is empty."))
	doc.text = text
	# The document of Raven's own editor. It would bring the old text back there.
	doc.json = None
	doc.save()


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=SEARCHES_PER_MINUTE, seconds=60, ip_based=False, user_based=True)
def search(text: str) -> dict:
	"""POST /api/method/cronbi_chat.panel.messages.search

	Messages and file names in the person's channels and in the threads there, newest first.
	"""
	text = " ".join(text.split())
	if not MIN_SEARCH_CHARS <= len(text) <= MAX_SEARCH_CHARS:
		frappe.throw(_("Write between {0} and {1} characters.").format(MIN_SEARCH_CHARS, MAX_SEARCH_CHARS))
	channels = _own_channels()
	if not channels:
		return {"messages": [], "more": False}

	# A thread has the name of the message it was opened on. That message is in the channel.
	roots = frappe.get_all(
		"Raven Message", {"is_thread": 1, "channel_id": ["in", channels]}, ["name", "channel_id"]
	)
	parents = {root.name: root.channel_id for root in roots}
	message = frappe.qb.DocType("Raven Message")
	matches = None
	for pattern in _patterns(text):
		matches = (
			message.content.like(pattern) if matches is None else matches | message.content.like(pattern)
		)
	rows = (
		frappe.qb.from_(message)
		.select(
			message.name,
			message.channel_id,
			message.owner,
			message.is_bot_message,
			message.bot,
			message.creation,
			message.message_type,
			message.content,
		)
		.where(message.channel_id.isin([*channels, *parents]))
		.where(message.message_type != "System")
		.where(matches)
		.orderby(message.creation, order=frappe.qb.desc)
		.orderby(message.name, order=frappe.qb.desc)
		.limit(MAX_FOUND + 1)
		.run(as_dict=True)
	)
	return {
		"messages": [_found(row, parents.get(row.channel_id), text) for row in rows[:MAX_FOUND]],
		"more": len(rows) > MAX_FOUND,
	}


def _own_channels() -> list[str]:
	"""Raven's own list, without what the person did not join and without direct messages.

	The panel has no page for a direct message.
	"""
	return [
		channel.name
		for channel in get_channel_list(hide_archived=True)
		if channel.member_id and not cint(channel.is_direct_message)
	]


def _patterns(text: str) -> list[str]:
	"""The database takes `I` for `i`, but not for `ı`. So the Turkish spellings are asked for as well."""
	spellings = (text, text.translate(TURKISH_LOWER).lower(), text.translate(TURKISH_UPPER).upper())
	return [
		"%" + spelling.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
		for spelling in dict.fromkeys(spellings)
	]


def _found(row, parent: str | None, text: str) -> dict:
	content = " ".join((row.pop("content") or "").split())
	place = content.translate(FOLD).lower().find(text.translate(FOLD).lower())
	start = max(place - BEFORE_CHARS, 0)
	excerpt = content[start : start + EXCERPT_CHARS]
	return {
		**row,
		"channel_id": parent or row.channel_id,
		"thread": row.channel_id if parent else None,
		"excerpt": ("…" if start else "") + excerpt + ("…" if start + EXCERPT_CHARS < len(content) else ""),
	}
