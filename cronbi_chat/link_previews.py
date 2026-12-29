"""No message shows a preview card for a link. The link itself stays.

Raven has no switch for the whole site: its list of blocked links takes one address at a time. Each
message has a mark of its own, `hide_link_preview`. With the mark Raven draws no card and its page
asks for no preview, so this app sets the mark on every message.
"""

import frappe
from frappe.model.document import Document


class MessageWithoutPreview(Document):
	"""Extends Raven's message. See `extend_doctype_class` in hooks.py."""

	def before_validate(self):
		super().before_validate()
		self.hide_link_preview = 1

	def queue_link_preview_processing(self):
		"""Raven opens the linked page here to make the card. Nobody sees the card, so nothing is opened."""


def hide_old_ones() -> None:
	"""`after_migrate` hook. Messages from before this rule. Their date of change stays, so nobody sees an edit."""
	frappe.db.set_value(
		"Raven Message", {"hide_link_preview": 0}, "hide_link_preview", 1, update_modified=False
	)
