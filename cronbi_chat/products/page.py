"""Adds the product picker to Raven's own page.

Raven has no place for a plugin in its message box, and this app does not fork
Raven. So one small script is added to the page of a signed-in person. The
script does nothing when it does not know the page.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import frappe

ASSETS = Path(__file__).resolve().parent.parent / "public" / "urun-secimi"
PAGE = "/raven"


@lru_cache(maxsize=1)
def script_tag() -> str:
	"""The address changes with the content, so a browser never keeps an old copy."""
	digest = hashlib.sha256()
	for path in sorted(ASSETS.iterdir()):
		digest.update(path.name.encode() + path.read_bytes())
	return f'<script type="module" src="/assets/cronbi_chat/urun-secimi/raven.js?v={digest.hexdigest()[:12]}"></script>'


def add_product_picker(response=None, request=None) -> None:
	"""`after_request` hook."""
	if not (response and request) or request.method != "GET" or response.status_code != 200:
		return
	if request.path != PAGE and not request.path.startswith(PAGE + "/"):
		return
	if response.mimetype != "text/html" or response.direct_passthrough or frappe.session.user == "Guest":
		return
	before, head_end, after = response.get_data(as_text=True).partition("</head>")
	if head_end:
		response.set_data(before + script_tag() + head_end + after)
