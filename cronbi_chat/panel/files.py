"""The file of a message, for the chat inside a panel.

Raven gives the page the address of a file. In a panel that address does not work: the web server
in front of the site sends private files itself and leaves out the header that lets a page of
another address read the answer. So the file comes through this method. Nobody gets more here than
at the file's own address: the same two checks decide, Raven's for the message, Frappe's for the file.
"""

from __future__ import annotations

from pathlib import Path

import frappe
from frappe.core.doctype.access_log.access_log import make_access_log
from frappe.core.doctype.file.utils import find_file_by_url
from werkzeug.utils import send_file

from cronbi_chat.live.files import OWN_ADDRESSES, type_of
from cronbi_chat.panel.messages import refuse

UNKNOWN_TYPE = "application/octet-stream"
FIRST_BYTES = 1024


@frappe.whitelist(methods=["GET"])
def read(message: str):
	"""GET /api/method/cronbi_chat.panel.files.read"""
	row = frappe.db.get_value("Raven Message", message, ["name", "file"], as_dict=True)
	if not row or not frappe.has_permission("Raven Message", "read", row.name):
		refuse()
	address, _mark, query = (row.file or "").partition("?")
	if not address.startswith(OWN_ADDRESSES):
		raise frappe.DoesNotExistError
	file = find_file_by_url(address, name=query.removeprefix("fid=") if query.startswith("fid=") else None)
	if not file:
		raise frappe.PermissionError
	path = Path(file.get_full_path())
	if not path.is_file():
		raise frappe.DoesNotExistError
	make_access_log(doctype="File", document=file.name, file_type=path.suffix[1:])

	with path.open("rb") as content:
		kind = type_of(content.read(FIRST_BYTES))
	response = send_file(
		path.resolve(),
		environ=frappe.local.request.environ,
		# The content decides, not the name. A page or a script never runs from this address.
		mimetype=kind or UNKNOWN_TYPE,
		as_attachment=True,
		download_name=path.name,
	)
	response.headers["X-Content-Type-Options"] = "nosniff"
	response.headers["Content-Security-Policy"] = "sandbox; default-src 'none'"
	response.headers["Cache-Control"] = "private, no-store"
	return response
