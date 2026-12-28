"""Brings the committed channel structure to a site on every `bench migrate`.

Two sources, on purpose:

- The structure (workspaces, channels and group names) is in this repository:
  `data/structure.json`. It reaches production with the code.
- The people (names and e-mail addresses) are in `data/people.json`. The
  project owner decided on 23 December 2026 to keep this list in the
  repository. A site can use its own list instead: `cronbi_chat_people` (a
  list) or `cronbi_chat_people_file` (the path of a JSON file with a `people`
  list). No password, phone number or key ever belongs in these lists.

People are managed in Raven. The list only opens new accounts and fills new
channels: a person who was taken out of a channel in Raven stays out. Nothing
is deleted and nobody gets a password or an e-mail. The first teams (see
`cronbi_chat.teams`) are made from groups of this list, once. A row with `former_email`
moves that account to the new address. Without a people list only the workspaces
and channels are created. A broken people list changes nothing and never stops a
migration.

Site settings:
  cronbi_chat_apply_structure  0 turns this off for the site
  cronbi_chat_people           [{"email", "full_name", "groups": [...]}, ...]
  cronbi_chat_people_file      "/path/to/people.json"
  cronbi_chat_use_committed_people  0 makes the site ignore data/people.json
"""

from __future__ import annotations

import json
import os

import frappe

from cronbi_chat import teams
from cronbi_chat.setup import structure as structure_setup

STRUCTURE_PATH = os.path.join(os.path.dirname(__file__), "data", "structure.json")
PEOPLE_PATH = os.path.join(os.path.dirname(__file__), "data", "people.json")
FIRST_TEAMS = "cronbi_chat_first_teams"
COUNTED = ("users", "workspaces", "workspace_members", "channels", "channel_members")


def apply_on_migrate() -> dict:
	"""`after_migrate` hook."""
	if _is_off(frappe.conf.get("cronbi_chat_apply_structure", 1)):
		return {"status": "off"}
	try:
		result = apply(committed_structure(), people_for_site())
	except Exception:
		# A fault here must not fail a deployment. The error log has the details.
		frappe.log_error(title="Cronbi Chat: the channel structure could not be applied")
		result = {"status": "error"}
	print(f"Cronbi Chat channel structure: {_summary(result)}")
	return result


def apply(structure: dict, people: list | None) -> dict:
	"""Apply a structure with an optional people list. Returns counts, never names."""
	people = people or []
	config = _as_config(structure, people)
	problems = structure_problems(structure) + (
		structure_setup.validate_config(config, allow_empty=True) if isinstance(structure, dict) else []
	)
	if problems:
		return {"status": "invalid", "problems": len(problems)}

	frappe.db.savepoint("cronbi_chat_structure")
	try:
		_move_accounts(config["people"])
		report = structure_setup.apply(config, allow_empty=True, only_new=True)
	except Exception:
		frappe.db.rollback(save_point="cronbi_chat_structure")
		raise
	frappe.db.savepoint("cronbi_chat_teams")
	try:
		make_first_teams(structure.get("teams") or [], config["people"])
	except Exception:
		# The channels stay. The error log has the details.
		frappe.db.rollback(save_point="cronbi_chat_teams")
		frappe.log_error(title="Cronbi Chat: the first teams could not be made")
	return {"status": "applied", "people": len(people), **{kind: report[kind] for kind in COUNTED}}


def _move_accounts(people: list[dict]) -> None:
	"""Give an account its new address. Password, channels and conversations go with it.

	Without this a changed address in the list would open a second, empty account.
	An address that already has an account is left alone: two accounts never become one.
	"""
	for row in people:
		old, new = row.get("former_email"), row["email"].strip().lower()
		if old and frappe.db.exists("User", old) and not frappe.db.exists("User", new):
			frappe.rename_doc("User", old, new, force=True, show_alert=False)


def make_first_teams(rows: list[dict], people: list[dict]) -> None:
	"""A team is made once, from the people of a group. After that a manager changes it on the site.

	A team that was deleted there does not come back.
	"""
	done = set(json.loads(frappe.db.get_default(FIRST_TEAMS) or "[]"))
	for row in rows:
		members = [
			email
			for email in (person["email"].strip().lower() for person in people if row["group"] in (person.get("groups") or []))
			if frappe.db.exists("Raven User", email)
		]
		if row["name"] in done or not members:
			continue
		done.add(row["name"])
		if {teams.fold(name) for name in (row["name"], *(row.get("aliases") or []))} & set(teams.names()):
			continue
		frappe.get_doc(
			{
				"doctype": teams.TEAM,
				"team_name": row["name"],
				"aliases": ", ".join(row.get("aliases") or []),
				"members": [{"user": email} for email in members],
			}
		).insert(ignore_permissions=True)
	frappe.db.set_default(FIRST_TEAMS, json.dumps(sorted(done)))


def check() -> list[str]:
	"""Problems of the committed structure and the site's people list, for an operator.

	Usage: bench --site <site> execute cronbi_chat.setup.migrate.check
	The answer can hold e-mail addresses. It is shown, not stored.
	"""
	frappe.only_for("System Manager")
	structure = committed_structure()
	problems = structure_problems(structure)
	if not problems:
		config = _as_config(structure, people_for_site() or [])
		problems = structure_setup.validate_config(config, allow_empty=True)
	return problems


def committed_structure() -> dict:
	with open(STRUCTURE_PATH, encoding="utf-8") as handle:
		return json.load(handle)


def committed_people() -> list:
	if not os.path.exists(PEOPLE_PATH):
		return []
	with open(PEOPLE_PATH, encoding="utf-8") as handle:
		return json.load(handle).get("people") or []


def people_for_site() -> list | None:
	"""The site's own list if it has one, else the committed list."""
	own = people_from_site_config()
	if own:
		return own
	if _is_off(frappe.conf.get("cronbi_chat_use_committed_people", 1)):
		return None
	return committed_people() or None


def present_address(former: str) -> str | None:
	"""The address a person of the list has now, or None.

	A panel can go on sending the old one after `_move_accounts`. It counts only while exactly
	one row names it and nobody on the list has it now: two people never share an account.
	"""
	try:
		rows = [row for row in people_for_site() or [] if isinstance(row, dict)]
	except (OSError, TypeError, ValueError):
		return None

	def address(row: dict, field: str) -> str:
		return str(row.get(field) or "").strip().lower()

	former = former.strip().lower()
	if any(address(row, "email") == former for row in rows):
		return None
	found = [address(row, "email") for row in rows if address(row, "former_email") == former]
	return found[0] if len(found) == 1 else None


def _is_off(value) -> bool:
	return str(value) in ("0", "False", "false")


def people_from_site_config() -> list | None:
	people = frappe.conf.get("cronbi_chat_people")
	if people:
		return people
	path = frappe.conf.get("cronbi_chat_people_file")
	if path:
		with open(path, encoding="utf-8") as handle:
			data = json.load(handle)
		return data.get("people") if isinstance(data, dict) else data
	return None


def structure_problems(structure) -> list[str]:
	"""Shape problems of a structure, before any person is looked at."""
	if not isinstance(structure, dict) or not isinstance(structure.get("workspaces"), list):
		return ["The structure needs a `workspaces` list."]
	problems: list[str] = []
	groups = structure.get("groups") or {}
	if "people" in structure or "admins" in structure:
		problems.append("People do not belong in the structure file.")
	for workspace in structure["workspaces"]:
		if not isinstance(workspace, dict) or not str(workspace.get("name") or "").strip():
			problems.append("A workspace has no name.")
			continue
		if workspace.get("type", "Private") not in structure_setup.WORKSPACE_TYPES:
			problems.append(f"Unknown workspace type: {workspace.get('type')}")
		for channel in workspace.get("channels") or []:
			if not str(channel.get("name") or "").strip():
				problems.append(f"A channel in {workspace['name']} has no name.")
			if channel.get("type", "Private") not in structure_setup.CHANNEL_TYPES:
				problems.append(f"Unknown channel type: {channel.get('type')}")
			for group in channel.get("members") or []:
				if groups and group not in groups and group != structure_setup.EVERYONE:
					problems.append(f"Unknown group in a channel: {group}")
	for team in structure.get("teams") or []:
		names = [str(name or "") for name in (team.get("name"), *(team.get("aliases") or []))]
		if not all(map(teams.NAME.fullmatch, names)) or (groups and team.get("group") not in groups):
			problems.append(f"A team has a wrong name or an unknown group: {team.get('name')}")
	return problems


def _as_config(structure, people: list) -> dict:
	if not isinstance(structure, dict):
		return {}
	admin_group = structure.get("admin_group")
	manager_group = structure.get("manager_group")
	rows = [row for row in people if isinstance(row, dict)]
	groups = set(structure.get("groups") or [])
	if not groups:
		for workspace in structure.get("workspaces") or []:
			for channel in workspace.get("channels") or []:
				groups.update(channel.get("members") or [])
		groups.update([admin_group, manager_group])

	def in_group(group: str | None) -> list[str]:
		return [str(row.get("email") or "") for row in rows if group and group in (row.get("groups") or [])]

	return {
		"groups": sorted(group for group in groups if group and group != structure_setup.EVERYONE),
		# The owner first: Raven makes the first member of a channel its admin.
		"admins": in_group(admin_group) + [email for email in in_group(manager_group) if email not in in_group(admin_group)],
		"owners": in_group(admin_group),
		"people": rows,
		"workspaces": structure.get("workspaces") or [],
	}


def closed_panels() -> list[str]:
	"""Sources with sign-on switched on but no channel: nobody can enter from their panels.

	A site that still had the older list of people is in this state after the upgrade.
	"""
	return [
		key
		for key in frappe.get_all("Cronbi Chat Source", {"sso_enabled": 1}, pluck="name", order_by="name")
		if not frappe.db.exists("Cronbi Chat SSO Channel", {"parent": key, "parenttype": "Cronbi Chat Source"})
	]


def warn_about_closed_panels() -> None:
	"""`after_migrate` hook."""
	for key in closed_panels():
		print(f"cronbi_chat: nobody can enter from the panel of {key}. Fill in its Sign-On Channels.")


def _summary(result: dict) -> str:
	if result.get("status") != "applied":
		extra = f", {result['problems']} problems" if "problems" in result else ""
		return f"{result.get('status')}{extra}"
	created = ", ".join(f"{kind} +{result[kind]['created']}" for kind in COUNTED)
	return f"applied for {result['people']} people ({created})"
