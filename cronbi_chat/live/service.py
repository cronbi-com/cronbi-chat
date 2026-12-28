"""Live support: visitors of a public website write to a Raven channel.

A visitor has no account. The first message opens one message and its thread in
the channel of the website, posted by a bot. People answer in that thread.

What a visitor can read is decided in one place, `_visible_messages`: the own
messages and what people write in the own thread: plain texts, PDF files and
pictures. Everything else stays inside: bot and system messages, other files,
forwarded messages and messages that start with "not:", with the files sent
together with them.

The visitor's token travels in request and response bodies, never in an
address. Only its hash is stored. The texts are stored in Raven only.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.utils import escape_html, get_system_timezone, now_datetime

from cronbi_chat import teams
from cronbi_chat.cronbi_chat.doctype.cronbi_chat_live_site.cronbi_chat_live_site import SITE_KEY, usable_channel
from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import known_origins, normalise_origin
from cronbi_chat.live import files, limits, messages

SITE = "Cronbi Chat Live Site"
CONVERSATION = "Cronbi Chat Live Conversation"
LINK = "Cronbi Chat Live Message"

MAX_BODY_BYTES = 16 * 1024
MAX_TEXT_CHARS = 2000
MAX_NAME_CHARS = 60
MAX_PAGE_CHARS = 300
MAX_EXCERPT_CHARS = 140
# A longer conversation needs a new one. All of it is shown: nothing the visitor wrote drops out.
MAX_VISITOR_MESSAGES = 300
MAX_SHOWN_MESSAGES = 600
MAX_THREAD_PEOPLE = 50
TOKEN_LIFETIME = timedelta(hours=24)
# The working hours are the ones of the team. A new Frappe site may run on another clock.
TEAM_ZONE = ZoneInfo("Europe/Istanbul")
SEEN_STEP = timedelta(minutes=1)
CURSOR_CACHE_SECONDS = 120
TOKEN = re.compile(r"[A-Za-z0-9_-]{20,100}")
CLIENT_ID = re.compile(r"[A-Za-z0-9-]{16,64}")
UNIQUE_ERRORS = (frappe.DuplicateEntryError, frappe.UniqueValidationError)


class LiveError(Exception):
	"""A refusal. The code is all a visitor learns, the reason stays here."""

	def __init__(self, status: int, code: str, retry_after: int = 0):
		super().__init__(code)
		self.status = status
		self.code = code
		self.retry_after = retry_after


def handle(action: str, origin: str, body: bytes, ip: str) -> dict:
	address = limits.address_of(ip)
	if not address:
		limits.warn_about_shared_address()
	_count_address(limits.REQUESTS_PER_IP, address)
	data = _parse(body)
	site = _site_for(data.get("site"), origin)
	return ACTIONS[action](site, data, address)


def team_clock() -> datetime:
	return datetime.now(TEAM_ZONE).replace(tzinfo=None)


# --- The six actions -------------------------------------------------------


def _config(site, data: dict, address: str) -> dict:
	# The website speaks Turkish or it gets the English sentences. A missing
	# sentence is empty: the website then uses its own ready sentence.
	suffix = "" if data.get("lang") in (None, "tr") else "_en"
	is_open = site.is_open(team_clock())
	return {
		"welcome": site.get("welcome_text" + suffix) or "",
		"privacy_url": site.get("privacy_url" + suffix) or site.privacy_url,
		"open": is_open,
		"outside_hours": "" if is_open else site.get("outside_hours_text" + suffix) or "",
		"max_text": MAX_TEXT_CHARS,
	}


def _start(site, data: dict, address: str) -> dict:
	text = _text_of(data)
	name = data.get("name")
	if name is not None and not isinstance(name, str):
		raise LiveError(400, "invalid")
	name = messages.clean_line(name or "", MAX_NAME_CHARS)
	start_key = _hash(f"{site.name}:{_client_id(data)}")
	_count_address(limits.STARTS_PER_IP, address)
	_count_address(limits.STARTS_PER_IP_AND_DAY, address)
	if network := limits.network_of(address):
		_count(limits.STARTS_PER_NETWORK, network)
	_count(limits.STARTS_PER_SITE, site.name)

	token = secrets.token_urlsafe(32)
	frappe.db.savepoint("cronbi_chat_live_start")
	try:
		conversation = frappe.get_doc(
			{
				"doctype": CONVERSATION,
				"site": site.name,
				"status": "Open",
				"start_key": start_key,
				"token_hash": _hash(token),
				"last_seen": now_datetime(),
			}
		).insert(ignore_permissions=True)
	except UNIQUE_ERRORS:
		frappe.db.rollback(save_point="cronbi_chat_live_start")
		conversation = _resume_start(start_key, token)
		return {"token": token, **_finish_start(site, conversation, text, data, name)}

	bot = frappe.get_doc("Raven Bot", site.bot)
	lang = _site_language()
	root = bot.send_message(
		channel_id=site.channel, text=_root_html(site, name, _page_of(site, data.get("page")), text, lang)
	)
	thread = _open_thread(root, bot)
	bot.send_message(channel_id=thread, text=_notice_html(lang))
	conversation.db_set("thread", thread, update_modified=False)
	conversation.thread = thread
	return {"token": token, **_finish_start(site, conversation, text, data, name)}


def _finish_start(site, conversation, text: str, data: dict, name: str) -> dict:
	"""The part after the thread is open. A retry runs it again and adds only what is missing.

	Adding a person can call the push server, so the channel is released before.
	The people are in the thread before the first text, so everyone hears of it.
	"""
	_new_transaction()
	_add_people(conversation, site.channel)
	_new_transaction()
	if not _wait_for_other_request(conversation.name):
		raise LiveError(410, "gone")
	_post_visitor_text(site, conversation, text, _client_id(data), name)
	_new_transaction()
	return _state(conversation, None)


def _wait_for_other_request(name: str) -> bool:
	"""Lock the conversation. Two requests for it side by side would lock each other out.

	A locking read sees the newest state. The answer is False if the conversation was closed or deleted meanwhile.
	"""
	return frappe.db.get_value(CONVERSATION, name, "status", for_update=True) not in (None, "Closed", "Deleted")


def _resume_start(start_key: str, token: str):
	"""The browser sent its first message again, because it never got the answer.

	The key is a random value only that browser knows. The conversation gets a
	new token, the lost one ends.
	"""
	# The other request may have finished a moment ago. Read what it wrote.
	_new_transaction()
	row = frappe.db.get_value(
		CONVERSATION,
		{"start_key": start_key, "status": ["!=", "Closed"], "creation": [">", now_datetime() - timedelta(minutes=10)]},
		["name", "thread"],
		as_dict=True,
		for_update=True,
	)
	if not row or not row.thread:
		raise LiveError(410, "gone")
	frappe.db.set_value(CONVERSATION, row.name, "token_hash", _hash(token), update_modified=False)
	return row


def _send(site, data: dict, address: str) -> dict:
	conversation = _conversation_of(site, data)
	text = _text_of(data)
	client_id = _client_id(data)
	_count_address(limits.MESSAGES_PER_IP, address)
	_count(limits.MESSAGES_PER_CONVERSATION, conversation.name)
	if frappe.db.count(LINK, {"conversation": conversation.name}) >= MAX_VISITOR_MESSAGES and not frappe.db.exists(
		LINK, {"message_key": _message_key(conversation, client_id)}
	):
		raise LiveError(409, "full")
	# `close` and the clean-up lock the conversation first too. The other order could lock both out.
	if not _wait_for_other_request(conversation.name):
		raise LiveError(410, "gone")
	_post_visitor_text(site, conversation, text, client_id)
	frappe.db.set_value(
		CONVERSATION, conversation.name, {"status": "Open", "last_seen": now_datetime()}, update_modified=False
	)
	_new_transaction()
	return _state(conversation, data.get("cursor"))


def _poll(site, data: dict, address: str) -> dict:
	conversation = _conversation_of(site, data)
	_count(limits.POLLS_PER_CONVERSATION, conversation.name)
	now = now_datetime()
	if now - conversation.last_seen > SEEN_STEP:
		frappe.db.set_value(CONVERSATION, conversation.name, "last_seen", now, update_modified=False)
	return _state(conversation, data.get("cursor"))


def _file(site, data: dict, address: str) -> dict:
	"""One file of the own conversation. The rules are the ones of the list the visitor sees."""
	conversation = _conversation_of(site, data)
	_count(limits.FILES_PER_CONVERSATION, conversation.name)
	wanted = data.get("message")
	shown = _visible_messages(conversation, [row.name for row in _rows(conversation)])
	if any(message["id"] == wanted and "file" in message for message in shown):
		row = frappe.db.get_value("Raven Message", wanted, ["name", "owner", "file"], as_dict=True)
		if row and (answer := files.read(row)):
			return answer
	raise LiveError(404, "no-file")


def _close(site, data: dict, address: str) -> dict:
	conversation = _conversation_of(site, data)
	if not _wait_for_other_request(conversation.name):
		return {}
	frappe.db.set_value(
		CONVERSATION, conversation.name, {"status": "Closed", "token_hash": None}, update_modified=False
	)
	post_line(site.bot, conversation.thread, _("The visitor ended the conversation.", _site_language()))
	return {}


ACTIONS = {"config": _config, "start": _start, "send": _send, "poll": _poll, "file": _file, "close": _close}


# --- Who is asking? ----------------------------------------------------------


def _parse(body: bytes) -> dict:
	if len(body) > MAX_BODY_BYTES:
		raise LiveError(413, "too-large")
	try:
		data = json.loads(body.decode("utf-8"))
	except (UnicodeDecodeError, ValueError, RecursionError) as error:
		raise LiveError(400, "invalid") from error
	if not isinstance(data, dict):
		raise LiveError(400, "invalid")
	return data


def _site_for(site_key, origin: str):
	"""The site record, if it is on and this address may use it. Every refusal looks the same."""
	refused = LiveError(403, "unavailable")
	if not isinstance(site_key, str) or not SITE_KEY.fullmatch(site_key):
		raise refused
	if not frappe.db.exists(SITE, {"name": site_key, "enabled": 1}):
		raise refused
	site = frappe.get_cached_doc(SITE, site_key)
	address = _origin_of(origin)
	if not address or address not in site.origins():
		raise refused
	# Checked on every request: a channel's own admin may have opened it to everybody since.
	if not site.bot or not site.channel or not usable_channel(site.channel):
		raise refused
	return site


def _conversation_of(site, data: dict):
	token = data.get("token")
	row = None
	if isinstance(token, str) and TOKEN.fullmatch(token):
		row = frappe.db.get_value(
			CONVERSATION,
			{
				"token_hash": _hash(token),
				"site": site.name,
				"status": ["!=", "Closed"],
				"last_seen": [">", now_datetime() - TOKEN_LIFETIME],
			},
			["name", "thread", "last_seen"],
			as_dict=True,
		)
	# A person may have deleted the thread in Raven.
	if not row or not row.thread or not frappe.db.exists("Raven Channel", {"name": row.thread, "is_thread": 1}):
		raise LiveError(410, "gone")
	return row


def _text_of(data: dict) -> str:
	text = data.get("text")
	if not isinstance(text, str) or len(text) > MAX_TEXT_CHARS:
		raise LiveError(400, "invalid")
	text = messages.clean_text(text)
	if not text:
		raise LiveError(400, "invalid")
	return text


def _client_id(data: dict) -> str:
	value = data.get("client_id")
	if not isinstance(value, str) or not CLIENT_ID.fullmatch(value):
		raise LiveError(400, "invalid")
	return value


def _page_of(site, page) -> str:
	"""The page the visitor was on, without the query: it can hold personal data."""
	if not isinstance(page, str) or len(page) > MAX_BODY_BYTES:
		return ""
	try:
		parsed = urlparse(page)
	except ValueError:
		return ""
	origin = _origin_of(f"{parsed.scheme}://{parsed.netloc}")
	if not origin or origin not in site.origins():
		return ""
	return (origin + messages.clean_line(parsed.path, MAX_PAGE_CHARS))[:MAX_PAGE_CHARS]


def _origin_of(value: str) -> str:
	try:
		return normalise_origin(value)
	except ValueError:
		return ""


def _count_address(limit: limits.Limit, address: str) -> None:
	wait = limits.seconds_to_wait_for_address(limit, address)
	if wait:
		raise LiveError(429, "too-many", retry_after=wait)


def _count(limit: limits.Limit, identity: str) -> None:
	wait = limits.seconds_to_wait(limit, identity)
	if wait:
		raise LiveError(429, "too-many", retry_after=wait)


def _hash(value: str) -> str:
	return hashlib.sha256(value.encode()).hexdigest()


def _message_key(conversation, client_id: str) -> str:
	return _hash(f"{conversation.name}:{client_id}")


def _new_transaction() -> None:
	"""Keep what is written, let go of every lock and see what others wrote since."""
	frappe.db.commit()


# --- Writing to Raven --------------------------------------------------------


def _open_thread(root: str, bot) -> str:
	from raven.api.threads import make_thread

	return make_thread(frappe.get_doc("Raven Message", root), creator=bot.raven_user, ignore_permissions=True)[
		"thread_id"
	]


def _add_people(conversation, channel: str) -> None:
	"""Raven tells only the people of a thread about a new reply. So the people of
	the channel are in the thread from the start and can answer at once.

	This is not a queued job: with a stopped worker the thread would stay empty
	and nobody would hear of the visitor's next messages.
	"""
	members = frappe.get_all(
		"Raven Channel Member", {"channel_id": channel, "muted": 0}, pluck="user_id", limit=MAX_THREAD_PEOPLE
	)
	people = frappe.get_all(
		"Raven User", {"name": ["in", members or [""]], "type": "User", "enabled": 1}, pluck="name"
	)
	thread = conversation.thread
	for person in people:
		# One transaction for each person: a slow push server holds up one step, not the whole list.
		_new_transaction()
		_wait_for_other_request(conversation.name)
		if frappe.db.exists("Raven Channel Member", {"channel_id": thread, "user_id": person}):
			continue
		member = frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": thread, "user_id": person})
		member.flags.ignore_system_message = True
		frappe.db.savepoint("cronbi_chat_live_member")
		try:
			member.insert(ignore_permissions=True)
		except UNIQUE_ERRORS:
			# The same first message was sent twice and the other request was faster.
			frappe.db.rollback(save_point="cronbi_chat_live_member")


def _post_visitor_text(site, conversation, text: str, client_id: str, name: str = "") -> None:
	"""Post once, even if the browser sends the same message again."""
	frappe.db.savepoint("cronbi_chat_live_message")
	try:
		link = frappe.get_doc(
			{
				"doctype": LINK,
				"conversation": conversation.name,
				"message_key": _message_key(conversation, client_id),
			}
		).insert(ignore_permissions=True)
	except UNIQUE_ERRORS:
		frappe.db.rollback(save_point="cronbi_chat_live_message")
		return
	visitor = _("Visitor", _site_language())
	message = frappe.get_doc("Raven Bot", site.bot).send_message(
		channel_id=conversation.thread, text=messages.visitor_html(text, f"{name} ({visitor})" if name else visitor)
	)
	link.db_set("message", message, update_modified=False)


def post_line(bot: str, thread: str, line: str) -> None:
	frappe.get_doc("Raven Bot", bot).send_message(channel_id=thread, text=f"<p><em>{escape_html(line)}</em></p>")


def _site_language() -> str:
	return frappe.db.get_single_value("System Settings", "language") or "en"


def _root_html(site, name: str, page: str, text: str, lang: str) -> str:
	lines = [
		f"<p><strong>{_('New live support conversation', lang)}</strong></p>",
		f"<p>{_('Website name', lang)}: {escape_html(site.title)}</p>",
	]
	if name:
		lines.append(f"<p>{_('Name of the visitor', lang)}: {escape_html(name)}</p>")
	if page:
		lines.append(f'<p>{_("Page address", lang)}: <a href="{escape_html(page)}">{escape_html(page)}</a></p>')
	excerpt = " ".join(text.split())
	if len(excerpt) > MAX_EXCERPT_CHARS:
		excerpt = excerpt[:MAX_EXCERPT_CHARS].rstrip() + "…"
	lines.append(f"<p>{_('First message', lang)}: {escape_html(excerpt)}</p>")
	return "".join(lines)


def _notice_html(lang: str) -> str:
	return "".join(
		f"<p>{line}</p>"
		for line in (
			"<strong>" + _("The visitor sees every text you write in this thread.", lang) + "</strong>",
			_("A message that starts with “not:” and the files sent with it are seen by the team only.", lang),
			_("The visitor gets PDF files and pictures of up to 10 MB.", lang),
			_("Other files and forwarded messages do not reach the visitor.", lang),
		)
	)


# --- Reading from Raven ------------------------------------------------------


def _rows(conversation) -> list:
	"""What may concern the visitor, newest first. A voice message is never shown, but it can be the
	part of a send that answers a note."""
	return frappe.get_all(
		"Raven Message",
		{
			"channel_id": conversation.thread,
			"message_type": ["in", ["Text", "File", "Image", "Voice"]],
			"is_forwarded": 0,
		},
		["name", "modified"],
		order_by="creation desc, name desc",
		limit=MAX_SHOWN_MESSAGES,
	)


def _state(conversation, cursor) -> dict:
	"""What the website shows now. `messages` is None if nothing changed since `cursor`.

	The answer holds the whole list, not only the new messages: a message that
	was edited, deleted or turned into a note must also change on the website.
	"""
	rows = _rows(conversation)
	# Remembers which rows gave which answer. It holds no text.
	fingerprint = _hash(json.dumps([[row.name, str(row.modified)] for row in rows]))
	cache_key = f"cronbi_chat:live_cursor:{conversation.name}:{fingerprint}"
	if cursor and frappe.cache.get_value(cache_key) == cursor:
		return {"cursor": cursor, "messages": None}

	shown = _visible_messages(conversation, [row.name for row in rows])
	current = _hash(json.dumps(shown))[:32]
	frappe.cache.set_value(cache_key, current, expires_in_sec=CURSOR_CACHE_SECONDS)
	return {"cursor": current, "messages": None if cursor == current else shown}


def _visible_messages(conversation, names: list[str]) -> list[dict]:
	if not names:
		return []
	rows = frappe.get_all(
		"Raven Message",
		{"name": ["in", names]},
		[
			"name",
			"message_type",
			"text",
			"file",
			"owner",
			"is_bot_message",
			"bot",
			"creation",
			"linked_message",
			"replied_message_details",
			"message_batch_id",
		],
		order_by="creation asc, name asc",
	)
	if not rows:
		return []
	answered = {row.linked_message for row in rows if row.linked_message}
	own = set(
		frappe.get_all(
			LINK, {"conversation": conversation.name, "message": ["in", [*names, *answered]]}, pluck="message"
		)
	)
	# What the team keeps for itself: notes, replies to them and replies to those. A message that is
	# deleted or older than this list may have been one of them, so a reply to it stays inside too.
	inside = answered - own
	if inside:
		inside -= set(
			frappe.get_all(
				"Raven Message",
				{"name": ["in", list(inside)], "creation": [">=", rows[0].creation]},
				pluck="name",
			)
		)
	people = {
		person.user: person.full_name
		for person in frappe.get_all(
			"Raven User", {"user": ["in", list({row.owner for row in rows})], "type": "User"}, ["user", "full_name"]
		)
	}
	sendable = files.of_messages([row for row in rows if row.message_type in ("File", "Image")])
	# Raven sends files and their text as separate messages, the text last. One of them speaks for all.
	sends = {}
	for row in rows:
		if row.message_batch_id and row.name not in own:
			sends.setdefault(row.message_batch_id, []).append(row)
	zone = ZoneInfo(get_system_timezone())
	crm_origins = known_origins() if any(messages.may_hold_booking(row.text) for row in rows) else set()
	team_names = teams.names() if any(teams.may_call(row.text) for row in rows) else {}
	shown = []
	for row in rows:
		together = sends.get(row.message_batch_id) or [row]
		if row.name not in own and any(_stays_inside(one, own, inside) for one in together):
			inside.update(one.name for one in together)
			continue
		message = {"id": row.name, "at": int(row.creation.replace(tzinfo=zone).timestamp() * 1000)}
		if row.name in own:
			message |= {"from": "visitor", "parts": messages.to_parts(messages.without_author(row.text))}
		elif row.is_bot_message or row.bot or row.owner not in people:
			continue
		elif row.message_type != "Text" and row.name not in sendable:
			continue
		else:
			message |= {
				"from": "agent",
				"name": messages.first_name(people[row.owner]),
				"parts": messages.to_parts(row.text, crm_origins, team_names),
			}
		if row.name in sendable:
			message["file"] = sendable[row.name]
		if message["parts"] or "file" in message:
			shown.append(message)
	return shown


def _stays_inside(row, own: set[str], inside: set[str]) -> bool:
	"""Raven's reply button writes no quote in the text. It links the message and keeps a copy of its words.

	The copy also covers a note that stands under a file.
	"""
	if messages.is_note(row.text) or row.linked_message in inside:
		return True
	if not row.replied_message_details or row.linked_message in own:
		return False
	return messages.is_note((frappe.parse_json(row.replied_message_details) or {}).get("content"))
