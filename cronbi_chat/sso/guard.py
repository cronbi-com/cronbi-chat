"""Keeps a single sign-on session token inside chat.

Frappe treats a bearer token as the person: it may call anything that person
may call, and it could even be traded for a longer-lived token. A token that
was opened from a panel must not be that strong. So for those tokens:

- only the chat methods and chat files can be reached, everything else is
  refused,
- on every request the person must still be allowed: still a member
  of a sign-on channel, still active, the source still on, and not a site
  administrator, and
- the request is marked, so it cannot add people to a sign-on channel.

Tokens of other clients, such as the Raven mobile app, are not touched.
"""

from __future__ import annotations

import re

import frappe

from cronbi_chat.sso import exchange, membership

ALLOWED_PATH = re.compile(
	r"/api/(?:v\d+/)?method/(?:raven\.api\.[A-Za-z0-9_.]+|cronbi_chat\.[A-Za-z0-9_.]+"
	r"|frappe\.realtime\.[A-Za-z0-9_]+|upload_file)"
	r"|/(?:private/)?files/[^?#\\\\]+"
)


def restrict_sso_token() -> None:
	"""`before_request` hook."""
	request = getattr(frappe.local, "request", None)
	if not request:
		return
	scheme, _separator, token = (request.headers.get("Authorization") or "").partition(" ")
	if scheme.lower() != "bearer" or not token.strip():
		return
	if verdict(request.path, token.strip(), frappe.form_dict) == "deny":
		raise frappe.PermissionError


def verdict(path: str, access_token: str, form: dict | None = None) -> str:
	"""`pass` for a token this guard does not own, else `allow` or `deny`."""
	client = frappe.db.get_value("OAuth Client", {"app_name": exchange.OAUTH_CLIENT_NAME}, "name")
	if not client or frappe.db.get_value("OAuth Bearer Token", access_token, "client") != client:
		return "pass"
	if ".." in path or not ALLOWED_PATH.fullmatch(path):
		return "deny"
	# Frappe runs the function named in `cmd` whatever the path is. `upload_file` runs the one in `method`.
	form = form or {}
	if form.get("cmd") or (path.endswith("/upload_file") and form.get("method")):
		return "deny"
	row = frappe.db.get_value(
		exchange.LOG,
		{"token_hash": exchange._hash(access_token), "status": "Redeemed"},
		["source", "email"],
		as_dict=True,
	)
	if not row or exchange.eligibility_problem(row.source, row.email):
		return "deny"
	setattr(frappe.local, membership.SSO_REQUEST, True)
	return "allow"
