"""Files the team sends to a visitor: PDF and pictures, nothing else.

The visitor never learns the address of a file. The website asks for the message,
and the answer carries the content. Which messages a visitor may ask for is decided
in `service._visible_messages`.
"""

from __future__ import annotations

from pathlib import Path

import frappe

from cronbi_chat.live import messages

MAX_BYTES = 10 * 1024 * 1024
MAX_NAME_CHARS = 100
KINDS = {"pdf": "pdf", "png": "image", "jpg": "image", "jpeg": "image", "gif": "image", "webp": "image"}
OWN_ADDRESSES = ("/private/files/", "/files/")


def of_messages(rows: list) -> dict[str, dict]:
	"""What the website shows of the files of these messages. A file that may not leave is not in it."""
	return {
		name: {"name": shown_name(_given_name(file), _extension(file)), "kind": _kind(file), "size": file.file_size}
		for name, file in _records(rows).items()
	}


def read(row) -> dict | None:
	"""The content and its type. None if the file is not there or is not what its name says."""
	file = _records([row]).get(row.name)
	if not file:
		return None
	try:
		content = Path(frappe.get_doc("File", file.name).get_full_path()).read_bytes()
	except (OSError, frappe.ValidationError):
		return None
	mime = _type_of(content)
	if len(content) > MAX_BYTES or not mime or (mime == "application/pdf") != (_kind(file) == "pdf"):
		return None
	return {"content": content, "type": mime}


def shown_name(name: str | None, extension: str) -> str:
	ending = f".{extension}"
	name = messages.clean_line(name or "", 1000)
	if name.lower().endswith(ending):
		name, ending = name[: -len(ending)], name[-len(ending) :]
	return (name[: MAX_NAME_CHARS - len(ending)] or "dosya") + ending


def _records(rows: list) -> dict[str, frappe._dict]:
	"""The file record of each message. The sender uploaded it for this very message.

	The field of the message is only an address. Without this check a message could
	carry the address of a file that its sender may not read.
	"""
	wanted = {row.name: row for row in rows if (row.file or "").startswith(OWN_ADDRESSES)}
	if not wanted:
		return {}
	found = {}
	for file in frappe.get_all(
		"File",
		{"attached_to_doctype": "Raven Message", "attached_to_name": ["in", list(wanted)]},
		["name", "file_name", "file_url", "file_size", "content_hash", "owner", "attached_to_name"],
		order_by="creation asc",
	):
		row = wanted[file.attached_to_name]
		if file.file_url == row.file and file.owner == row.owner and _kind(file) and 0 < file.file_size <= MAX_BYTES:
			found[row.name] = file
	return found


def _given_name(file) -> str:
	"""The name without the six letters Frappe adds when the disk has another file of that name."""
	path = Path(file.file_name or "")
	added = (file.content_hash or "")[-6:]
	return path.stem.removesuffix(added) + path.suffix if added and path.stem != added else path.name


def _extension(file) -> str:
	return Path(file.file_url).suffix.lstrip(".").lower()


def _kind(file) -> str | None:
	return KINDS.get(_extension(file))


def _type_of(content: bytes) -> str | None:
	"""The type the content itself shows. A page or a script has none of these beginnings."""
	if b"%PDF-" in content[:1024]:  # Some programs write an empty line first. Readers accept it.
		return "application/pdf"
	for beginning, mime in (
		(b"\x89PNG\r\n\x1a\n", "image/png"),
		(b"\xff\xd8\xff", "image/jpeg"),
		(b"GIF87a", "image/gif"),
		(b"GIF89a", "image/gif"),
	):
		if content.startswith(beginning):
			return mime
	return "image/webp" if content[:4] == b"RIFF" and content[8:12] == b"WEBP" else None
