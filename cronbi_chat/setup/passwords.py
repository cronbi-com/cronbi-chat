"""Gives a first password to the chat people who have none.

The passwords go to one file that only its owner can open. They are not printed,
not logged and not returned. Hand each person their own lines, then delete the file.
"""

from __future__ import annotations

import os
import secrets

import frappe
from frappe import _
from frappe.utils.password import update_password

from cronbi_chat.accounts import has_password
from cronbi_chat.setup.sources import _private_folder

FILE_NAME = "parolalar.txt"
# Without the characters that people mix up when they read them aloud.
ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LENGTH = 16


def prepare(folder: str, users: list[str] | None = None) -> dict:
	"""Usage: bench --site <site> execute cronbi_chat.setup.passwords.prepare --kwargs '{"folder": "/home/frappe/parola"}'

	A person who has a password keeps it, so the command is safe to repeat.
	`users` names people who get a new one even so.
	"""
	frappe.only_for("System Manager")
	filters = {"type": "User", "enabled": 1, "user": ["not in", frappe.STANDARD_USERS]}
	people = frappe.get_all("Raven User", filters, ["user", "full_name"], order_by="full_name asc")
	if users:
		unknown = set(users) - {row.user for row in people}
		if unknown:
			frappe.throw(_("Not an open chat account: {0}").format(", ".join(sorted(unknown))))
		people = [row for row in people if row.user in users]
	else:
		people = [row for row in people if not has_password(row.user)]
	if not people:
		return {"people": 0, "file": None}

	path = os.path.join(_private_folder(folder), FILE_NAME)
	if os.path.lexists(path):
		frappe.throw(_("The password file is already there. Hand it out and delete it first: {0}").format(path))
	address = frappe.utils.get_url()
	frappe.db.savepoint("cronbi_chat_passwords")
	handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
	try:
		with os.fdopen(handle, "w", encoding="utf-8") as file:
			for row in people:
				password = "".join(secrets.choice(ALPHABET) for _number in range(LENGTH))
				update_password(row.user, password, logout_all_sessions=True)
				file.write(f"{row.full_name}\nAdres: {address}\nE-posta: {row.user}\nParola: {password}\n\n")
	except BaseException:
		frappe.db.rollback(save_point="cronbi_chat_passwords")
		os.unlink(path)
		raise
	return {"people": len(people), "file": path}
