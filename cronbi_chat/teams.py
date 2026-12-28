"""One name after @ calls a whole team: "@devs" instead of four mentions.

Raven 3.3.0 mentions a person or a channel, never a group. So this app adds the team's people
to the message's own mention rows. From there Raven treats each of them as mentioned: the list
of notifications, the phone, the browser, a muted channel and a thread.

- A person is called only where the person is in the channel. A team opens no channel.
- The server reads the text. The name works from every client, typed by hand or picked.
- The name is marked as `<span data-type="teamMention" data-id="devs">@devs</span>`. Raven draws
  an unknown span as it is, and its editor turns it back into plain text.
"""

from __future__ import annotations

import re

import frappe
from bs4 import BeautifulSoup, NavigableString

TEAM = "Cronbi Chat Team"
TEAM_MEMBER = "Cronbi Chat Team Member"
MARK = "teamMention"
MAX_NAME_CHARS = 40
NAME = re.compile(r"\w+(?:-\w+)*")
# An address (a@dev), a site (@dev.com), a package (@dev/x) and a longer word are no team.
CALL = re.compile(r"(?<![\w@＠/.])[@＠](\w+(?:-\w+)*)(?!\w|[-./@＠]\w)")
NO_CALL_IN = ("a", "code", "pre")
# Their text belongs to a visitor, a customer or Raven itself.
SILENT_TYPES = ("System", "Contact", "Location")


def fold(name: str) -> str:
	"""A capital letter and the two Turkish letters i make no difference."""
	return name.replace("İ", "i").lower().replace("ı", "i")


def split_names(value: str | None) -> list[str]:
	return [name for name in (part.lstrip("@＠") for part in re.split(r"[\s,;]+", value or "")) if name]


def names(without: str | None = None) -> dict[str, str]:
	"""Every name and other name in use, and its team."""
	found = {}
	for row in frappe.get_all(TEAM, fields=["name", "aliases"]):
		if row.name != without:
			found |= {fold(name): row.name for name in [row.name, *split_names(row.aliases)]}
	return found


def members_of(teams) -> dict[str, set[str]]:
	found = {team: set() for team in teams}
	rows = found and frappe.get_all(
		TEAM_MEMBER, {"parent": ["in", list(found)], "parenttype": TEAM}, ["parent", "user"]
	)
	for row in rows or []:
		found[row.parent].add(row.user)
	return found


def mark(doc, method=None) -> None:
	"""`before_validate` of a message. A fault here never stops the message and never takes a notification away."""
	if doc.message_type in SILENT_TYPES or doc.is_bot_message:
		return
	try:
		_call_teams(doc)
	except (frappe.QueryDeadlockError, frappe.QueryTimeoutError):
		# The database has undone the work so far. Frappe answers this one.
		raise
	except Exception:
		frappe.logger("cronbi_chat").exception("the teams of a message could not be read")
		if before := None if doc.is_new() else doc.get_doc_before_save():
			earlier = {row.user: row for row in before.mentions}
			_add_rows(doc, set(earlier) - _persons_in(before.text or ""), earlier)


def bring_into_thread(doc, method=None) -> None:
	"""`on_update` of a message. Raven does this for a new message only, and lists nothing for the others."""
	if doc.flags.called_by_edit and frappe.get_cached_value("Raven Channel", doc.channel_id, "is_thread"):
		doc.add_mentioned_users_to_thread()


def _call_teams(doc) -> None:
	"""Raven has just read the personal mentions of the text into `doc.mentions`."""
	before = None if doc.is_new() else doc.get_doc_before_save()
	text, old_text = doc.text or "", (before.text if before else None) or ""
	marks = _marks_in(old_text)
	# A mark keeps its team, also after the team or the name is gone. Without it a visitor would read the name.
	known = marks | names() if may_call(text) or may_call(old_text) else {}
	soup, old = _plain(text), _plain(old_text)
	called, called_before = _teams_in(soup, known), _teams_in(old, known)
	marked_before = set(marks.values())

	members = members_of(called)
	reached = {}
	if called - called_before:
		here = _people_of(doc.channel_id) - {doc.owner}
		reached = {team: members[team] & here for team in called - called_before}
	marked = {team for team in called if reached.get(team)} | (called & marked_before)
	if marked or _marks_in(text):
		_draw(soup, known, marked)
		doc.text = str(soup)

	earlier = {row.user: row for row in before.mentions} if before else {}
	# An edit calls nobody again and lets nobody down whose team is still in the text.
	keep = {user for team in called & marked_before for user in members[team]} & set(earlier)
	if not called_before - called:
		keep |= set(earlier) - _persons_in(old_text)
	doc.flags.called_by_edit = bool(before and any(reached.values()))
	_add_rows(doc, keep.union(*reached.values()), earlier)


def _add_rows(doc, users: set[str], earlier: dict) -> None:
	"""The same row and the same live event that Raven makes for a personal mention."""
	for user in sorted(users - {row.user for row in doc.mentions}):
		row = {"user": user, "is_read": 0, "modified": doc.modified, "modified_by": doc.modified_by}
		if old := earlier.get(user):
			row |= {field: old.get(field) for field in ("name", "is_read", "owner", "creation")}
		doc.append("mentions", row)
		if not old:
			frappe.publish_realtime(
				"raven_mention",
				{"channel_id": doc.channel_id, "user_id": user, "message_id": doc.name},
				user=user,
				after_commit=True,
			)


def _people_of(channel: str) -> set[str]:
	"""Open accounts in the channel. A thread is read by the people of its channel, so they count too."""
	from raven.utils import get_channel_members

	people = set(get_channel_members(channel))
	if frappe.get_cached_value("Raven Channel", channel, "is_thread"):
		# A thread has the name of the message it was opened on.
		parent = frappe.db.get_value("Raven Message", channel, "channel_id")
		if parent:
			people |= set(get_channel_members(parent))
	return people


def may_call(text: str | None) -> bool:
	text = text or ""
	return "@" in text or "＠" in text


def _plain(text: str) -> BeautifulSoup:
	"""The text without marks. A mark is the server's own, so what a client sends as one is only text."""
	soup = BeautifulSoup(text, "html.parser")
	for span in soup.find_all("span", attrs={"data-type": MARK}):
		span.replace_with(span.get_text())
	soup.smooth()
	return soup


def _marks_in(text: str) -> dict[str, str]:
	"""Every marked name of the text, and its team."""
	if MARK not in text:
		return {}
	spans = BeautifulSoup(text, "html.parser").find_all("span", attrs={"data-type": MARK})
	return {fold(span.get_text().lstrip("@＠")): span.get("data-id") for span in spans}


def _persons_in(text: str) -> set[str]:
	spans = BeautifulSoup(text, "html.parser").find_all("span", attrs={"data-type": "userMention"})
	return {span.get("data-id") for span in spans}


def _texts(soup) -> list:
	return [
		node
		for node in soup.find_all(string=True)
		if type(node) is NavigableString
		and not any(parent.name in NO_CALL_IN or parent.get("data-type") for parent in node.parents)
	]


def _teams_in(soup, known: dict[str, str]) -> set[str]:
	if not known:
		return set()
	called = (known.get(fold(call[1])) for node in _texts(soup) for call in CALL.finditer(node))
	return {team for team in called if team}


def _draw(soup, known: dict[str, str], marked: set[str]) -> None:
	for node in _texts(soup):
		parts, end = [], 0
		for call in CALL.finditer(node):
			team = known.get(fold(call[1]))
			if team not in marked:
				continue
			span = soup.new_tag("span", attrs={"data-type": MARK, "data-id": team})
			span.string = call[0]
			parts += [NavigableString(node[end : call.start()]), span]
			end = call.end()
		if parts:
			node.replace_with(*parts, NavigableString(node[end:]))


@frappe.whitelist(methods=["POST"])
def of_channel(channel: str | None = None) -> dict:
	"""POST /api/method/cronbi_chat.teams.of_channel

	The teams a message in this channel can call, and the person's own teams. Only people of the
	channel are named. Without a channel, or without access to it, there is no team to name.
	`me` says that a call in this channel reaches the person. A public channel can be read without joining it.
	"""
	user = frappe.session.user
	if user == "Guest":
		raise frappe.PermissionError
	members = members_of(frappe.get_all(TEAM, pluck="name", order_by="name"))
	mine = [team for team, people in members.items() if user in people]
	here = set()
	if channel and frappe.db.exists("Raven Channel", channel) and frappe.has_permission("Raven Channel", "read", channel):
		here = _people_of(channel)
	full_names = dict(
		frappe.get_all("Raven User", {"name": ["in", list(here) or [""]]}, ["name", "full_name"], as_list=True)
	)
	aliases = dict(frappe.get_all(TEAM, fields=["name", "aliases"], as_list=True))
	return {
		"teams": [
			{
				"name": team,
				"aliases": split_names(aliases[team]),
				"people": sorted(full_names[person] for person in people & set(full_names)),
				"me": user in people & set(full_names),
			}
			for team, people in members.items()
			if people & set(full_names)
		],
		"mine": mine,
	}


def forget_person(doc, method=None) -> None:
	"""`after_delete` of a chat profile. A team with a missing person could not be saved again."""
	frappe.db.delete(TEAM_MEMBER, {"user": doc.name})
