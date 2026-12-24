"""Who sent this signed request? Shared by the ticket bridge and single sign-on."""

from __future__ import annotations

import time
from collections.abc import Mapping

import frappe
from frappe.utils import get_datetime, now_datetime

from cronbi_chat.bridge import signature
from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import stored_key


def load_source(source_key: str):
	if not source_key or not frappe.db.exists("Cronbi Chat Source", source_key):
		return None
	source = frappe.get_doc("Cronbi Chat Source", source_key)
	# The lookup above ignores letter case. The signed name must be the exact one.
	return source if source.enabled and source.name == source_key else None


def signing_keys(source) -> list[str]:
	"""The current key, and the previous key while its end time has not passed.

	Key rotation: write the new key here, keep the old one as the previous key
	with an end time, change the key on the other site, then let the old one
	run out.
	"""
	keys = [stored_key(source.name, "signing_key")]
	until = source.previous_key_valid_until
	if until and get_datetime(until) > now_datetime():
		keys.append(stored_key(source.name, "previous_signing_key"))
	return [key for key in keys if key]


def authenticate(headers: Mapping[str, str], body: bytes, now: float | None = None):
	"""Return `(source, request_id)` for a valid signed request, else `None`.

	One answer for an unknown source, a disabled source, a wrong signature and
	an old request. Response time is not equalised.
	"""
	lowered = {key.lower(): value for key, value in headers.items()}

	def header(name: str) -> str:
		return (lowered.get(name.lower()) or "").strip()

	source_key = header(signature.HEADER_SOURCE)
	timestamp = header(signature.HEADER_TIMESTAMP)
	request_id = header(signature.HEADER_EVENT_ID)
	given = header(signature.HEADER_SIGNATURE)

	source = load_source(source_key)
	signed = False
	for key in signing_keys(source) if source else [""]:
		if signature.verify(key, source_key, timestamp, request_id, body, given):
			signed = True
	fresh = signature.timestamp_is_fresh(timestamp, now if now is not None else time.time())
	if not (source and request_id and signed and fresh):
		return None
	return source, request_id
