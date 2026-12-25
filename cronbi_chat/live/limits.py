"""Request limits of the public live support endpoints.

The counters live in the cache for a short time only. A visitor's address is
never written to the database.

A limit per address needs the visitor's own address. If the proxy in front of
the site does not pass it on, every visitor has the proxy's address. Then the
limits per address count for all visitors together and are wider.
"""

from __future__ import annotations

import hashlib
import ipaddress
from dataclasses import dataclass, replace

import frappe

PREFIX = "cronbi_chat:live_limit"
WARNED_KEY = f"{PREFIX}:warned"
WARN_EVERY_SECONDS = 24 * 3600
SHARED_FACTOR = 20
# Addresses of a proxy or of an own network, never of one visitor on the internet.
OWN_NETWORKS = tuple(
	ipaddress.ip_network(network)
	for network in (
		"0.0.0.0/8",
		"10.0.0.0/8",
		"100.64.0.0/10",
		"127.0.0.0/8",
		"169.254.0.0/16",
		"172.16.0.0/12",
		"192.168.0.0/16",
		"::/127",
		"fc00::/7",
		"fe80::/10",
	)
)


@dataclass(frozen=True)
class Limit:
	name: str
	count: int
	seconds: int


# Many people can share one address, for example in a trade centre or on a phone network.
REQUESTS_PER_IP = Limit("ip", 600, 60)
STARTS_PER_IP = Limit("start-ip", 10, 600)
STARTS_PER_IP_AND_DAY = Limit("start-ip-day", 60, 24 * 3600)
MESSAGES_PER_IP = Limit("message-ip", 60, 600)
# One IPv6 line can hold many networks: 256 at home, 65536 from a tunnel service.
STARTS_PER_NETWORK = Limit("start-network", 200, 3600)
# An emergency brake against a flood from many addresses, far above real traffic.
STARTS_PER_SITE = Limit("start-site", 2000, 3600)
MESSAGES_PER_CONVERSATION = Limit("message", 20, 60)
# An open page asks 15 times a minute. A visitor may have more than one page open.
POLLS_PER_CONVERSATION = Limit("poll", 60, 60)
FILES_PER_CONVERSATION = Limit("file", 120, 60)


def seconds_to_wait(limit: Limit, identity: str) -> int:
	"""Count one use. Returns 0 if it is allowed, else the seconds until the next try."""
	key = _key(limit, identity)
	frappe.cache.set(key, 0, ex=limit.seconds, nx=True)
	used = frappe.cache.incrby(key, 1)
	left = frappe.cache.ttl(key)
	if left < 0:
		# The key ended between the two calls. Without an end it would block for ever.
		frappe.cache.expire(key, limit.seconds)
		left = limit.seconds
	return 0 if used <= limit.count else max(left, 1)


def seconds_to_wait_for_address(limit: Limit, address: str) -> int:
	"""The same for a limit per address. `address` comes from `address_of`."""
	if not address:
		limit = replace(limit, count=limit.count * SHARED_FACTOR)
	return seconds_to_wait(limit, address)


def address_of(ip: str) -> str:
	"""The address that stands for one visitor, or "" if this one stands for many.

	One IPv6 device can use every address of its /64 network, so the network is the address.
	"""
	try:
		address = ipaddress.ip_address(ip)
	except ValueError:
		return ""
	address = getattr(address, "ipv4_mapped", None) or address
	if any(address in network for network in OWN_NETWORKS if network.version == address.version):
		return ""
	if address.version == 6:
		return str(ipaddress.ip_network((address, 64), strict=False))
	return str(address)


def network_of(address: str) -> str:
	"""The wide network around an IPv6 address from `address_of`, or "" if there is none."""
	return str(ipaddress.ip_network(address).supernet(new_prefix=48)) if ":" in address else ""


def warn_about_shared_address() -> None:
	"""One line in the log a day, not one for each request."""
	if frappe.cache.set(frappe.cache.make_key(WARNED_KEY), 1, ex=WARN_EVERY_SECONDS, nx=True):
		frappe.logger("cronbi_chat").warning(
			"live support does not see the visitors' addresses, check the proxy settings (docs/CANLI-DESTEK.md)"
		)


def forget_all() -> None:
	"""For tests."""
	frappe.cache.delete_keys(PREFIX)


def _key(limit: Limit, identity: str) -> bytes:
	digest = hashlib.sha256(identity.encode()).hexdigest()[:32]
	return frappe.cache.make_key(f"{PREFIX}:{limit.name}:{digest}")
