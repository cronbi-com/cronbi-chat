"""Every file is checked on the server before it is stored."""

from __future__ import annotations

import socket
import struct
import threading
import time
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat import antivirus, raven_page


class FakeScanner:
	"""Speaks the part of the clamd protocol the app uses, and keeps what it received."""

	def __init__(self, answer: bytes):
		self.answer = answer
		self.received: list[bytes] = []
		self.server = socket.create_server(("127.0.0.1", 0))
		self.address = f"127.0.0.1:{self.server.getsockname()[1]}"
		threading.Thread(target=self._serve, daemon=True).start()

	def _serve(self):
		while True:
			try:
				connection, _peer = self.server.accept()
			except OSError:
				return
			with connection, connection.makefile("rb") as stream:
				if stream.read(10) != b"zINSTREAM\0":
					continue
				content = b""
				while size := struct.unpack("!L", stream.read(4))[0]:
					content += stream.read(size)
				self.received.append(content)
				connection.sendall(self.answer)

	def close(self):
		self.server.close()


class TestAntivirus(IntegrationTestCase):
	def scanner(self, answer: bytes) -> FakeScanner:
		scanner = FakeScanner(answer)
		self.addCleanup(scanner.close)
		self.use(scanner.address)
		return scanner

	def use(self, address: str | None):
		change = patch.dict(frappe.conf, {"cronbi_chat_clamav": address})
		change.start()
		self.addCleanup(change.stop)

	def setUp(self):
		frappe.local.response_headers.pop(antivirus.HEADER, None)

	def store(self, content: bytes, name: str = "deneme.txt"):
		return frappe.get_doc(
			{"doctype": "File", "file_name": name, "content": content, "is_private": 1}
		).insert(ignore_permissions=True)

	def test_clean_file_is_stored_after_the_scan(self):
		scanner = self.scanner(b"stream: OK\0")
		content = b"temiz dosya " + frappe.generate_hash().encode()

		file = self.store(content)

		self.assertEqual(scanner.received, [content])
		self.assertTrue(file.exists_on_disk())
		self.assertEqual(frappe.local.response_headers.get(antivirus.HEADER), "clean")

	def test_big_file_arrives_whole(self):
		scanner = self.scanner(b"stream: OK\0")
		content = frappe.generate_hash().encode() * 60_000

		self.store(content)

		self.assertEqual(scanner.received, [content])

	def test_file_with_a_virus_never_reaches_the_disk(self):
		self.scanner(b"stream: Eicar-Test-Signature FOUND\0")
		content = b"virus " + frappe.generate_hash().encode()

		with (
			patch("frappe.core.doctype.file.file.File.write_file") as write,
			patch.object(frappe, "log_error") as log,
			self.assertRaises(antivirus.VirusFoundError),
		):
			self.store(content)

		write.assert_not_called()
		self.assertIn("Eicar-Test-Signature", log.call_args.kwargs["message"])
		self.assertTrue(log.call_args.kwargs["defer_insert"])
		self.assertEqual(frappe.local.response_headers.get(antivirus.HEADER), "virus")

	def test_same_content_is_scanned_again(self):
		"""The file may have been stored before the scanner knew the virus."""
		content = b"eski dosya " + frappe.generate_hash().encode()
		self.use(None)
		self.store(content)
		self.scanner(b"stream: New-Virus FOUND\0")

		with self.assertRaises(antivirus.VirusFoundError):
			self.store(content)

	def test_new_content_of_an_existing_file_is_scanned(self):
		self.use(None)
		file = self.store(b"ilk hali " + frappe.generate_hash().encode())
		self.scanner(b"stream: New-Virus FOUND\0")

		with self.assertRaises(antivirus.VirusFoundError):
			file.save_file(content=b"yeni hali", overwrite=True)

	def test_unfinished_upload_cannot_become_a_file(self):
		"""Frappe keeps the parts of a big upload on the disk unscanned. The sender can work out that address."""
		self.scanner(b"stream: OK\0")
		buffer = Path(frappe.get_site_path("private", "files", f".temp-{frappe.generate_hash()}"))
		buffer.write_bytes(b"taranmamis parca")
		self.addCleanup(buffer.unlink, missing_ok=True)
		file = self.store(b"temiz " + frappe.generate_hash().encode())

		for address in (f"/private/files/{buffer.name}", f"/private/files/%2Etemp-{buffer.name[6:]}"):
			with self.subTest(address=address):
				file.reload()
				file.file_url = address
				with self.assertRaises(frappe.ValidationError):
					file.save(ignore_permissions=True)
				with self.assertRaises(frappe.ValidationError):
					frappe.get_doc({"doctype": "File", "file_url": address, "is_private": 1}).insert(
						ignore_permissions=True
					)

	def test_file_that_moves_to_other_content_is_scanned(self):
		self.scanner(b"stream: OK\0")
		file = self.store(b"temiz " + frappe.generate_hash().encode())
		other = Path(frappe.get_site_path("private", "files", f"{frappe.generate_hash()}.txt"))
		other.write_bytes(b"taranmamis")
		self.addCleanup(other.unlink, missing_ok=True)
		scanner = self.scanner(b"stream: New-Virus FOUND\0")

		file.file_url = f"/private/files/{other.name}"
		with self.assertRaises(antivirus.VirusFoundError):
			file.save(ignore_permissions=True)

		self.assertEqual(scanner.received, [b"taranmamis"])

	def test_silent_scanner_does_not_hold_the_request(self):
		listener = socket.create_server(("127.0.0.1", 0))
		self.addCleanup(listener.close)
		self.use(f"127.0.0.1:{listener.getsockname()[1]}")
		start = time.monotonic()

		with (
			patch.object(antivirus, "SCAN_SECONDS", 0.3),
			self.assertRaises(antivirus.ScannerUnavailableError),
		):
			self.store(b"yanitsiz " + frappe.generate_hash().encode())

		self.assertLess(time.monotonic() - start, 3)

	def test_closed_scanner_stops_the_upload(self):
		scanner = self.scanner(b"")
		scanner.close()

		with self.assertRaises(antivirus.ScannerUnavailableError):
			self.store(b"taranamayan " + frappe.generate_hash().encode())

		self.assertEqual(frappe.local.response_headers.get(antivirus.HEADER), "unavailable")

	def test_unknown_answer_is_not_a_clean_file(self):
		for answer in (b"", b"INSTREAM size limit exceeded. ERROR\0", b"stream: OK", b"UNKNOWN COMMAND\0"):
			with self.subTest(answer=answer):
				self.scanner(answer)
				with self.assertRaises(antivirus.ScannerUnavailableError):
					self.store(b"belirsiz " + frappe.generate_hash().encode())

	def test_wrong_address_stops_the_upload(self):
		for address in ("sunucu", "sunucu:kapi", ":3310"):
			with self.subTest(address=address):
				self.use(address)
				with self.assertRaises(antivirus.ScannerUnavailableError):
					self.store(b"adres " + frappe.generate_hash().encode())

	def test_without_a_scanner_nothing_claims_a_scan(self):
		self.use(None)

		self.store(b"taranmayan " + frappe.generate_hash().encode())

		self.assertIsNone(frappe.local.response_headers.get(antivirus.HEADER))
		self.assertNotIn("/tarama/", raven_page.script_tags())

	def test_page_shows_the_scan_only_with_a_scanner(self):
		self.use("127.0.0.1:3310")

		self.assertIn("/assets/cronbi_chat/tarama/raven.js", raven_page.script_tags())

	def test_migrate_says_whether_files_are_scanned(self):
		self.use(None)
		with patch("builtins.print") as shown:
			antivirus.tell_state()
		self.assertIn("not scanned", shown.call_args.args[0])

		self.scanner(b"stream: OK\0")
		with patch("builtins.print") as shown:
			antivirus.tell_state()
		self.assertIn("scans every file", shown.call_args.args[0])

		self.use("127.0.0.1:1")
		with patch("builtins.print") as shown:
			antivirus.tell_state()
		self.assertIn("does not answer", shown.call_args.args[0])
