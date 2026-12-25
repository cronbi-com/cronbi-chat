"""Idempotent setup of Raven workspaces, channels and memberships from a config.

The config is a plain dict (usually loaded from a private JSON file that is
never committed). Running `apply` twice gives the same result as running it
once. It only creates what is missing. It never deletes and never changes an
existing record: a channel member that is not in the config is reported as
extra, and an existing channel keeps its type and its members keep their role.

Raven adds the user who runs the setup as an admin member of every new
workspace. That user is not a member of the channels.

Shape of the config: see `structure.example.json` next to this file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import frappe

from cronbi_chat import owner

CHANNEL_TYPES = ("Private", "Public", "Open")
WORKSPACE_TYPES = ("Private", "Public")
EVERYONE = "@herkes"

_DOTTED_CAPITAL_I = str.maketrans({"İ": "i"})


def channel_slug(name: str) -> str:
	"""Return the channel name the way Raven stores it.

	Raven lowercases the name with Python and replaces spaces with dashes.
	Python turns the dotted Turkish capital into two characters, so that one
	letter is mapped first. Every other letter follows Raven's own rule.
	"""
	return "-".join(name.strip().translate(_DOTTED_CAPITAL_I).lower().split())


@dataclass
class ChannelPlan:
	name: str
	type: str
	members: list[str]
	description: str = ""


@dataclass
class WorkspacePlan:
	name: str
	type: str
	members: list[str]
	channels: list[ChannelPlan] = field(default_factory=list)
	description: str = ""
	logo: str = ""


@dataclass
class Plan:
	admins: list[str]
	people: dict[str, str]  # email -> full name
	workspaces: list[WorkspacePlan]
	owners: list[str] = field(default_factory=list)


def validate_config(config: dict, allow_empty: bool = False) -> list[str]:
	"""Return a list of problems. An empty list means the config is usable.

	Groups come from the people and from the optional `groups` part. With
	`allow_empty`, a config without any person is fine: only the workspaces
	and channels are created then.
	"""
	problems: list[str] = []
	if not isinstance(config, dict):
		return ["The config must be an object."]

	people = config.get("people") or []
	emails: list[str] = []
	declared = set(config.get("groups") or [])
	groups: set[str] = set(declared)
	for row in people:
		email = (row.get("email") or "").strip().lower()
		if not email or "@" not in email:
			problems.append(f"A person has no valid e-mail: {row!r}")
			continue
		if email in emails:
			problems.append(f"The e-mail is listed twice: {email}")
		emails.append(email)
		if not (row.get("full_name") or "").strip():
			problems.append(f"The person has no full name: {email}")
		for group in row.get("groups") or []:
			if declared and group not in declared:
				problems.append(f"Unknown group for a person: {group}")
			groups.add(group)

	admins = [a.strip().lower() for a in config.get("admins") or []]
	if not admins and not (allow_empty and not emails):
		problems.append("At least one admin is required.")
	for admin in admins:
		if admin not in emails:
			problems.append(f"The admin is not in the people list: {admin}")
	for name in config.get("owners") or []:
		if name.strip().lower() not in admins:
			problems.append(f"The owner is not an admin: {name}")

	seen_workspaces: set[str] = set()
	for ws in config.get("workspaces") or []:
		ws_name = (ws.get("name") or "").strip()
		if not ws_name:
			problems.append("A workspace has no name.")
			continue
		if ws_name.lower() in seen_workspaces:
			problems.append(f"The workspace is listed twice: {ws_name}")
		seen_workspaces.add(ws_name.lower())
		if ws.get("type", "Private") not in WORKSPACE_TYPES:
			problems.append(f"Unknown workspace type in {ws_name}: {ws.get('type')}")
		for ref in ws.get("members") or []:
			if ref != EVERYONE and ref not in groups:
				problems.append(f"Unknown group in workspace {ws_name}: {ref}")

		seen_channels: set[str] = set()
		for ch in ws.get("channels") or []:
			slug = channel_slug(ch.get("name") or "")
			if not slug:
				problems.append(f"A channel in {ws_name} has no name.")
				continue
			if slug in seen_channels:
				problems.append(f"The channel is listed twice in {ws_name}: {slug}")
			seen_channels.add(slug)
			if ch.get("type", "Private") not in CHANNEL_TYPES:
				problems.append(f"Unknown channel type in {ws_name}/{slug}: {ch.get('type')}")
			for ref in ch.get("members") or []:
				if ref != EVERYONE and ref not in groups:
					problems.append(f"Unknown group in channel {ws_name}/{slug}: {ref}")
	return problems


def build_plan(config: dict, allow_empty: bool = False) -> Plan:
	"""Resolve groups to people. Raises `ValueError` if the config is not valid."""
	problems = validate_config(config, allow_empty)
	if problems:
		raise ValueError("\n".join(problems))

	people: dict[str, str] = {}
	by_group: dict[str, list[str]] = {}
	for row in config.get("people") or []:
		email = row["email"].strip().lower()
		people[email] = row["full_name"].strip()
		for group in row.get("groups") or []:
			by_group.setdefault(group, []).append(email)

	admins = [a.strip().lower() for a in config.get("admins") or []]
	everyone = list(people)

	def resolve(refs: list[str]) -> list[str]:
		found: list[str] = []
		for ref in refs:
			for email in everyone if ref == EVERYONE else by_group.get(ref, []):
				if email not in found:
					found.append(email)
		return found

	def admins_first(emails: list[str]) -> list[str]:
		# Raven makes the first member of a channel its admin.
		return admins + [e for e in emails if e not in admins]

	workspaces: list[WorkspacePlan] = []
	for ws in config.get("workspaces") or []:
		ws_members = resolve(ws.get("members") or [])
		channels: list[ChannelPlan] = []
		for ch in ws.get("channels") or []:
			ch_members = resolve(ch.get("members") or [])
			for email in ch_members:
				if email not in ws_members:
					ws_members.append(email)
			channels.append(
				ChannelPlan(
					name=channel_slug(ch["name"]),
					type=ch.get("type", "Private"),
					members=admins_first(ch_members),
					description=ch.get("description", ""),
				)
			)
		workspaces.append(
			WorkspacePlan(
				name=ws["name"].strip(),
				type=ws.get("type", "Private"),
				members=admins_first(ws_members),
				channels=channels,
				description=ws.get("description", ""),
				logo=ws.get("logo", ""),
			)
		)
	# A config that names no owner means the admins.
	# An empty list stays empty: a manager never becomes the owner by accident.
	owners = admins if config.get("owners") is None else [name.strip().lower() for name in config["owners"]]
	return Plan(admins=admins, people=people, workspaces=workspaces, owners=owners)


class _Report:
	KINDS = ("users", "workspaces", "workspace_members", "channels", "channel_members")

	def __init__(self) -> None:
		self.data = {kind: {"created": 0, "existing": 0, "left_out": 0} for kind in self.KINDS}
		self.data["extra"] = []

	def count(self, kind: str, created: bool) -> None:
		self.data[kind]["created" if created else "existing"] += 1


def apply(config: dict, dry_run: bool = False, allow_empty: bool = False, only_new: bool = False) -> dict:
	"""Create what is missing. Returns counts of created and existing records.

	With `only_new` the people list only opens new accounts and fills new channels.
	A person who was taken out of a channel in Raven is not put back.
	"""
	frappe.only_for("System Manager")
	plan = build_plan(config, allow_empty)
	report = _Report()

	new_people = set()
	for email, full_name in plan.people.items():
		if only_new and frappe.db.exists("Raven User", {"user": email}):
			report.count("users", False)
			continue
		new_people.add(email)
		report.count("users", _ensure_user(email, full_name, email in plan.admins, dry_run))
	if not dry_run:
		owner.ensure_owner(plan.owners)

	def left_out(kind: str, doctype: str, filters: dict) -> None:
		if frappe.db.exists(doctype, filters):
			report.count(kind, False)
		else:
			report.data[kind]["left_out"] += 1

	for ws in plan.workspaces:
		new_workspace = _ensure_workspace(ws, dry_run)
		report.count("workspaces", new_workspace)
		channels = [(ch, *_ensure_channel(ws.name, ch, dry_run)) for ch in ws.channels]
		joining = {email for ch, _id, new_channel in channels if new_channel for email in ch.members}
		for email in ws.members:
			if only_new and not (new_workspace or email in new_people or email in joining):
				left_out("workspace_members", "Raven Workspace Member", {"workspace": ws.name, "user": email})
				continue
			created = _ensure_workspace_member(ws.name, email, email in plan.admins, dry_run)
			report.count("workspace_members", created)
		for ch, channel_id, new_channel in channels:
			report.count("channels", new_channel)
			for email in ch.members:
				if only_new and not (new_channel or email in new_people):
					left_out("channel_members", "Raven Channel Member", {"channel_id": channel_id, "user_id": email})
					continue
				created = _ensure_channel_member(channel_id, email, email in plan.admins, dry_run)
				report.count("channel_members", created)
			report.data["extra"].extend(_extra_members(channel_id, ch.members))

	report.data["dry_run"] = dry_run
	if config.get("site") and not dry_run:
		report.data["site_setup"] = complete_site_setup(config["site"])
	return report.data


def complete_site_setup(site: dict) -> dict:
	"""Finish the first-run wizards of Frappe and Raven with the given values.

	Without this the first admin who opens the site meets two setup wizards,
	although the structure is already in place. Telemetry stays off.
	"""
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	result = {"frappe": "already-complete", "raven": "already-complete"}
	if not frappe.is_setup_complete():
		language = site.get("language", "tr")
		language_name = frappe.db.get_value("Language", language, "language_name") or "English"
		outcome = setup_complete(
			{
				"language": language_name,
				"lang": language_name,
				"country": site.get("country", "Türkiye"),
				"timezone": site.get("time_zone", "Europe/Istanbul"),
				"currency": site.get("currency", "TRY"),
				"enable_telemetry": 0,
			}
		)
		result["frappe"] = "completed" if outcome.get("status") == "ok" else "failed"

	if not frappe.db.get_single_value("Raven Settings", "setup_completed"):
		frappe.db.set_single_value("Raven Settings", "setup_completed", 1)
		frappe.cache.delete_key("bootinfo")
		result["raven"] = "completed"
	result["push"] = _quiet_push()
	return result


def _quiet_push() -> str:
	"""Raven asks Raven Cloud to push every message. Without an account each message logs an error.

	The other service stays silent until it is turned on. An account that is entered, or that
	Frappe Cloud brings with the server, is left alone.
	"""
	settings = frappe.get_single("Raven Settings")
	if (
		settings.push_notification_service != "Raven"
		or settings.push_notification_api_key
		or frappe.conf.get("raven_push_notification_server_url")
	):
		return "unchanged"
	settings.db_set("push_notification_service", "Frappe Cloud")
	frappe.clear_document_cache("Raven Settings", "Raven Settings")
	return "off"


def apply_file(path: str, dry_run: bool = False) -> dict:
	"""Read a JSON config from `path` and apply it.

	Usage: bench --site <site> execute cronbi_chat.setup.structure.apply_file --kwargs '{"path": "..."}'
	"""
	with open(path, encoding="utf-8") as handle:
		config = json.load(handle)
	return apply(config, dry_run=dry_run)


def _ensure_user(email: str, full_name: str, is_admin: bool, dry_run: bool) -> bool:
	roles = ["Raven User", "Raven Admin"] if is_admin else ["Raven User"]
	created = not frappe.db.exists("User", email)
	if dry_run:
		return created

	if created:
		first, _sep, last = full_name.partition(" ")
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": last,
				"enabled": 1,
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		)
		user.insert(ignore_permissions=True)
	else:
		user = frappe.get_doc("User", email)
		missing = [role for role in roles if role not in {row.role for row in user.roles}]
		if missing:
			user.add_roles(*missing)

	if not frappe.db.exists("Raven User", {"user": email}):
		frappe.get_doc(
			{"doctype": "Raven User", "user": email, "full_name": full_name, "enabled": 1}
		).insert(ignore_permissions=True)
	return created


def _ensure_workspace(ws: WorkspacePlan, dry_run: bool) -> bool:
	if frappe.db.exists("Raven Workspace", ws.name):
		# Raven shows a single letter without a picture. A picture that somebody chose stays.
		if ws.logo and not dry_run and not frappe.db.get_value("Raven Workspace", ws.name, "logo"):
			frappe.db.set_value("Raven Workspace", ws.name, "logo", ws.logo)
		return False
	if not dry_run:
		frappe.get_doc(
			{
				"doctype": "Raven Workspace",
				"workspace_name": ws.name,
				"type": ws.type,
				"description": ws.description,
				"logo": ws.logo,
				# Raven then hides its "new channel" button from everybody who is not an admin.
				"only_admins_can_create_channels": 1,
			}
		).insert(ignore_permissions=True)
	return True


def _ensure_workspace_member(workspace: str, email: str, is_admin: bool, dry_run: bool) -> bool:
	if frappe.db.exists("Raven Workspace Member", {"workspace": workspace, "user": email}):
		return False
	if not dry_run:
		frappe.get_doc(
			{
				"doctype": "Raven Workspace Member",
				"workspace": workspace,
				"user": email,
				"is_admin": 1 if is_admin else 0,
			}
		).insert(ignore_permissions=True)
	return True


def _ensure_channel(workspace: str, ch: ChannelPlan, dry_run: bool) -> tuple[str, bool]:
	existing = frappe.db.get_value(
		"Raven Channel", {"workspace": workspace, "channel_name": ch.name, "is_thread": 0}, "name"
	)
	if existing:
		return existing, False
	if dry_run:
		return f"{workspace}/{ch.name}", True

	channel = frappe.get_doc(
		{
			"doctype": "Raven Channel",
			"workspace": workspace,
			"channel_name": ch.name,
			"type": ch.type,
			"channel_description": ch.description,
		}
	)
	# Members come from the config. The session user must not join by itself.
	channel.flags.do_not_add_member = True
	channel.insert(ignore_permissions=True)
	return channel.name, True


def _ensure_channel_member(channel_id: str, email: str, is_admin: bool, dry_run: bool) -> bool:
	if frappe.db.exists("Raven Channel Member", {"channel_id": channel_id, "user_id": email}):
		return False
	if not dry_run:
		member = frappe.get_doc(
			{
				"doctype": "Raven Channel Member",
				"channel_id": channel_id,
				"user_id": email,
				"is_admin": 1 if is_admin else 0,
			}
		)
		# Setup must not fill a new channel with "X joined" lines.
		member.flags.ignore_system_message = True
		member.insert(ignore_permissions=True)
	return True


def _extra_members(channel_id: str, planned: list[str]) -> list[dict]:
	if not frappe.db.exists("Raven Channel", channel_id):
		return []
	current = frappe.get_all("Raven Channel Member", {"channel_id": channel_id}, pluck="user_id")
	return [{"channel": channel_id, "user": user} for user in current if user not in planned]
