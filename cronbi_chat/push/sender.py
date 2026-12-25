"""Sends a browser notification for a new Raven message.

Raven's own notifications need an account at another company, and its phone app hears only
those. This one reaches the browsers and needs no account. Raven still decides who hears of
a message: its list of people, the muted channels and the replies.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from urllib.parse import quote

import frappe
import requests
from frappe import _

from cronbi_chat.push import crypto
from cronbi_chat.push.subscriptions import SETTINGS, SUBSCRIPTION, of_people

TIMEOUT_SECONDS = 8
AT_ONCE = 8
TRIES = 3
PAUSE_SECONDS = 3
# Right after a browser signed up its push service may not know it yet and calls it gone.
NEW_FOR = timedelta(minutes=10)
# A browser that is off gets the message when it comes back within a day.
KEEP_SECONDS = 24 * 60 * 60
MAX_TITLE_CHARS = 100
MAX_BODY_CHARS = 200
GONE = (404, 410)
KINDS = {
	"File": "Sent a file",
	"Image": "Sent a photo",
	"Poll": "Sent a poll",
	"Voice": "Sent a voice note",
	"Location": "Sent a location",
	"Contact": "Sent a contact",
}


def on_message(doc, method=None) -> None:
	"""`after_insert` of a Raven message. A fault here never stops the message."""
	try:
		if doc.message_type != "System" and is_on():
			# Not `enqueue_after_commit`: with a stopped queue that would fail the request of a saved message.
			frappe.db.after_commit.add(lambda: _queue(doc.name))
	except Exception:
		frappe.logger("cronbi_chat").exception("a notification could not be prepared")


def _queue(message: str) -> None:
	try:
		frappe.enqueue("cronbi_chat.push.sender.deliver", queue="short", timeout=120, message=message)
	except Exception:
		frappe.logger("cronbi_chat").exception("a notification could not be queued")


def is_on() -> bool:
	from raven.notification import push_disabled

	if push_disabled() or not frappe.db.get_single_value(SETTINGS, "enabled"):
		return False
	raven = frappe.get_cached_doc("Raven Settings")
	return raven.push_notification_service == "Raven" or not frappe.conf.get("push_relay_server_url")


def deliver(message: str) -> None:
	"""The job."""
	# The message may be deleted by now.
	if not frappe.db.exists("Raven Message", message):
		return
	doc = frappe.get_doc("Raven Message", message)
	people = without_ravens_own(recipients(doc))
	rows = people and of_people(people)
	if not rows:
		return
	content = json.dumps(content_of(doc), ensure_ascii=False).encode()
	settings = frappe.get_single(SETTINGS)
	private = settings.get_password("private_key")
	contact = frappe.utils.get_url(allow_header_override=False)

	new = {row.name for row in rows if row.modified > frappe.utils.now_datetime() - NEW_FOR}

	def send(row) -> int:
		# Runs in a thread, so it touches no part of Frappe.
		headers = {
			"Authorization": crypto.vapid_header(row.endpoint, settings.public_key, private, contact),
			"Content-Encoding": "aes128gcm",
			"Content-Type": "application/octet-stream",
			"TTL": str(KEEP_SECONDS),
			"Urgency": "high",
		}
		status = 0
		for number in range(TRIES):
			if number:
				time.sleep(PAUSE_SECONDS)
			try:
				status = requests.post(
					row.endpoint,
					data=crypto.encrypt(content, row.p256dh, row.auth),
					headers=headers,
					timeout=TIMEOUT_SECONDS,
					allow_redirects=False,
				).status_code
			except requests.RequestException:
				status = 0
			if status and status != 429 and status < 500 and not (status in GONE and row.name in new):
				break
		return status

	with ThreadPoolExecutor(AT_ONCE) as pool:
		results = dict(zip([row.name for row in rows], pool.map(send, rows), strict=True))
	gone = [name for name, status in results.items() if status in GONE and name not in new]
	if gone:
		frappe.db.delete(SUBSCRIPTION, {"name": ["in", gone]})
	failed = sorted({status for status in results.values() if not 200 <= status < 300 and status not in GONE})
	if failed:
		frappe.logger("cronbi_chat").warning(f"notifications were refused: {failed}")


def recipients(doc) -> list[str]:
	from raven.notification import group_push_recipients
	from raven.utils import get_channel_members

	channel = frappe.get_cached_doc("Raven Channel", doc.channel_id)
	if channel.is_self_message:
		return []
	groups = group_push_recipients(doc, channel, get_channel_members(doc.channel_id))
	names = {name for group in groups for name in group}
	# A closed account hears nothing.
	return names and frappe.get_all(
		"Raven User", {"name": ["in", list(names)], "enabled": 1, "type": "User"}, pluck="user"
	)


def without_ravens_own(people: list[str]) -> list[str]:
	"""Raven's account reaches the phone app. It also reaches a browser, if the person asked for that.

	Those people hear of the message from Raven. Nobody wants two in one browser.
	"""
	if not people or not frappe.get_cached_doc("Raven Settings").push_notification_api_key:
		return people
	served = set(
		frappe.get_all("Raven Push Token", {"user": ["in", people], "environment": "Web"}, pluck="user")
	)
	return [user for user in people if user not in served]


def content_of(doc) -> dict:
	channel = frappe.get_cached_doc("Raven Channel", doc.channel_id)
	lang = frappe.db.get_single_value("System Settings", "language") or "en"
	title = doc.get_message_owner_details()[0] or ""
	if not channel.is_direct_message:
		place = _("a reply", lang) if channel.is_thread else channel.channel_name
		title = f"{title} ({place})"
	kind = KINDS.get(doc.message_type)
	body = _(kind, lang) if kind else " ".join((doc.content or "").split())
	return {
		"title": _short(title, MAX_TITLE_CHARS),
		"body": _short(body, MAX_BODY_CHARS),
		# One notification for each channel. A new message takes the place of the old one.
		"tag": doc.channel_id,
		"url": f"/raven/{_place(channel)}/{quote(channel.name, safe='')}",
	}


def _place(channel) -> str:
	if channel.is_direct_message:
		return "dm-channel"
	return "threads" if channel.is_thread or not channel.workspace else quote(channel.workspace, safe="")


def _short(text: str, limit: int) -> str:
	return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
