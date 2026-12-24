"""Finds products of the linked site while a person writes a message.

The products live on another site. This site only passes the question on:
signed with the source's own key, for one purpose, without the person's name.
The answer is not trusted. Every field is cleaned, and a link must stay on an
address that an administrator wrote on the source.

The contract is in docs/URUN-SECIMI.md.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import uuid

import frappe
import requests
from frappe import _
from frappe.rate_limiter import rate_limit
from raven.utils import is_channel_member

from cronbi_chat.bridge import auth, signature
from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import normalise_origin

PURPOSE = "products.search"
SEARCH_PATH = "/api/method/sales_partner_core.rest.yonlendir?yol=sohbet/urunler"
MAX_PRODUCTS = 8
MAX_TEXT_CHARS = 100
MAX_TITLE_CHARS = 140
MAX_SHORT_CHARS = 60
MAX_URL_CHARS = 500
MAX_ANSWER_BYTES = 64 * 1024
CONNECT_SECONDS, READ_SECONDS, TOTAL_SECONDS = 2, 4, 6
# After a failure the site is left alone for a moment. Otherwise every key press
# of every person would hold one worker of this site until the time is up.
DOWN_SECONDS = 10
SEARCHES_PER_MINUTE = 90
KINDS = ("listing", "item")


class SearchFailed(Exception):
	"""The product site gave no usable answer. The text is for the log only."""


class SiteDown(SearchFailed):
	"""The site is unreachable, silent or broken. It is left alone for a moment."""


class KeyRefused(SearchFailed):
	"""The site did not accept the signature."""


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=SEARCHES_PER_MINUTE, seconds=60, ip_based=False, user_based=True)
def search(channel: str | None = None, text: str | None = None) -> dict:
	"""POST /api/method/cronbi_chat.products.search.search

	Without `text` only tells whether the channel has products to offer.
	"""
	if frappe.session.user == "Guest":
		raise frappe.PermissionError
	channel = _channel_of_member(channel)
	if not channel and text is not None:
		raise frappe.PermissionError
	source, project = _source_of(channel) if channel else (None, None)
	if not source:
		return {"available": False}
	if text is None:
		return {"available": True}
	if len(text) > MAX_TEXT_CHARS:
		frappe.throw(_("The search text is too long"))
	try:
		return {"available": True, "products": _ask(source, project, text.strip())}
	except SearchFailed as failure:
		frappe.logger("cronbi_chat").warning(f"Product search failed for {source.name}: {failure}")
		return {"available": True, "products": [], "error": "unavailable"}


def down_key(source_key: str) -> str:
	return f"cronbi_chat:products_down:{source_key}"


def _channel_of_member(channel: str | None) -> str | None:
	"""The channel, or the parent channel of a thread, if the person is a member of it."""
	if channel and frappe.db.get_value("Raven Channel", channel, "is_thread"):
		# A thread has the name of the message it was opened on.
		channel = frappe.db.get_value("Raven Message", channel, "channel_id")
	return channel if channel and is_channel_member(channel) else None


def _source_of(channel: str):
	"""`(source, project)` of the channel. A route names a project, a sign-on channel does not."""
	routes = frappe.get_all(
		"Cronbi Chat Route",
		filters={"channel": channel, "parenttype": "Cronbi Chat Source"},
		fields=["parent", "project"],
		order_by="parent, idx",
	)
	sign_on = frappe.get_all(
		"Cronbi Chat SSO Channel",
		filters={"channel": channel, "parenttype": "Cronbi Chat Source"},
		pluck="parent",
	)
	for source_key, project in [
		*((row.parent, row.project) for row in routes),
		*((key, None) for key in sign_on),
	]:
		source = auth.load_source(source_key)
		if source and source.product_search_enabled and source.product_site():
			return source, project
	return None, None


def _ask(source, project: str | None, text: str) -> list[dict]:
	if frappe.cache.get_value(down_key(source.name)):
		raise SearchFailed("asked again too soon after a failure")
	try:
		answer = _signed_answer(source, project, text)
	except SiteDown:
		frappe.cache.set_value(down_key(source.name), 1, expires_in_sec=DOWN_SECONDS)
		raise
	origins = source.product_origins()
	cleaned = (_clean(product, origins) for product in answer)
	return [product for product in cleaned if product][:MAX_PRODUCTS]


def _signed_answer(source, project: str | None, text: str) -> list:
	"""Asks with the current key. While keys change, the site may still know only the previous one."""
	keys = auth.signing_keys(source)
	for key in keys[:-1]:
		try:
			return _ask_with(key, source, project, text)
		except KeyRefused:
			continue
	return _ask_with(keys[-1], source, project, text)


def _ask_with(key: str, source, project: str | None, text: str) -> list:
	request_id = str(uuid.uuid4())
	question = {"purpose": PURPOSE, "request_id": request_id, "query": text, "limit": MAX_PRODUCTS}
	if project:
		question["project"] = project
	body = json.dumps(question, ensure_ascii=False).encode()
	timestamp = str(int(time.time()))
	headers = {
		"Content-Type": "application/json",
		signature.HEADER_SOURCE: source.name,
		signature.HEADER_TIMESTAMP: timestamp,
		signature.HEADER_EVENT_ID: request_id,
		signature.HEADER_SIGNATURE: signature.sign(key, source.name, timestamp, request_id, body),
	}
	return _post(source.product_site() + SEARCH_PATH, body, headers)


def _post(url: str, body: bytes, headers: dict) -> list:
	deadline = time.monotonic() + TOTAL_SECONDS
	response = None
	try:
		response = requests.post(
			url,
			data=body,
			headers=headers,
			timeout=(CONNECT_SECONDS, READ_SECONDS),
			allow_redirects=False,
			stream=True,
		)
		if response.status_code != 200:
			raise _failure_of(response.status_code)
		received = bytearray()
		# One byte at a time out of the read buffer. A larger piece would wait until
		# it is full, and a site that drips its answer would never reach the check.
		for chunk in response.iter_content(1):
			received += chunk
			if len(received) > MAX_ANSWER_BYTES:
				raise SearchFailed("the answer is too large")
			if time.monotonic() > deadline:
				raise SiteDown("the answer took too long")
		products = json.loads(bytes(received))["products"]
	except requests.RequestException as error:
		raise SiteDown(type(error).__name__) from None
	except (ValueError, KeyError, TypeError, RecursionError) as error:
		# The text of the error may hold an address. Only its kind is kept.
		raise SearchFailed(type(error).__name__) from None
	finally:
		if response is not None:
			response.close()
	if not isinstance(products, list):
		raise SearchFailed("the answer holds no list")
	return products


def _failure_of(status: int) -> SearchFailed:
	message = f"status {status}"
	if status == 401:
		return KeyRefused(message)
	# 503 says that this one search took too long. The next one may be quick.
	return SiteDown(message) if status >= 500 and status != 503 else SearchFailed(message)


def _clean(product, origins: set[str]) -> dict | None:
	if not isinstance(product, dict) or product.get("kind") not in KINDS:
		return None
	title = _plain(product.get("title"), MAX_TITLE_CHARS)
	link = _address(product.get("link"), origins)
	if not (title and link):
		return None
	return {
		"kind": product["kind"],
		"code": _plain(product.get("code"), MAX_TITLE_CHARS),
		"title": title,
		"price": _plain(product.get("price"), MAX_SHORT_CHARS),
		"stock": _plain(product.get("stock"), MAX_SHORT_CHARS),
		"image": _address(product.get("image"), origins),
		"link": link,
	}


def _plain(value, limit: int) -> str:
	"""One line of text. Characters that hide or turn the text are dropped."""
	if not isinstance(value, str):
		return ""
	spaced = re.sub(r"[\s\x00-\x1f]+", " ", value)
	return "".join(sign for sign in spaced if unicodedata.category(sign)[0] != "C").strip()[:limit].strip()


def _address(value, origins: set[str]) -> str:
	"""The address if it is on one of the allowed origins, else ""."""
	# A backslash, a space or a line break is read differently by browsers.
	if (
		not isinstance(value, str)
		or len(value) > MAX_URL_CHARS
		or not re.fullmatch(r"https?://[!-\[\]-~]+", value)
	):
		return ""
	origin = re.match(r"https?://[^/?#]*", value).group()
	return value if normalise_origin(origin) in origins else ""
