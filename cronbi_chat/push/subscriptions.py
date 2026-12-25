"""Which browsers of which people get a notification."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.sessions import get_expired_threshold, hash_sid

from cronbi_chat.push import crypto
from cronbi_chat.sso import membership

SUBSCRIPTION = "Cronbi Chat Push Subscription"
SETTINGS = "Cronbi Chat Push Settings"
MAX_PER_PERSON = 10
# This server calls the address that a browser gives. So only the push services of the browsers are allowed.
SERVICES = re.compile(
	r"fcm\.googleapis\.com|jmt17\.google\.com|(?:[a-z0-9-]+\.)*push\.services\.mozilla\.com"
	r"|(?:[a-z0-9-]+\.)*push\.apple\.com|(?:[a-z0-9-]+\.)+notify\.windows\.com"
)


def ensure_keys() -> None:
	"""`after_install` and `after_migrate` hook. A new key would silence every browser, so an old one stays."""
	settings = frappe.get_single(SETTINGS)
	if settings.public_key and settings.get_password("private_key", raise_exception=False):
		return
	settings.public_key, settings.private_key = crypto.new_key_pair()
	settings.enabled = 1
	settings.flags.ignore_permissions = True
	settings.save()
	frappe.db.delete(SUBSCRIPTION)


@frappe.whitelist(methods=["GET"])
def settings() -> dict:
	"""What the chat page needs before it asks the person."""
	_chat_person()
	enabled, key = frappe.db.get_value(SETTINGS, SETTINGS, ["enabled", "public_key"])
	return {"key": key if frappe.utils.cint(enabled) and key else None}


@frappe.whitelist(methods=["POST"])
def subscribe(endpoint: str, p256dh: str, auth: str) -> None:
	"""Called on every visit too, so the browser always belongs to the person who is signed in now."""
	user = _chat_person()
	service = _service_of(endpoint)
	try:
		crypto.browser_key(p256dh)
		usable = len(crypto.decode(auth)) == 16
	except ValueError:
		usable = False
	if not service or not usable:
		frappe.throw(_("This browser cannot get notifications."))
	name = _hash(endpoint)
	values = {
		"user": user, "service": service, "endpoint": endpoint, "p256dh": p256dh, "auth": auth,
		"session_hash": hash_sid(frappe.session.sid),
	}  # fmt: skip
	if frappe.db.exists(SUBSCRIPTION, name):
		frappe.db.set_value(SUBSCRIPTION, name, values)
	else:
		frappe.get_doc({"doctype": SUBSCRIPTION, "name": name, **values}).insert(
			ignore_permissions=True, ignore_if_duplicate=True
		)
	extra = frappe.get_all(
		SUBSCRIPTION, {"user": user}, pluck="name", order_by="modified desc", limit_start=MAX_PER_PERSON, limit=50
	)
	if extra:
		frappe.db.delete(SUBSCRIPTION, {"name": ["in", extra]})


def of_people(people: list[str]) -> list[dict]:
	"""The browsers in which these people are signed in right now. The others are forgotten.

	Signing out, a session that ran out, a new password and a closed account all end the session.
	So the next person at a shared computer does not see the notifications of the one before.
	"""
	rows = frappe.get_all(
		SUBSCRIPTION, {"user": ["in", people]}, ["name", "user", "endpoint", "p256dh", "auth", "session_hash", "modified"]
	)
	if not rows:
		return []
	table = frappe.qb.Table("tabSessions")
	alive = set(
		frappe.qb.from_(table)
		.select(table.user, table.sid)
		.where(table.sid.isin([row.session_hash for row in rows]))
		.where(table.lastupdate > get_expired_threshold())
		.run()
	)
	ended = [row.name for row in rows if (row.user, row.session_hash) not in alive]
	if ended:
		frappe.db.delete(SUBSCRIPTION, {"name": ["in", ended]})
	return [row for row in rows if row.name not in ended]


def _chat_person() -> str:
	if getattr(frappe.local, membership.SSO_REQUEST, False):
		frappe.throw(_("Notifications are turned on in the chat site."), frappe.PermissionError)
	frappe.only_for("Raven User")
	return frappe.session.user


def _service_of(endpoint: str) -> str | None:
	try:
		parsed = urlparse(endpoint)
		plain = parsed.scheme == "https" and parsed.netloc == parsed.hostname and len(endpoint) <= 1000
	except ValueError:
		return None
	return parsed.hostname if plain and SERVICES.fullmatch(parsed.hostname or "") else None


def _hash(value: str) -> str:
	return hashlib.sha256(value.encode()).hexdigest()
