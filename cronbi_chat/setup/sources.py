"""Idempotent setup of CRM sources from a config.

A source is one CRM site that may post ticket events to this chat site.
Adding a site is a new entry in the config, no code. An existing source keeps
its signing key: this module never overwrites and never returns a key.

An existing source is never changed, except for routes of new projects. If the
config says something else than the stored record, the difference is listed
under `differs` and an admin decides in the form.
"""

from __future__ import annotations

import json
import secrets

import frappe
from frappe import _

from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import normalise_origin
from cronbi_chat.setup.structure import channel_slug


def apply(config: dict) -> dict:
	frappe.only_for("System Manager")
	report: dict = {"created": [], "existing": [], "routes_added": 0, "differs": []}

	for row in config.get("sources") or []:
		routes = [_resolve_route(route) for route in row.get("routes") or []]
		sso = _resolve_sso(row.get("sso"))
		_ensure_bot(row["bot"])

		if frappe.db.exists("Cronbi Chat Source", row["source_key"]):
			source = frappe.get_doc("Cronbi Chat Source", row["source_key"])
			stored = {existing.project: existing.channel for existing in source.routes}
			added = [route for route in routes if route["project"] not in stored]
			if added:
				source.extend("routes", added)
				source.save(ignore_permissions=True)
			report["existing"].append(source.name)
			report["routes_added"] += len(added)
			report["differs"].extend(_differences(source, row, routes, stored))
			if sso and _sso_differs(source, sso):
				report["differs"].append({"source": source.name, "field": "sso"})
			continue

		frappe.get_doc(
			{
				"doctype": "Cronbi Chat Source",
				"source_key": row["source_key"],
				"title": row.get("title") or row["source_key"],
				"enabled": 1,
				"base_url": row["base_url"],
				"signing_key": row.get("signing_key") or secrets.token_urlsafe(48),
				"bot": row["bot"],
				"routes": routes,
				**sso,
			}
		).insert(ignore_permissions=True)
		report["created"].append(row["source_key"])
		report["routes_added"] += len(routes)
	return report


def _resolve_sso(block: dict | None) -> dict:
	"""Turn the `sso` part of the config into field values."""
	if not block:
		return {}
	if "users" in block:
		frappe.throw(_("Sign-on people are managed in Raven. Write `channels` instead of `users`."))
	channels = list(dict.fromkeys(_channel_name(row) for row in block.get("channels") or []))
	return {
		"sso_enabled": 1 if block.get("enabled") else 0,
		"allowed_origins": "\n".join(block.get("allowed_origins") or []),
		"sso_channels": [{"channel": channel} for channel in channels],
	}


def _sso_differs(source, sso: dict) -> bool:
	wanted_origins = [normalise_origin(line) for line in sso["allowed_origins"].splitlines() if line.strip()]
	return (
		int(source.sso_enabled or 0) != sso["sso_enabled"]
		or sorted(source.origins()) != sorted(wanted_origins)
		or sorted(row.channel for row in source.sso_channels) != sorted(row["channel"] for row in sso["sso_channels"])
	)


def _differences(source, row: dict, routes: list[dict], stored: dict) -> list[dict]:
	found = []
	if row["base_url"].strip().rstrip("/") != source.base_url:
		found.append({"source": source.name, "field": "base_url"})
	if row["bot"] != source.bot:
		found.append({"source": source.name, "field": "bot"})
	for route in routes:
		if route["project"] in stored and stored[route["project"]] != route["channel"]:
			found.append({"source": source.name, "field": f"route:{route['project']}"})
	return found


def apply_file(path: str) -> dict:
	"""Usage: bench --site <site> execute cronbi_chat.setup.sources.apply_file --kwargs '{"path": "..."}'"""
	with open(path, encoding="utf-8") as handle:
		return apply(json.load(handle))


def _resolve_route(route: dict) -> dict:
	return {"project": route["project"].strip(), "channel": _channel_name(route)}


def _channel_name(row: dict) -> str:
	slug = channel_slug(row["channel"])
	channel = frappe.db.get_value(
		"Raven Channel", {"workspace": row["workspace"], "channel_name": slug, "is_thread": 0}, "name"
	)
	if not channel:
		frappe.throw(_("Channel {0} was not found in workspace {1}").format(slug, row["workspace"]))
	return channel


def _ensure_bot(bot_name: str) -> None:
	if not frappe.db.exists("Raven Bot", bot_name):
		frappe.get_doc({"doctype": "Raven Bot", "bot_name": bot_name}).insert(ignore_permissions=True)
