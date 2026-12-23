"""Brings the committed channel structure to a site on every `bench migrate`.

Two sources, on purpose:

- The structure (workspaces, channels and group names) is in this repository:
  `data/structure.json`. It reaches production with the code.
- The people (names and e-mail addresses) are never in the repository. They
  come from the site's own private setting: `cronbi_chat_people` (a list) or
  `cronbi_chat_people_file` (the path of a JSON file with a `people` list).

Each run only adds what is missing. Nothing is deleted and nobody gets a
password or an e-mail. Without a people list only the workspaces and channels
are created. A broken people list changes nothing and never stops a migration.

Site settings:
  cronbi_chat_apply_structure  0 turns this off for the site
  cronbi_chat_people           [{"email", "full_name", "groups": [...]}, ...]
  cronbi_chat_people_file      "/path/to/people.json"
"""

from __future__ import annotations

import json
import os

import frappe

from cronbi_chat.setup import structure as structure_setup

STRUCTURE_PATH = os.path.join(os.path.dirname(__file__), "data", "structure.json")
COUNTED = ("users", "workspaces", "workspace_members", "channels", "channel_members")


def apply_on_migrate() -> dict:
	"""`after_migrate` hook."""
	if str(frappe.conf.get("cronbi_chat_apply_structure", 1)) in ("0", "False", "false"):
		return {"status": "off"}
	try:
		result = apply(committed_structure(), people_from_site_config())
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
		report = structure_setup.apply(config, allow_empty=True)
	except Exception:
		frappe.db.rollback(save_point="cronbi_chat_structure")
		raise
	return {"status": "applied", "people": len(people), **{kind: report[kind] for kind in COUNTED}}


def check() -> list[str]:
	"""Problems of the committed structure and the site's people list, for an operator.

	Usage: bench --site <site> execute cronbi_chat.setup.migrate.check
	The answer can hold e-mail addresses. It is shown, not stored.
	"""
	frappe.only_for("System Manager")
	structure = committed_structure()
	problems = structure_problems(structure)
	if not problems:
		config = _as_config(structure, people_from_site_config() or [])
		problems = structure_setup.validate_config(config, allow_empty=True)
	return problems


def committed_structure() -> dict:
	with open(STRUCTURE_PATH, encoding="utf-8") as handle:
		return json.load(handle)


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
	return problems


def _as_config(structure, people: list) -> dict:
	if not isinstance(structure, dict):
		return {}
	admin_group = structure.get("admin_group")
	rows = [row for row in people if isinstance(row, dict)]
	groups = set(structure.get("groups") or [])
	if not groups:
		for workspace in structure.get("workspaces") or []:
			for channel in workspace.get("channels") or []:
				groups.update(channel.get("members") or [])
		groups.add(admin_group)
	return {
		"groups": sorted(group for group in groups if group and group != structure_setup.EVERYONE),
		"admins": [
			str(row.get("email") or "") for row in rows if admin_group and admin_group in (row.get("groups") or [])
		],
		"people": rows,
		"workspaces": structure.get("workspaces") or [],
	}


def _summary(result: dict) -> str:
	if result.get("status") != "applied":
		extra = f", {result['problems']} problems" if "problems" in result else ""
		return f"{result.get('status')}{extra}"
	created = ", ".join(f"{kind} +{result[kind]['created']}" for kind in COUNTED)
	return f"applied for {result['people']} people ({created})"
