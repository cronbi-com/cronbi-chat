"""Housekeeping of live support without any scheduled job.

It runs after an ordinary live support request, at most once a minute. If no
visitor opens a website, nothing happens until the next one does.
"""

from __future__ import annotations

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import now_datetime

from cronbi_chat.live import service

IDLE_MINUTES = 30
RETENTION_DAYS = 30
EVERY_SECONDS = 60
IDLE_BATCH = 10
OLD_BATCH = 50
DUE_KEY = "cronbi_chat:live_limit:cleanup"


def is_due() -> bool:
	"""True for one request a minute."""
	return bool(frappe.cache.set(frappe.cache.make_key(DUE_KEY), 1, ex=EVERY_SECONDS, nx=True))


def run_if_due() -> None:
	"""Called after the answer was sent. A fault here never reaches a visitor."""
	try:
		if is_due():
			sweep()
			frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.logger("cronbi_chat").exception("live support housekeeping failed")


def sweep() -> None:
	now = now_datetime()
	idle = frappe.get_all(
		service.CONVERSATION,
		{"status": "Open", "last_seen": ["<", now - timedelta(minutes=IDLE_MINUTES)]},
		["name", "site", "thread"],
		order_by="last_seen asc",
		limit=IDLE_BATCH,
	)
	for row in idle:
		frappe.db.set_value(service.CONVERSATION, row.name, "status", "Idle", update_modified=False)
		bot = frappe.db.get_value(service.SITE, row.site, "bot")
		if bot and row.thread and frappe.db.exists("Raven Channel", row.thread):
			line = _("The visitor left the page. The visitor sees new answers only after coming back.", service._site_language())
			service.post_line(bot, row.thread, line)

	old = frappe.get_all(
		service.CONVERSATION,
		{"last_seen": ["<", now - timedelta(days=RETENTION_DAYS)]},
		pluck="name",
		limit=OLD_BATCH,
	)
	if old:
		frappe.db.delete(service.LINK, {"conversation": ["in", old]})
		frappe.db.delete(service.CONVERSATION, {"name": ["in", old]})
