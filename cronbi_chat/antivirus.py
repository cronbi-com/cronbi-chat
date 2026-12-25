"""Every file is scanned on the server before it is stored.

The scanner is ClamAV's own service, `clamd`. The site config names its address:
`"cronbi_chat_clamav": "host:3310"`. Without an address files are not scanned, and
nothing on the page claims that they are. With an address a file is stored only after
the scanner says that it is clean. If the scanner does not answer, the file is refused.
"""

from __future__ import annotations

import socket
import struct
import time
from pathlib import Path

import frappe
from frappe import _
from frappe.model.document import Document

HEADER = "X-Cronbi-Chat-Scan"  # clean, virus or unavailable: the page shows the real result
CONNECT_SECONDS = 5
SCAN_SECONDS = 20  # for the whole scan: a silent scanner must not hold the web workers
CHUNK_BYTES = 1024 * 1024
MAX_ANSWER_BYTES = 4096
UNFINISHED = ".temp-"  # Frappe keeps the parts of an unfinished upload under this name


class VirusFoundError(frappe.ValidationError):
	pass


class ScannerUnavailableError(frappe.ValidationError):
	pass


class ScannedFile(Document):
	"""Extends Frappe's File. See `extend_doctype_class` in hooks.py."""

	def check_max_file_size(self):
		"""Frappe calls this with the final content, before it looks for a copy and before it writes."""
		size = super().check_max_file_size()
		refuse_unless_clean(self._content, self.file_name)
		return size

	def validate(self):
		"""An existing file may be given another address. The content there may not be scanned yet."""
		super().validate()
		if not is_active() or self.is_folder or self.is_remote_file or not self.file_url:
			return
		if Path(self.file_url).name.startswith(UNFINISHED):
			frappe.throw(_("This upload is not finished."))
		if not self.is_new() and self.has_value_changed("file_url"):
			refuse_unless_clean(Path(self.get_full_path()).read_bytes(), self.file_name)


def is_active() -> bool:
	return bool(frappe.conf.get("cronbi_chat_clamav"))


def refuse_unless_clean(content: bytes | str | None, file_name: str | None) -> None:
	if not is_active() or not content:
		return
	try:
		virus = find_virus(content.encode() if isinstance(content, str) else content)
	except (OSError, ValueError) as error:
		_tell_page("unavailable")
		_log("Virus scanner does not answer", f"{type(error).__name__}: {error}", file_name)
		frappe.throw(
			_("The file could not be scanned for viruses. Try again later."), ScannerUnavailableError
		)
	if virus:
		_tell_page("virus")
		_log("File with a virus refused", virus, file_name)
		frappe.throw(_("A virus was found in this file. The file was not saved."), VirusFoundError)
	_tell_page("clean")


def find_virus(content: bytes) -> str | None:
	"""The name of the virus, or None for a clean file. An unclear answer is an error, never a clean file."""
	host, _colon, port = str(frappe.conf.get("cronbi_chat_clamav")).rpartition(":")
	if not host or not port.isdecimal():
		raise ValueError("cronbi_chat_clamav must be host:port")
	with socket.create_connection((host, int(port)), timeout=CONNECT_SECONDS) as connection:
		deadline = time.monotonic() + SCAN_SECONDS

		def send(data) -> None:
			connection.settimeout(max(deadline - time.monotonic(), 0.001))
			connection.sendall(data)

		send(b"zINSTREAM\0")
		view = memoryview(content)
		for start in range(0, len(view), CHUNK_BYTES):
			chunk = view[start : start + CHUNK_BYTES]
			send(struct.pack("!L", len(chunk)))
			send(chunk)
		send(struct.pack("!L", 0))
		answer = b""
		while not answer.endswith(b"\0") and len(answer) < MAX_ANSWER_BYTES:
			connection.settimeout(max(deadline - time.monotonic(), 0.001))
			part = connection.recv(MAX_ANSWER_BYTES)
			if not part:
				break
			answer += part
	if answer == b"stream: OK\0":
		return None
	if answer.startswith(b"stream: ") and answer.endswith(b" FOUND\0"):
		return answer[len(b"stream: ") : -len(b" FOUND\0")].decode(errors="replace")
	raise ValueError(f"unexpected answer {answer[:200]!r}")


def tell_state() -> None:
	"""`after_migrate` hook."""
	if not is_active():
		print("cronbi_chat: files are not scanned for viruses. Set cronbi_chat_clamav in the site config.")
		return
	try:
		find_virus(b"cronbi_chat")
	except (OSError, ValueError) as error:
		print(f"cronbi_chat: the virus scanner does not answer, so every upload is refused. {error}")
		return
	print("cronbi_chat: the virus scanner scans every file.")


def _tell_page(result: str) -> None:
	if (headers := getattr(frappe.local, "response_headers", None)) is not None:
		headers.set(HEADER, result)


def _log(title: str, detail: str, file_name: str | None) -> None:
	"""The request is rolled back, so the record is written later."""
	frappe.log_error(
		title=title,
		message=f"{detail}\nFile: {file_name}\nUser: {frappe.session.user}",
		defer_insert=True,
	)
