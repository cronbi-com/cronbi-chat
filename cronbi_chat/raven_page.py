"""Adds small scripts to Raven's own page: product picker, team names, notifications, pull to refresh.

It also shows the virus scan state and takes "Show preview" out of the menus, since no message has a preview.
Raven has no place for a plugin, and this app does not fork Raven. So the scripts are
added to the page of a signed-in person. A script does nothing when it does not know
the page.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import frappe

from cronbi_chat import antivirus

PUBLIC = Path(__file__).resolve().parent / "public"
SCRIPTS = ("urun-secimi", "takim", "bildirim", "yenileme", "onizleme")
SCAN_SCRIPT = "tarama"  # only on a site whose files are scanned
PAGE = "/raven"


def script_tags() -> str:
	folders = (*SCRIPTS, SCAN_SCRIPT) if antivirus.is_active() else SCRIPTS
	return "".join(_script_tag(folder) for folder in folders)


@lru_cache(maxsize=len(SCRIPTS) + 1)
def _script_tag(folder: str) -> str:
	"""The address changes with the content, so a browser never keeps an old copy."""
	digest = hashlib.sha256()
	for path in sorted((PUBLIC / folder).iterdir()):
		digest.update(path.name.encode() + path.read_bytes())
	return f'<script type="module" src="/assets/cronbi_chat/{folder}/raven.js?v={digest.hexdigest()[:12]}"></script>'


def add_scripts(response=None, request=None) -> None:
	"""`after_request` hook."""
	if not (response and request) or request.method != "GET" or response.status_code != 200:
		return
	if request.path != PAGE and not request.path.startswith(PAGE + "/"):
		return
	if response.mimetype != "text/html" or response.direct_passthrough or frappe.session.user == "Guest":
		return
	before, head_end, after = response.get_data(as_text=True).partition("</head>")
	if head_end:
		response.set_data(before + script_tags() + head_end + after)
