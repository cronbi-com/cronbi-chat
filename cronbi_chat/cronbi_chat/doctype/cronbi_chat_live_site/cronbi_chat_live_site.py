import re
from datetime import datetime
from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_time

from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import is_loopback, normalise_origin

SITE_KEY = re.compile(r"[a-z0-9][a-z0-9._-]{0,39}")
ORIGINS_CACHE_KEY = "cronbi_chat:live_origins"
MAX_SENTENCE_CHARS = 300
SATURDAY = 5
LAST_OPEN_WEEKDAY = {"Monday to Friday": 4, "Monday to Saturday": 5}


class CronbiChatLiveSite(Document):
	"""A public website whose visitors can write to a Raven channel."""

	def validate(self):
		if not SITE_KEY.fullmatch(self.site_key or ""):
			frappe.throw(_("Site Key may hold lowercase letters, digits, dot, dash and underscore only"))
		self._validate_origins()
		self._validate_hours()
		if self.channel and not usable_channel(self.channel):
			# Anybody in the workspace could read the visitors' messages in any other kind of channel.
			frappe.throw(_("Live support needs a private channel that is not archived"))
		for field in ("welcome_text", "outside_hours_text", "welcome_text_en", "outside_hours_text_en"):
			if len(self.get(field) or "") > MAX_SENTENCE_CHARS:
				frappe.throw(_("A sentence can be at most {0} characters long").format(MAX_SENTENCE_CHARS))
		for field in ("privacy_url", "privacy_url_en"):
			self.set(field, (self.get(field) or "").strip())
			if self.get(field) and not _is_page_address(self.get(field)):
				frappe.throw(_("The privacy notice address must start with https://"))
		if self.enabled:
			for field in ("channel", "bot", "allowed_origins", "privacy_url"):
				if not self.get(field):
					frappe.throw(
						_("Fill in “{0}” before you turn live support on").format(_(self.meta.get_label(field)))
					)

	def _validate_origins(self):
		origins = []
		for line in (self.allowed_origins or "").splitlines():
			if not line.strip():
				continue
			origin = normalise_origin(line)
			# Plain http is for a developer's own machine only.
			if not origin or (origin.startswith("http://") and not is_loopback(origin)):
				frappe.throw(_("Allowed Origins must hold addresses like https://panel.example.com, one per line"))
			if origin not in origins:
				origins.append(origin)
		self.allowed_origins = "\n".join(origins)

	def _validate_hours(self):
		for opens_at, closes_at in (
			(self.opens_at, self.closes_at),
			(self.saturday_opens_at, self.saturday_closes_at),
		):
			if bool(opens_at) != bool(closes_at):
				frappe.throw(_("Write both times or leave both times empty"))
			if opens_at and get_time(opens_at) >= get_time(closes_at):
				frappe.throw(_("The opening time must be before the closing time"))

	def on_update(self):
		_forget_origins()

	def on_trash(self):
		_forget_origins()

	def origins(self) -> list[str]:
		return [line for line in (self.allowed_origins or "").splitlines() if line]

	def is_open(self, now: datetime) -> bool:
		"""`now` is the wall clock of the team, see `service.team_clock`."""
		if now.weekday() > LAST_OPEN_WEEKDAY.get(self.open_days, 6):
			return False
		opens_at, closes_at = self.opens_at, self.closes_at
		if now.weekday() == SATURDAY and self.saturday_opens_at and self.saturday_closes_at:
			opens_at, closes_at = self.saturday_opens_at, self.saturday_closes_at
		if not opens_at or not closes_at:
			return True
		return get_time(opens_at) <= now.time() < get_time(closes_at)


def usable_channel(channel: str) -> bool:
	return bool(
		frappe.db.exists(
			"Raven Channel",
			{"name": channel, "type": "Private", "is_archived": 0, "is_thread": 0, "is_direct_message": 0},
		)
	)


def _is_page_address(value: str) -> bool:
	parsed = urlparse(value)
	origin = normalise_origin(f"{parsed.scheme}://{parsed.netloc}")
	return bool(origin) and (parsed.scheme == "https" or is_loopback(origin))


def _forget_origins() -> None:
	frappe.cache.delete_value(ORIGINS_CACHE_KEY)
	# Again after the commit: a request in between may have cached the old list.
	frappe.db.after_commit.add(lambda: frappe.cache.delete_value(ORIGINS_CACHE_KEY))
