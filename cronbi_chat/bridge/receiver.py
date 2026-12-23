"""Receives signed ticket events from CRM sites and posts them to Raven channels.

One chat site serves many CRM sites. Each CRM site is a `Cronbi Chat Source`
with its own signing key and its own project-to-channel routes. A source can
only post into the channels of its own routes. Adding a site is configuration:
a new source record, no code.

Order of checks: size, signature and time window, payload, route, link, replay.

The size check here is a second line. Frappe has read the body by then, so the
proxy in front of the site must also limit the request size.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from urllib.parse import unquote, urlparse

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import escape_html

from cronbi_chat.bridge import auth

MAX_BODY_BYTES = 64 * 1024
MAX_TEXT_CHARS = 1500
MAX_SUBJECT_CHARS = 300
MAX_URL_CHARS = 500
# Ids are joined into unique keys, so they stay short, ASCII and free of ":".
EVENT_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
SHORT_ID = re.compile(r"[A-Za-z0-9._-]{1,40}")
UNIQUE_ERRORS = (frappe.DuplicateEntryError, frappe.UniqueValidationError)
EVENT_TYPES = (
	"ticket.created",
	"ticket.customer_message",
	"ticket.agent_reply",
	"ticket.assigned",
	"ticket.status_changed",
)


class BridgeError(Exception):
	def __init__(self, status: int, code: str, message: str):
		super().__init__(message)
		self.status = status
		self.code = code


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=600, seconds=60)
def receive():
	"""HTTP entry point: POST /api/method/cronbi_chat.bridge.receiver.receive"""
	try:
		result = handle(dict(frappe.request.headers), frappe.request.get_data())
	except BridgeError as error:
		frappe.db.rollback()
		frappe.local.response["http_status_code"] = error.status
		return {"ok": False, "code": error.code}
	return {"ok": True, **result}


def handle(headers: Mapping[str, str], body: bytes, now: float | None = None) -> dict:
	"""Check one request and post it. Raises `BridgeError` when it is refused."""
	if len(body) > MAX_BODY_BYTES:
		raise BridgeError(413, "too-large", "The request body is too large.")

	authenticated = auth.authenticate(headers, body, now)
	if not authenticated:
		raise BridgeError(401, "unauthorized", "The request is not authorized.")
	source, event_id = authenticated

	data = _parse(body, event_id)
	project = data["project"]
	ticket = data["ticket"]

	channel = source.channel_for(project)
	if not channel:
		raise BridgeError(422, "no-route", "This source has no channel for the project.")
	if not _link_belongs_to(ticket["url"], source.base_url):
		raise BridgeError(422, "bad-link", "The ticket link is outside the source address.")

	event_key = f"{source.name}:{event_id}"
	existing = frappe.db.get_value("Cronbi Chat Event", {"event_key": event_key}, "message")
	if existing is not None:
		return {"status": "duplicate", "message": existing}

	frappe.db.savepoint("cronbi_chat_event")
	try:
		event = frappe.get_doc(
			{
				"doctype": "Cronbi Chat Event",
				"event_key": event_key,
				"source": source.name,
				"event_id": event_id,
				"event_type": data["type"],
				"project": project,
				"ticket_code": ticket["code"],
			}
		).insert(ignore_permissions=True)
	except UNIQUE_ERRORS:
		# Two copies of the same request arrived together. The other one posts.
		frappe.db.rollback(save_point="cronbi_chat_event")
		message = frappe.db.get_value("Cronbi Chat Event", {"event_key": event_key}, "message")
		return {"status": "duplicate", "message": message or ""}

	message = _post(source, channel, data)
	event.db_set("message", message, update_modified=False)
	return {"status": "posted", "message": message}


def _parse(body: bytes, event_id: str) -> dict:
	try:
		data = json.loads(body.decode("utf-8"))
	except (UnicodeDecodeError, ValueError) as error:
		raise BridgeError(400, "invalid", "The body is not valid JSON.") from error

	ticket = data.get("ticket") if isinstance(data, dict) else None
	valid = (
		isinstance(data, dict)
		and isinstance(ticket, dict)
		and data.get("event_id") == event_id
		and _matches(EVENT_ID, event_id)
		and data.get("type") in EVENT_TYPES
		and _matches(SHORT_ID, data.get("project"))
		and _matches(SHORT_ID, ticket.get("code"))
		and _is_text(ticket.get("subject"))
		and _is_text(ticket.get("url"))
		and len(ticket["url"]) <= MAX_URL_CHARS
		and _is_optional_text(ticket.get("status"))
		and _is_optional_text(data.get("text"))
		and all(_is_optional_person(data.get(key)) for key in ("customer", "actor", "assignee"))
	)
	if not valid:
		raise BridgeError(400, "invalid", "The event has missing or unknown fields.")
	return data


def _matches(pattern: re.Pattern, value) -> bool:
	return isinstance(value, str) and bool(pattern.fullmatch(value))


def _is_text(value) -> bool:
	return isinstance(value, str) and bool(value.strip())


def _is_optional_text(value) -> bool:
	return value is None or isinstance(value, str)


def _is_optional_person(value) -> bool:
	return value is None or (isinstance(value, dict) and _is_optional_text(value.get("name")))


def _link_belongs_to(url: str, base_url: str) -> bool:
	# Browsers read a backslash and an encoded dot as path parts. Both are refused.
	if "\\" in url or "\\" in unquote(url):
		return False
	link, base = urlparse(url), urlparse(base_url)
	if link.scheme not in ("http", "https") or link.scheme != base.scheme or link.netloc != base.netloc:
		return False
	path = unquote(link.path)
	if ".." in path.split("/"):
		return False
	base_path = base.path.rstrip("/")
	return not base_path or path == base_path or path.startswith(base_path + "/")


def _post(source, channel: str, data: dict) -> str:
	"""Post the event. The first event of a ticket opens its root message.

	A ticket keeps one root message per channel. The stored root is used only
	while it still exists and still belongs to the channel of the current
	route. Otherwise a new root is posted in the current channel.
	"""
	bot = frappe.get_doc("Raven Bot", source.bot)
	lang = frappe.db.get_single_value("System Settings", "language") or "en"
	ticket = data["ticket"]
	thread_key = f"{source.name}:{data['project']}:{ticket['code']}"
	row = frappe.db.get_value(
		"Cronbi Chat Ticket Thread",
		{"thread_key": thread_key},
		["name", "root_message", "channel", "source", "project"],
		as_dict=True,
		# Two events of one ticket wait for each other here.
		for_update=True,
	)
	usable = bool(
		row
		and row.source == source.name
		and row.project == data["project"]
		and row.channel == channel
		and row.root_message
		and frappe.db.exists("Raven Message", row.root_message)
	)

	if usable:
		root = row.root_message
	else:
		row_name = row.name if row else _reserve_thread_row(source, data, thread_key)
		root = bot.send_message(channel_id=channel, text=_root_text(data, lang))
		frappe.db.set_value(
			"Cronbi Chat Ticket Thread",
			row_name,
			{
				"source": source.name,
				"project": data["project"],
				"ticket_code": ticket["code"],
				"channel": channel,
				"root_message": root,
			},
			update_modified=False,
		)
		if data["type"] == "ticket.created":
			return root

	reply = _reply_text(data, lang)
	if not reply:
		return root

	# In Raven a thread is a channel named after its first message. A person may
	# have opened the thread already: then it is used, not created again.
	if frappe.db.exists("Raven Channel", root):
		thread_channel = root
	else:
		from raven.api.threads import make_thread

		root_doc = frappe.get_doc("Raven Message", root)
		thread_channel = make_thread(root_doc, creator=bot.raven_user, ignore_permissions=True)["thread_id"]
	return bot.send_message(channel_id=thread_channel, text=reply)


def _reserve_thread_row(source, data: dict, thread_key: str) -> str:
	"""Create the ticket's row before its root message is posted.

	If another event of the same new ticket is doing the same right now, this
	request stops before it posts anything and the sender tries again.
	"""
	frappe.db.savepoint("cronbi_chat_thread")
	try:
		return (
			frappe.get_doc(
				{
					"doctype": "Cronbi Chat Ticket Thread",
					"thread_key": thread_key,
					"source": source.name,
					"project": data["project"],
					"ticket_code": data["ticket"]["code"],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
	except UNIQUE_ERRORS as error:
		frappe.db.rollback(save_point="cronbi_chat_thread")
		raise BridgeError(409, "retry", "The ticket thread is being created.") from error


def _root_text(data: dict, lang: str) -> str:
	ticket = data["ticket"]
	title = _("New support ticket", lang) if data["type"] == "ticket.created" else _("Support ticket", lang)
	subject = ticket["subject"].strip()[:MAX_SUBJECT_CHARS]
	lines = [
		f"<p><strong>{title}: {escape_html(ticket['code'])}</strong></p>",
		f"<p>{_('Subject', lang)}: {escape_html(subject)}</p>",
	]
	customer = _name_of(data.get("customer"))
	if customer:
		lines.append(f"<p>{_('Customer', lang)}: {escape_html(customer)}</p>")
	link_label = _("Open the ticket in the panel", lang)
	lines.append(f'<p><a href="{escape_html(ticket["url"])}">{link_label}</a></p>')
	return "".join(lines)


def _reply_text(data: dict, lang: str) -> str:
	kind = data["type"]
	excerpt = escape_html((data.get("text") or "").strip()[:MAX_TEXT_CHARS])
	actor = escape_html(_name_of(data.get("actor")))

	if kind == "ticket.customer_message":
		headline = _("The customer wrote a new message.", lang)
	elif kind == "ticket.agent_reply":
		if actor:
			headline = _("{0} replied to the customer.", lang).format(actor)
		else:
			headline = _("A reply was sent to the customer.", lang)
	elif kind == "ticket.assigned":
		assignee = escape_html(_name_of(data.get("assignee")))
		if not assignee:
			return ""
		return "<p>" + _("The ticket was assigned to {0}.", lang).format(assignee) + "</p>"
	elif kind == "ticket.status_changed":
		status = escape_html((data["ticket"].get("status") or "").strip())
		if not status:
			return ""
		return "<p>" + _("The ticket status is now “{0}”.", lang).format(status) + "</p>"
	else:
		return ""

	text = f"<p><strong>{headline}</strong></p>"
	if excerpt:
		text += f"<p>{excerpt}</p>"
	return text


def _name_of(person) -> str:
	if isinstance(person, dict) and isinstance(person.get("name"), str):
		return person["name"].strip()
	return ""
