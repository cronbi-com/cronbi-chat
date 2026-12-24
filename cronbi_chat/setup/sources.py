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
import os
import secrets
import stat

import frappe
from frappe import _

from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import normalise_origin
from cronbi_chat.setup.structure import channel_slug

KNOWN_SOURCES = os.path.join(os.path.dirname(__file__), "data", "sources.json")


def _known() -> dict:
	with open(KNOWN_SOURCES, encoding="utf-8") as handle:
		return json.load(handle)


def known_names() -> list[str]:
	return list(_known()["sources"])


def prepare(folder: str, names: list[str] | None = None) -> dict:
	"""Create the sources of the known panels, each with a new random key.

	Usage: bench --site <site> execute cronbi_chat.setup.sources.prepare --kwargs '{"folder": "/home/frappe/anahtar"}'

	Without `names` the three live panels are prepared. Run it as often as you
	like: a source that is already there keeps its key and its settings.

	The key of a new source is written to `<folder>/<source>.txt`, together with
	the other values the CRM site asks for. Only the owner of the file can read
	it. The key is not printed, not logged and not returned.
	"""
	frappe.only_for("System Manager")
	known = _known()
	names = list(dict.fromkeys(names or known["live"]))
	unknown = [name for name in names if name not in known["sources"]]
	if unknown:
		frappe.throw(_("Unknown source: {0}").format(", ".join(unknown)))

	folder = _private_folder(folder)
	new = [name for name in names if not frappe.db.exists("Cronbi Chat Source", name)]
	taken = [name for name in new if os.path.lexists(_key_file(folder, name))]
	if taken:
		frappe.throw(_("A key file is already there, but its source is not. Delete the file first: {0}").format(", ".join(taken)))

	rows = [_known_row(name, known["sources"][name], known["bot"]) for name in names]
	for row in rows:
		if row["source_key"] in new:
			row["signing_key"] = secrets.token_urlsafe(48)
	written: list[str] = []
	frappe.db.savepoint("cronbi_chat_sources")
	try:
		for row in rows:
			if "signing_key" in row:
				_write_key_file(_key_file(folder, row["source_key"]), row, written)
		report = apply({"sources": rows})
	except BaseException:
		# A source without its key file would count as "already there" on the next run.
		frappe.db.rollback(save_point="cronbi_chat_sources")
		for path in written:
			os.unlink(path)
		raise
	return {**report, "key_files": written}


def _known_row(name: str, entry: dict, bot: str) -> dict:
	return {
		"source_key": name,
		"title": entry["title"],
		"base_url": entry["base_url"],
		"bot": bot,
		"product_search": entry.get("product_search"),
		"routes": [
			{"project": project, "workspace": workspace, "channel": channel}
			for project, (workspace, channel) in entry["routes"].items()
		],
		"sso": {
			"enabled": 1,
			"allowed_origins": entry["origins"],
			"shared": entry.get("shared"),
			"channels": [{"workspace": workspace, "channel": channel} for workspace, channel in entry["channels"]],
		},
	}


def _private_folder(folder: str) -> str:
	"""A folder outside the bench that only its owner can open. It is made if it is missing."""
	if not os.path.isabs(folder or ""):
		frappe.throw(_("Give the full path of the folder for the key files"))
	path = os.path.realpath(folder)
	bench = os.path.realpath(frappe.utils.get_bench_path())
	# Files under `sites` can be served to a browser and end up in a backup.
	if os.path.commonpath([path, bench]) == bench or os.path.commonpath(
		[path, os.path.realpath(frappe.get_site_path())]
	) == os.path.realpath(frappe.get_site_path()):
		frappe.throw(_("The folder for the key files must be outside the bench"))
	os.makedirs(path, mode=0o700, exist_ok=True)
	info = os.stat(path)
	if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
		frappe.throw(_("Other people can open the folder for the key files. Run: chmod 700 {0}").format(path))
	return path


def _key_file(folder: str, name: str) -> str:
	return os.path.join(folder, f"{name}.txt")


def _write_key_file(path: str, row: dict, written: list[str]) -> None:
	# The labels are the ones of the record "SP Sohbet Ayarlari" on the CRM site.
	lines = [
		f"Sohbet sitesinin adresi: {frappe.utils.get_url()}",
		f"Bu sitenin sohbetteki kaynak adı: {row['source_key']}",
		"Panelin adresleri:",
		*row["sso"]["allowed_origins"],
		f"İmza anahtarı: {row['signing_key']}",
	]
	handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
	written.append(path)
	with os.fdopen(handle, "w", encoding="utf-8") as file:
		file.write("\n".join(lines) + "\n")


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
				"product_search_enabled": int(bool(row.get("product_search"))),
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
		"sso_channels": [{"channel": channel, "shared": int(bool(block.get("shared")))} for channel in channels],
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
	if row.get("product_search") is not None and bool(row["product_search"]) != bool(source.product_search_enabled):
		found.append({"source": source.name, "field": "product_search_enabled"})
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
