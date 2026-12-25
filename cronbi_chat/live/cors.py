"""Lets the listed websites call the live support endpoints from a visitor's browser.

This door is separate from the one of the panels (`sso/cors.py`). It opens for
the six live support methods only and never for a request with a login cookie.
"""

from __future__ import annotations

from collections.abc import Mapping

import frappe

from cronbi_chat.cronbi_chat.doctype.cronbi_chat_live_site.cronbi_chat_live_site import ORIGINS_CACHE_KEY

METHODS = ("config", "start", "send", "poll", "file", "close")
PATHS = frozenset(f"/api/method/cronbi_chat.live.api.{name}" for name in METHODS)
CACHE_SECONDS = 300


def allow_live_site_origin() -> None:
	"""`before_request` hook."""
	request = getattr(frappe.local, "request", None)
	if not request or request.path not in PATHS:
		return
	origin = request.headers.get("Origin")
	try:
		if origin and should_allow(origin, request.path, request.cookies):
			frappe.local.allow_cors = origin
	except Exception:
		frappe.logger("cronbi_chat").exception("could not decide on a live support request")


def should_allow(origin: str, path: str, cookies: Mapping) -> bool:
	session = cookies.get("sid")
	return path in PATHS and (not session or session == "Guest") and origin.lower() in live_origins()


def live_origins() -> set[str]:
	"""Addresses of every site record. A site that is off may hear that it is off."""
	cached = frappe.cache.get_value(ORIGINS_CACHE_KEY)
	if cached is None:
		rows = frappe.get_all("Cronbi Chat Live Site", pluck="allowed_origins")
		cached = sorted({line for text in rows for line in (text or "").splitlines() if line})
		frappe.cache.set_value(ORIGINS_CACHE_KEY, cached, expires_in_sec=CACHE_SECONDS)
	return set(cached)
