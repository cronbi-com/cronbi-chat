"""Request limits of the public live support endpoints.

The counters live in the cache for a short time only. A visitor's address is
never written to the database.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import frappe

PREFIX = "cronbi_chat:live_limit"


@dataclass(frozen=True)
class Limit:
	name: str
	count: int
	seconds: int


# Many people can share one address, for example in a trade centre or on a phone network.
REQUESTS_PER_IP = Limit("ip", 600, 60)
STARTS_PER_IP = Limit("start-ip", 10, 600)
# The last line against a flood from many addresses.
STARTS_PER_SITE = Limit("start-site", 200, 3600)
MESSAGES_PER_CONVERSATION = Limit("message", 20, 60)
# An open page asks 15 times a minute. A visitor may have more than one page open.
POLLS_PER_CONVERSATION = Limit("poll", 60, 60)


def seconds_to_wait(limit: Limit, identity: str) -> int:
	"""Count one use. Returns 0 if it is allowed, else the seconds until the next try."""
	key = _key(limit, identity)
	frappe.cache.set(key, 0, ex=limit.seconds, nx=True)
	if frappe.cache.incrby(key, 1) <= limit.count:
		return 0
	return max(frappe.cache.ttl(key), 1)


def forget_all() -> None:
	"""For tests."""
	frappe.cache.delete_keys(PREFIX)


def _key(limit: Limit, identity: str) -> bytes:
	digest = hashlib.sha256(identity.encode()).hexdigest()[:32]
	return frappe.cache.make_key(f"{PREFIX}:{limit.name}:{digest}")
