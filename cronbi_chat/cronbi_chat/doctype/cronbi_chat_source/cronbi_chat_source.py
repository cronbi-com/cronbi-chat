import re
from datetime import timedelta
from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import escape_html, get_datetime, now_datetime
from frappe.utils.password import get_decrypted_password

MIN_SIGNING_KEY_LENGTH = 32
DEFAULT_ROTATION = timedelta(hours=1)
MAX_ROTATION = timedelta(days=7)
# Keys are joined with ":" into unique keys, so the parts stay short and plain.
SOURCE_KEY = re.compile(r"[a-z0-9][a-z0-9._-]{0,39}")
PROJECT = re.compile(r"[A-Za-z0-9._-]{1,40}")
ORIGINS_CACHE_KEY = "cronbi_chat:sso_origins"
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
# How a container on a developer's machine reaches the machine itself.
CONTAINER_HOST = "host.docker.internal"


def normalise_origin(value: str | None) -> str:
	"""Return `scheme://host[:port]` the way a browser sends it, or "" if it is not one.

	Lower case, no default port, no path. A host that is not plain ASCII is
	refused: browsers send such hosts in another spelling.
	"""
	text = (value or "").strip()
	if not text.isascii():
		return ""
	try:
		parsed = urlparse(text)
	except ValueError:
		# For example an unfinished IPv6 host.
		return ""
	if parsed.scheme not in ("http", "https") or not parsed.netloc or "@" in parsed.netloc:
		return ""
	if parsed.path not in ("", "/") or parsed.params or parsed.query or parsed.fragment:
		return ""
	host = (parsed.hostname or "").lower()
	if not host or host.endswith("."):
		return ""
	try:
		port = parsed.port
	except ValueError:
		return ""
	if (parsed.scheme, port) in (("https", 443), ("http", 80)):
		port = None
	if ":" in host:
		host = f"[{host}]"
	return f"{parsed.scheme}://{host}" + (f":{port}" if port else "")


def is_loopback(origin: str) -> bool:
	host = (urlparse(origin).hostname or "").lower()
	return host in LOOPBACK_HOSTS or host.endswith(".localhost")


class CronbiChatSource(Document):
	def validate(self):
		if not SOURCE_KEY.fullmatch(self.source_key or ""):
			frappe.throw(_("Source Key may hold lowercase letters, digits, dot, dash and underscore only"))

		self.base_url = (self.base_url or "").strip().rstrip("/")
		parsed = urlparse(self.base_url)
		if parsed.scheme not in ("http", "https") or not parsed.netloc or "@" in parsed.netloc:
			frappe.throw(_("Base URL must start with http:// or https://"))

		self._validate_keys()
		self._validate_origins()

		self._validate_sign_on_channels()

		projects = []
		for row in self.routes:
			row.project = (row.project or "").strip()
			if not PROJECT.fullmatch(row.project):
				frappe.throw(_("Project may hold letters, digits, dot, dash and underscore only"))
			projects.append(row.project.lower())
		if len(projects) != len(set(projects)):
			frappe.throw(_("A project can be routed to one channel only"))

	def _validate_keys(self):
		now = now_datetime()
		rotated = False
		if self.is_new() or not self._is_placeholder(self.signing_key):
			key = self.signing_key or ""
			if len(key) < MIN_SIGNING_KEY_LENGTH or set(key) == {"*"}:
				frappe.throw(
					_("Signing Key must be at least {0} characters long").format(MIN_SIGNING_KEY_LENGTH)
				)
			for other in frappe.get_all("Cronbi Chat Source", filters={"name": ["!=", self.name]}, pluck="name"):
				if _stored_key(other, "signing_key") == key:
					frappe.throw(_("Another source already uses this Signing Key"))
			old = None if self.is_new() else _stored_key(self.name, "signing_key")
			if old and old != key:
				# The old key keeps working for a while, so the other site can
				# switch without a gap. Nobody has to type the old key again.
				rotated = True
				self.previous_signing_key = old
				if not self.previous_key_valid_until or get_datetime(self.previous_key_valid_until) <= now:
					self.previous_key_valid_until = now + DEFAULT_ROTATION

		until = get_datetime(self.previous_key_valid_until) if self.previous_key_valid_until else None
		if until and until > now + MAX_ROTATION:
			frappe.throw(_("The previous key can stay valid for at most {0} days").format(MAX_ROTATION.days))

		before = None if self.is_new() else self.get_doc_before_save()
		ended_before = bool(
			before
			and (
				not before.previous_key_valid_until
				or get_datetime(before.previous_key_valid_until) <= now
			)
		)
		# A key whose time has ended is removed. Moving the end time forward
		# must not bring an old, possibly leaked key back.
		revived = ended_before and not rotated and self._is_placeholder(self.previous_signing_key)
		if revived or not until or until <= now or not self.previous_signing_key:
			self.previous_signing_key = ""
			self.previous_key_valid_until = None
		elif not self._is_placeholder(self.previous_signing_key):
			if len(self.previous_signing_key) < MIN_SIGNING_KEY_LENGTH:
				frappe.throw(
					_("Signing Key must be at least {0} characters long").format(MIN_SIGNING_KEY_LENGTH)
				)

	def _validate_origins(self):
		self.allowed_origins = _origin_lines(
			self.allowed_origins,
			_("Allowed Origins must hold addresses like https://panel.example.com, one per line"),
		)
		self.product_link_origins = _origin_lines(
			self.product_link_origins,
			_("Product Link Origins must hold addresses like https://shop.example.com, one per line"),
		)
		if (self.product_site_url or "").strip():
			origin = normalise_origin(self.product_site_url)
			if not _may_be_asked(origin):
				frappe.throw(_("Product Site URL must be an address like https://shop.example.com"))
			self.product_site_url = origin
		if self.product_search_enabled and not self.product_site():
			frappe.throw(_("Product search needs an https address. Fill in Product Site URL."))

	def _validate_sign_on_channels(self):
		before = self.get_doc_before_save()
		known = {row.channel for row in before.sso_channels} if before else set()
		listed = set()
		for row in list(self.sso_channels):
			if row.channel in listed:
				self.remove(row)
				continue
			listed.add(row.channel)
			if row.channel not in known:
				self._validate_new_channel(row.channel)

	def _validate_new_channel(self, name):
		"""Only a new row is checked. A channel changed later must not lock this record: it is ignored at sign-in."""
		channel = frappe.db.get_value(
			"Raven Channel", name, ["type", "is_archived", "is_thread", "is_direct_message"], as_dict=True
		)
		# People can join any other kind of channel by themselves.
		if (
			not channel
			or channel.type != "Private"
			or channel.is_archived
			or channel.is_thread
			or channel.is_direct_message
		):
			frappe.throw(_("Sign-on channel {0} must be a private channel").format(name))
		other = frappe.db.get_value(
			"Cronbi Chat SSO Channel",
			{"channel": name, "parenttype": self.doctype, "parent": ["!=", self.name or ""]},
			"parent",
		)
		if other:
			frappe.throw(_("Channel {0} already opens the panel of {1}").format(name, other))
		# Before this moment any member could add people. The administrator sees whom the panel opens for.
		members = frappe.get_all("Raven Channel Member", {"channel_id": name}, pluck="user_id")
		people = frappe.get_all("User", {"name": ["in", members]}, pluck="name", order_by="name") if members else []
		frappe.msgprint(
			_("These people can now enter from this panel through {0}: {1}").format(
				escape_html(name), escape_html(", ".join(people)) or "-"
			)
		)

	def _is_placeholder(self, value: str | None) -> bool:
		# Frappe shows a saved password as asterisks. On a saved record that
		# value means "unchanged". A new record always needs a real key.
		return not self.is_new() and bool(value) and set(value) == {"*"}

	def on_update(self):
		_forget_origins()

	def on_trash(self):
		_forget_origins()

	def origins(self) -> list[str]:
		return [line for line in (self.allowed_origins or "").splitlines() if line]

	def product_site(self) -> str:
		"""The site that is asked for products, or "" if its address is not safe."""
		origin = self.product_site_url or _origin_of(self.base_url)
		return origin if _may_be_asked(origin) else ""

	def product_origins(self) -> set[str]:
		"""Addresses a product link or picture may point to."""
		listed = (self.product_link_origins or "").splitlines()
		return {_origin_of(self.base_url), self.product_site(), *self.origins(), *listed} - {""}

	def channel_for(self, project: str) -> str | None:
		for row in self.routes:
			if row.project == project:
				return row.channel
		return None


def _is_safe_origin(origin: str) -> bool:
	# Plain http is for a developer's own machine only.
	return origin.startswith("https://") or (bool(origin) and is_loopback(origin))


def _may_be_asked(origin: str) -> bool:
	"""May this server send a signed question to the address?"""
	return _is_safe_origin(origin) or (bool(origin) and urlparse(origin).hostname == CONTAINER_HOST)


def _origin_lines(text: str | None, message: str) -> str:
	"""One normalised address per line, without repeats."""
	origins = [normalise_origin(line) for line in (text or "").splitlines() if line.strip()]
	if not all(_is_safe_origin(origin) for origin in origins):
		frappe.throw(message)
	return "\n".join(dict.fromkeys(origins))


def _origin_of(url: str | None) -> str:
	parsed = urlparse(url or "")
	return normalise_origin(f"{parsed.scheme}://{parsed.netloc}")


def _stored_key(source: str, fieldname: str) -> str | None:
	return get_decrypted_password("Cronbi Chat Source", source, fieldname, raise_exception=False)


def _forget_origins() -> None:
	frappe.cache.delete_value(ORIGINS_CACHE_KEY)
	# Again after the commit: a request in between may have cached the old list.
	frappe.db.after_commit.add(lambda: frappe.cache.delete_value(ORIGINS_CACHE_KEY))
