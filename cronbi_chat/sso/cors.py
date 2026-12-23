"""Lets the panels of known sources call this site from their own address.

Frappe answers a cross-address request only if the address is allowed. The
allowed addresses are the ones listed on the sources that have single sign-on
on. Adding a panel is a line on a source record, no server setting.

The door is narrow on purpose. It opens for the sign-on step and for requests
that carry a session token. It stays closed for requests that carry this
site's own login cookie: a panel must never act with a chat user's cookie.
"""

from __future__ import annotations

from collections.abc import Mapping

import frappe

from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import ORIGINS_CACHE_KEY

REDEEM_METHOD = "cronbi_chat.sso.exchange.redeem_code"
CACHE_SECONDS = 300


def allow_source_origin() -> None:
	"""`before_request` hook."""
	request = getattr(frappe.local, "request", None)
	origin = request.headers.get("Origin") if request else None
	if not origin:
		return
	try:
		if should_allow(origin, request.path, request.method, request.headers, request.cookies):
			frappe.local.allow_cors = origin
	except Exception:
		# This runs on every request. A fault here must not take the site down
		# and must not fill the database with error rows.
		frappe.logger("cronbi_chat").exception("could not decide on a cross-address request")


def should_allow(origin: str, path: str, method: str, headers: Mapping, cookies: Mapping) -> bool:
	if not origin or origin.lower() not in allowed_origins():
		return False
	session = cookies.get("sid")
	if session and session != "Guest":
		return False
	if path.endswith("/method/" + REDEEM_METHOD):
		return True

	lowered = {str(key).lower(): value for key, value in headers.items()}
	if method == "OPTIONS":
		asked = (lowered.get("access-control-request-headers") or "").lower().split(",")
		return "authorization" in [name.strip() for name in asked]
	return (lowered.get("authorization") or "").lower().startswith("bearer ")


def allowed_origins() -> set[str]:
	cached = frappe.cache.get_value(ORIGINS_CACHE_KEY)
	if cached is None:
		rows = frappe.get_all(
			"Cronbi Chat Source", filters={"enabled": 1, "sso_enabled": 1}, pluck="allowed_origins"
		)
		cached = sorted({line for text in rows for line in (text or "").splitlines() if line})
		# A short life: a change made without saving the form is picked up soon.
		frappe.cache.set_value(ORIGINS_CACHE_KEY, cached, expires_in_sec=CACHE_SECONDS)
	return set(cached)
