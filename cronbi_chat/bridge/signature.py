"""Request signing shared by the CRM sites and the chat site.

The signature covers the source, the timestamp, the event id and the body
hash, so a captured request cannot be replayed as another source, with another
id, another time or another body. This module has no Frappe import: it can be tested without a site.
"""

from __future__ import annotations

import hashlib
import hmac

HEADER_SOURCE = "X-Cronbi-Source"
HEADER_TIMESTAMP = "X-Cronbi-Timestamp"
HEADER_EVENT_ID = "X-Cronbi-Event-Id"
HEADER_SIGNATURE = "X-Cronbi-Signature"

MAX_CLOCK_SKEW_SECONDS = 300


def canonical_string(source: str, timestamp: str, event_id: str, body: bytes) -> bytes:
	body_hash = hashlib.sha256(body).hexdigest()
	return f"v1\n{source}\n{timestamp}\n{event_id}\n{body_hash}".encode()


def sign(signing_key: str, source: str, timestamp: str, event_id: str, body: bytes) -> str:
	text = canonical_string(source, timestamp, event_id, body)
	return "v1=" + hmac.new(signing_key.encode(), text, hashlib.sha256).hexdigest()


def verify(
	signing_key: str, source: str, timestamp: str, event_id: str, body: bytes, signature: str
) -> bool:
	# `compare_digest` raises on non-ASCII text. A header can carry any byte.
	if not signing_key or not signature or not signature.isascii():
		return False
	return hmac.compare_digest(sign(signing_key, source, timestamp, event_id, body), signature)


def timestamp_is_fresh(timestamp: str, now: float, max_skew: int = MAX_CLOCK_SKEW_SECONDS) -> bool:
	try:
		sent_at = int(timestamp)
	except (TypeError, ValueError):
		return False
	return abs(now - sent_at) <= max_skew
