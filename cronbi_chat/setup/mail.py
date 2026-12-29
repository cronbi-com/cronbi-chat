"""Mails that fetch nothing from outside.

A mail program warns its reader when a mail loads a picture, and it shows a broken picture until the
reader allows it. The frames in `templates/emails/` carry the logo themselves and pass every text
through `without_remote_content`.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

# These fetch a file by their mere presence. A picture leaves its description behind.
FETCHING_TAGS = ("img", "image", "picture", "source", "video", "audio", "iframe", "object", "embed", "use", "link")
FETCHING_STYLE = re.compile(r"url\s*\(|image-set\s*\(|@import", re.I)
FETCHING_RULE = re.compile(r"@import[^;]*;?|[\w-]+\s*:[^;{}]*(?:url|image-set)\s*\([^;{}]*;?", re.I)


def without_remote_content(html: str | None) -> str:
	"""The same text without anything a mail program would have to fetch."""
	html = html or ""
	page = BeautifulSoup(html, "html.parser")
	changed = False
	for tag in page.find_all(True):
		if tag.decomposed:
			continue
		if tag.name in FETCHING_TAGS:
			words = tag.get("alt") or tag.get_text(" ", strip=True)
			tag.replace_with(words) if words else tag.decompose()
			changed = True
			continue
		for name in ("background", "src", "srcset", "poster"):
			if tag.has_attr(name):
				del tag[name]
				changed = True
		if FETCHING_STYLE.search(tag.get("style") or ""):
			kept = [part for part in tag["style"].split(";") if not FETCHING_STYLE.search(part)]
			tag["style"] = ";".join(kept)
			changed = True
		if tag.name == "style" and FETCHING_STYLE.search(tag.string or ""):
			tag.string = FETCHING_RULE.sub("", tag.string)
			changed = True
	# An untouched text keeps its exact spelling, placeholders of the queue included.
	return str(page) if changed else html
