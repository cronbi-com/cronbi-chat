"""Single sign-on from a panel on another address, by signed token exchange.

Two steps:

1. The panel's own backend sends a signed request: "this person is signed in
   here". It gets a one-time code. The code lives 60 seconds and is bound to
   the person, the source and the panel address.
2. The browser sends the code from the panel address and gets a session token
   that lives one hour. The code cannot be used again.

A person is matched by e-mail address. A panel may still send the `former_email` of the
people list (`setup/migrate.py`). The e-mail must already be a user of
this site and must be a member of one of the source's sign-on channels in Raven
(`membership.py`). No account is ever created here. Site administrators are never signed in this way.

The code travels only in request and response bodies, never in an address. The
session token then travels in the `Authorization` header. Both are stored here
only as a hash. A failed attempt to use a code ends that code.

The session token is not a general key to this site: `guard.py` lets it reach
the chat methods only, and checks on every request that the person may still
be signed in.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from collections.abc import Mapping
from datetime import datetime, timedelta

import frappe
from frappe.rate_limiter import rate_limit
from frappe.utils import get_datetime, now_datetime

from cronbi_chat.bridge import auth
from cronbi_chat.bridge.receiver import EVENT_ID
from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import normalise_origin
from cronbi_chat.setup import migrate
from cronbi_chat.sso import membership

PURPOSE = "sso.issue"
MAX_BODY_BYTES = 4 * 1024
CODE_LIFETIME_SECONDS = 60
SESSION_LIFETIME_SECONDS = 3600
MAX_CODES_PER_PERSON = 60
CODE_WINDOW_SECONDS = 600
BLOCKED_ROLES = ("System Manager",)
OAUTH_CLIENT_NAME = "Cronbi Chat SSO"
# Never used: this client exists only so that the tokens have an owner.
OAUTH_REDIRECT = "https://sso.invalid/callback"
LOG = "Cronbi Chat SSO Code"


class SSOError(Exception):
	def __init__(self, status: int, code: str):
		super().__init__(code)
		self.status = status
		self.code = code


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=120, seconds=60)
def issue_code():
	"""Step 1, called by a panel's backend: POST /api/method/cronbi_chat.sso.exchange.issue_code"""
	try:
		result = issue(
			dict(frappe.request.headers), frappe.request.get_data(), ip=frappe.local.request_ip
		)
	except SSOError as error:
		# No rollback: a refusal leaves its log row.
		frappe.local.response["http_status_code"] = error.status
		return {"ok": False, "error": error.code}
	return {"ok": True, **result}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60)
def redeem_code():
	"""Step 2, called by the browser: POST /api/method/cronbi_chat.sso.exchange.redeem_code

	The code is read from the JSON body only. A code in the address would end
	up in server logs, so such a request is refused.
	"""
	try:
		if "code" in frappe.request.args:
			raise SSOError(400, "invalid")
		data = frappe.request.get_json(silent=True)
		code = data.get("code") if isinstance(data, dict) else None
		result = redeem(code, frappe.request.headers.get("Origin") or "", ip=frappe.local.request_ip)
	except SSOError as error:
		# No rollback: a failed attempt ends the code and leaves its log row.
		frappe.local.response["http_status_code"] = error.status
		return {"ok": False, "error": error.code}
	return {"ok": True, **result}


def issue(headers: Mapping[str, str], body: bytes, now: float | None = None, ip: str | None = None) -> dict:
	if len(body) > MAX_BODY_BYTES:
		raise SSOError(413, "too-large")

	authenticated = auth.authenticate(headers, body, now)
	if not authenticated or not authenticated[0].sso_enabled:
		# Not written to the database: anyone could fill it. The file log keeps it.
		frappe.logger("cronbi_chat").warning({"event": "sso.issue.unauthorized", "ip": ip})
		raise SSOError(401, "unauthorized")
	source, request_id = authenticated

	data = _parse(body, request_id)
	email = data["email"].strip().lower()
	origin = normalise_origin(data["origin"])
	request_key = f"{source.name}:{request_id}"
	if frappe.db.exists(LOG, {"request_key": request_key}):
		raise SSOError(409, "replay")

	def refuse(status: int, reason: str):
		_write_log(request_key, source.name, email, origin, "Refused", reason=reason, ip=ip)
		raise SSOError(status, reason)

	if not origin or origin not in source.origins():
		refuse(422, "bad-origin")

	user = _allowed_user(source, _account_address(email))
	if not user:
		refuse(403, "not-allowed")
	if not _is_active(user):
		refuse(403, "disabled")

	since = now_datetime() - timedelta(seconds=CODE_WINDOW_SECONDS)
	recent = frappe.db.count(
		LOG,
		{"source": source.name, "email": user, "status": ["!=", "Refused"], "creation": [">=", since]},
	)
	if recent >= codes_per_person():
		refuse(429, "too-many")

	code = secrets.token_urlsafe(32)
	_write_log(
		request_key,
		source.name,
		user,
		origin,
		"Issued",
		code_hash=_hash(code),
		expires_at=now_datetime() + timedelta(seconds=CODE_LIFETIME_SECONDS),
		ip=ip,
	)
	return {"code": code, "expires_in": CODE_LIFETIME_SECONDS}


def redeem(code: str | None, origin: str, now: datetime | None = None, ip: str | None = None) -> dict:
	"""Turn a one-time code into a session token.

	The caller gets one answer for every refusal. The log row gets the reason,
	and the code cannot be tried again.
	"""
	if not isinstance(code, str) or not code or len(code) > 200:
		raise SSOError(401, "invalid-code")

	row = frappe.db.get_value(
		LOG,
		{"code_hash": _hash(code), "status": "Issued"},
		["name", "source", "email", "origin", "expires_at"],
		as_dict=True,
		for_update=True,
	)
	if not row:
		raise SSOError(401, "invalid-code")

	reason = _refusal_reason(row, origin, now or now_datetime())
	if reason:
		frappe.db.set_value(LOG, row.name, {"status": "Refused", "reason": reason, "redeem_ip": (ip or "")[:140]})
		raise SSOError(401, "invalid-code")

	client = frappe.db.get_value("OAuth Client", {"app_name": OAUTH_CLIENT_NAME}, "name")
	if not client:
		# The client is made at install time by an administrator's process,
		# never by a visitor's request.
		raise SSOError(503, "not-ready")

	access_token = secrets.token_urlsafe(48)
	frappe.get_doc(
		{
			"doctype": "OAuth Bearer Token",
			"access_token": access_token,
			"client": client,
			"user": row.email,
			"scopes": "all",
			"expires_in": SESSION_LIFETIME_SECONDS,
			"status": "Active",
		}
	).insert(ignore_permissions=True)
	frappe.db.set_value(
		LOG,
		row.name,
		{
			"status": "Redeemed",
			"redeemed_at": now_datetime(),
			"token_hash": _hash(access_token),
			"redeem_ip": (ip or "")[:140],
		},
	)
	return {"access_token": access_token, "expires_in": SESSION_LIFETIME_SECONDS, "user": row.email}


def codes_per_person() -> int:
	"""How many codes one person may get from one source in ten minutes.

	A site can set its own number with `cronbi_chat_sso_codes_per_person`.
	"""
	try:
		own = int(frappe.conf.get("cronbi_chat_sso_codes_per_person") or 0)
	except (TypeError, ValueError):
		own = 0
	return own if own > 0 else MAX_CODES_PER_PERSON


def _refusal_reason(row, origin: str, now: datetime) -> str:
	if now > get_datetime(row.expires_at):
		return "expired"
	if normalise_origin(origin) != row.origin:
		return "bad-origin"
	return eligibility_problem(row.source, row.email, row.origin)


def eligibility_problem(source_key: str, user: str, origin: str | None = None) -> str:
	"""Why this person may not be signed in from this source right now, or ""."""
	source = auth.load_source(source_key)
	if not source or not source.sso_enabled:
		return "source-off"
	if origin is not None and origin not in source.origins():
		return "bad-origin"
	if _allowed_user(source, user) != user:
		return "not-allowed"
	if not _is_active(user):
		return "disabled"
	return ""


def ensure_oauth_client() -> str:
	"""Create the OAuth client the session tokens belong to. Runs at install and migrate.

	The client cannot be used to sign in: it does not skip the consent screen
	and its redirect address goes nowhere.
	"""
	names = frappe.get_all(
		"OAuth Client", filters={"app_name": OAUTH_CLIENT_NAME}, pluck="name", order_by="creation asc"
	)
	if names:
		# An older record may still skip the consent screen. It is corrected here.
		client = frappe.get_doc("OAuth Client", names[0])
		wanted = {
			"skip_authorization": 0,
			"redirect_uris": OAUTH_REDIRECT,
			"default_redirect_uri": OAUTH_REDIRECT,
		}
		if any(client.get(key) != value for key, value in wanted.items()):
			client.update(wanted)
			client.save(ignore_permissions=True)
		return client.name
	return (
		frappe.get_doc(
			{
				"doctype": "OAuth Client",
				"app_name": OAUTH_CLIENT_NAME,
				"scopes": "all",
				"redirect_uris": OAUTH_REDIRECT,
				"default_redirect_uri": OAUTH_REDIRECT,
				"skip_authorization": 0,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def revoke_tokens_of_disabled_user(doc, method=None) -> None:
	"""A disabled person loses every open token session, whatever opened it."""
	if doc.enabled:
		return
	for token in frappe.get_all(
		"OAuth Bearer Token", filters={"user": doc.name, "status": "Active"}, pluck="name"
	):
		frappe.db.set_value("OAuth Bearer Token", token, "status", "Revoked")


def _parse(body: bytes, request_id: str) -> dict:
	try:
		data = json.loads(body.decode("utf-8"))
	except (UnicodeDecodeError, ValueError) as error:
		raise SSOError(400, "invalid") from error
	valid = (
		isinstance(data, dict)
		and data.get("purpose") == PURPOSE
		and data.get("request_id") == request_id
		and bool(EVENT_ID.fullmatch(request_id))
		and isinstance(data.get("email"), str)
		and 0 < len(data["email"].strip()) <= 140
		and isinstance(data.get("origin"), str)
		and len(data["origin"]) <= 300
	)
	if not valid:
		raise SSOError(400, "invalid")
	return data


def _account_address(email: str) -> str:
	"""The address of the person's account here. It moved if the people list says so and
	nobody has an account with the old address."""
	if frappe.db.exists("User", email):
		return email
	return migrate.present_address(email) or email


def _allowed_user(source, email: str) -> str | None:
	"""The user name behind the e-mail, if this source may sign that person in."""
	# The stored spelling of the name. The comparison in the database ignores letter case.
	user = frappe.db.get_value("User", email, "name")
	if not user or user == "Administrator" or set(BLOCKED_ROLES) & set(frappe.get_roles(user)):
		return None
	return user if membership.may_sign_in(source.name, user) else None


def _is_active(user: str) -> bool:
	return bool(
		frappe.db.get_value("User", user, "enabled")
		and frappe.db.get_value("Raven User", {"user": user}, "enabled")
	)


def _hash(value: str) -> str:
	return hashlib.sha256(value.encode()).hexdigest()


def _write_log(request_key, source, email, origin, status, reason="", code_hash=None, expires_at=None, ip=None):
	try:
		frappe.get_doc(
			{
				"doctype": LOG,
				"request_key": request_key,
				"source": source,
				"email": email[:140],
				"origin": origin[:140],
				"status": status,
				"reason": reason,
				"code_hash": code_hash,
				"expires_at": expires_at,
				"ip_address": (ip or "")[:140],
			}
		).insert(ignore_permissions=True)
	except (frappe.DuplicateEntryError, frappe.UniqueValidationError) as error:
		raise SSOError(409, "replay") from error
