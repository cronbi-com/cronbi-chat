"""Text rules of live support, in both directions.

A visitor's text becomes escaped HTML for Raven. A team member's HTML becomes a
list of plain parts for the website: `{"text"}` or `{"text", "href"}`. The
website never receives HTML, so nothing in a message can run there.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlparse

from bs4 import BeautifulSoup, NavigableString, Tag
from frappe.utils import escape_html

DROPPED_TAGS = ("script", "style", "template", "iframe", "object", "embed", "svg", "math", "img", "video", "audio")
BLOCK_TAGS = ("p", "div", "ul", "ol", "blockquote", "pre", "table", "h1", "h2", "h3", "h4", "h5", "h6")
SYSTEM_NAMES = ("administrator", "guest")
MAX_LINK_CHARS = 1000
# Characters that can turn the reading direction of the text around them.
DIRECTION_CONTROLS = re.compile("[\u202a-\u202e\u2066-\u2069]")
# Colons of other keyboards count as well: a note must not reach a visitor over a typing difference.
NOTE = re.compile(r"[\W_]*not\s*[:\ua789\u2236\u02d0]", re.IGNORECASE)


def clean_text(value: str) -> str:
	"""A visitor's text without control characters and without empty edges."""
	text = DIRECTION_CONTROLS.sub("", value.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " "))
	text = "".join(ch for ch in text if ch == "\n" or unicodedata.category(ch) not in ("Cc", "Cs"))
	lines = [re.sub(" {2,}", " ", line).strip() for line in text.split("\n")]
	return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def clean_line(value: str, limit: int) -> str:
	return " ".join(clean_text(value).split())[:limit].strip()


def visitor_html(text: str, author: str) -> str:
	"""The bot posts this. The first paragraph says who wrote it, the rest is the visitor's text."""
	paragraphs = "".join(
		"<p>" + "<br>".join(escape_html(line) for line in block.split("\n")) + "</p>" for block in text.split("\n\n")
	)
	return f"<p><strong>{escape_html(author)}</strong></p>{paragraphs}"


def without_author(html: str) -> str:
	soup = BeautifulSoup(html or "", "html.parser")
	first = soup.find("p")
	if first:
		first.extract()
	return str(soup)


def is_note(html: str) -> bool:
	"""Does this message start with "not:"? Then it stays inside the team.

	Formatting, a mention, a quote or an invisible character in front of the word
	does not turn a note into a message. A quoted note counts as well: a reply
	that quotes a note would show it to the visitor.
	"""
	soup = BeautifulSoup(html or "", "html.parser")
	for node in soup.find_all("span", attrs={"data-type": ["userMention", "channelMention"]}):
		node.extract()
	# From the innermost quote to the outermost, each one without the quotes in it.
	for quote in reversed(soup.find_all("blockquote")):
		if _starts_as_note(quote.extract()):
			return True
	return _starts_as_note(soup)


def to_parts(html: str) -> list[dict]:
	"""Turn a Raven message into plain parts for the website."""
	soup = BeautifulSoup(html or "", "html.parser")
	parts: list[dict] = []
	_walk(soup, parts)
	return _tidy(parts)


def first_name(full_name: str | None) -> str:
	"""Visitors see the first name only. An address or a system account has no name to show."""
	words = (full_name or "").split()
	if not words or "@" in words[0] or words[0].lower() in SYSTEM_NAMES:
		return ""
	return words[0]


def _starts_as_note(node) -> bool:
	text = unicodedata.normalize("NFKC", node.get_text())
	return bool(NOTE.match("".join(ch for ch in text if unicodedata.category(ch) != "Cf")))


def _walk(node, parts: list[dict]) -> None:
	for child in node.children:
		if isinstance(child, NavigableString):
			if type(child) is NavigableString:
				parts.append({"text": re.sub(r"\s+", " ", DIRECTION_CONTROLS.sub("", str(child)))})
			continue
		if not isinstance(child, Tag) or child.name in DROPPED_TAGS:
			continue
		if child.name == "br":
			parts.append({"text": "\n"})
		elif child.get("data-type") == "channelMention":
			continue
		elif child.get("data-type") == "userMention":
			parts.append({"text": first_name(child.get_text().lstrip("@ "))})
		elif child.name == "a":
			parts.append(_link(child))
		elif child.name == "li":
			parts.append({"text": "\n• "})
			inner: list[dict] = []
			_walk(child, inner)
			parts.extend(_tidy(inner))
		elif child.name in BLOCK_TAGS:
			parts.append({"text": "\n\n"})
			_walk(child, parts)
			parts.append({"text": "\n\n"})
		else:
			_walk(child, parts)


def _link(node) -> dict:
	text = " ".join(node.get_text().split())
	href = (node.get("href") or "").strip()
	return {"text": text, "href": href} if text and _is_web_link(href) else {"text": text}


def _is_web_link(href: str) -> bool:
	if len(href) > MAX_LINK_CHARS or any(ord(ch) < 33 for ch in href) or "\\" in href:
		return False
	try:
		parsed = urlparse(href)
	except ValueError:
		return False
	return parsed.scheme in ("http", "https") and bool(parsed.netloc) and "@" not in parsed.netloc


def _tidy(parts: list[dict]) -> list[dict]:
	"""Join neighbouring texts, keep at most one empty line and cut the empty edges."""
	joined: list[dict] = []
	for part in parts:
		if not part["text"]:
			continue
		if joined and "href" not in part and "href" not in joined[-1]:
			joined[-1] = {"text": joined[-1]["text"] + part["text"]}
		else:
			joined.append(dict(part))
	for part in joined:
		if "href" not in part:
			part["text"] = re.sub(r" *\n *", "\n", re.sub(" {2,}", " ", part["text"]))
			part["text"] = re.sub(r"\n{3,}", "\n\n", part["text"])
	if joined and "href" not in joined[0]:
		joined[0]["text"] = joined[0]["text"].lstrip()
	if joined and "href" not in joined[-1]:
		joined[-1]["text"] = joined[-1]["text"].rstrip()
	return [part for part in joined if part["text"]]
