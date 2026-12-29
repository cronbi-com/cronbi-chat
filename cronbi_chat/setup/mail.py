"""Mails that fetch nothing from outside.

A mail program warns its reader when a mail loads a picture, and it shows a broken picture until the
reader allows it. The frames in `templates/emails/` carry the logo themselves and pass every text
through `without_remote_content`. `attach_pictures` then makes the logo a part of the mail (cid).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from email.mime.image import MIMEImage
from email.mime.multipart import MIMEMultipart

from bs4 import BeautifulSoup

# These fetch a file by their mere presence. A picture leaves its description behind.
FETCHING_TAGS = ("img", "image", "picture", "source", "video", "audio", "iframe", "object", "embed", "use", "link")
FETCHING_STYLE = re.compile(r"url\s*\(|image-set\s*\(|@import", re.I)
FETCHING_RULE = re.compile(r"@import[^;]*;?|[\w-]+\s*:[^;{}]*(?:url|image-set)\s*\([^;{}]*;?", re.I)

PICTURE = re.compile(r'src="data:image/(png|jpeg|gif);base64,([A-Za-z0-9+/=]+)"')
# The plain text of a mail is made from its HTML, and a picture becomes `![name](address)`.
PICTURE_IN_TEXT = re.compile(r"!\[([^\]]*)\]\(data:image/[^)]*\)")


def attach_pictures(mail) -> None:
	"""Hook `make_email_body_message`: a picture written into the HTML becomes a part of the mail (cid).

	Every mail of the site passes here before it enters the queue. Frappe's own `embed` is not used, because
	it reads the built `assets` folder, and a server without it would send the mail without a logo.
	"""
	for box in [part for part in mail.msg_root.walk() if part.is_multipart()]:
		for place, part in enumerate(box.get_payload()):
			if part.get_content_disposition() == "attachment":
				continue
			if part.get_content_type() == "text/plain":
				_rewrite(part, PICTURE_IN_TEXT, r"\1")
			elif part.get_content_type() == "text/html":
				pictures = {}

				def attach(found, pictures=pictures):
					try:
						data = base64.b64decode(found[2])
					except binascii.Error:
						return found[0]  # a broken picture must not stop the mail
					cid = hashlib.sha256(data).hexdigest()[:20]
					pictures[cid] = (found[1], data)
					return f'src="cid:{cid}"'

				_rewrite(part, PICTURE, attach)
				if not pictures:
					continue
				related = box
				if box.get_content_type() != "multipart/related":
					related = MIMEMultipart("related", policy=mail.msg_root.policy)
					related.attach(part)
					box.get_payload()[place] = related
				for cid, (kind, data) in pictures.items():
					image = MIMEImage(data, _subtype=kind)
					image.add_header("Content-Disposition", "inline", filename=f"{cid}.{kind}")
					image.add_header("Content-ID", f"<{cid}>")
					related.attach(image)


def _rewrite(part, pattern: re.Pattern, new) -> None:
	charset = part.get_charset()
	old = part.get_payload(decode=True).decode(str(charset or "utf-8"))
	text = pattern.sub(new, old)
	if text != old:
		del part["Content-Transfer-Encoding"]
		part.set_payload(text, charset or "utf-8")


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
