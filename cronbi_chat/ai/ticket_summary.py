"""Summary of one support ticket's messages in the helpdesk channel.

The summary is a draft for a person to read. Nothing is posted and nothing is
changed. The caller sees the scope, the mode, where the text came from, and
whether the output is live AI or a sample.
"""

from __future__ import annotations

import frappe
from frappe import _

from cronbi_chat.ai import interface

MAX_MESSAGES = 60
EXCERPT_CHARS = 200


@frappe.whitelist(methods=["POST"])
def summarize_ticket(message: str) -> dict:
	"""HTTP entry point: POST /api/method/cronbi_chat.ai.ticket_summary.summarize_ticket"""
	return summarize(message)


def summarize(root_message: str) -> dict:
	root = frappe.get_doc("Raven Message", root_message)
	# Raven decides who may read the channel. The check runs before anything
	# about the ticket is revealed.
	root.check_permission("read")

	thread = frappe.db.get_value(
		"Cronbi Chat Ticket Thread",
		{"root_message": root.name},
		["source", "project", "ticket_code", "channel"],
		as_dict=True,
	)
	if not thread:
		frappe.throw(_("This message is not the first message of a support ticket"))

	replies = frappe.get_all(
		"Raven Message",
		{"channel_id": root.name, "message_type": "Text"},
		["name", "content", "creation", "owner", "is_bot_message", "bot"],
		order_by="creation asc",
		limit=MAX_MESSAGES,
	)
	rows = [
		frappe._dict(
			name=root.name,
			content=root.content,
			creation=root.creation,
			owner=root.owner,
			is_bot_message=root.is_bot_message,
			bot=root.bot,
		),
		*replies,
	]
	sources = [
		{
			"message": row.name,
			"time": str(row.creation),
			"author": (row.bot if row.is_bot_message else row.owner) or "",
			"excerpt": " ".join((row.content or "").split())[:EXCERPT_CHARS],
		}
		for row in rows
	]

	transcript = "\n".join(f"[{s['time']}] {s['author']}: {s['excerpt']}" for s in sources)
	response = interface.get_provider().complete(
		interface.AIRequest(
			quality="hizli",
			purpose="ticket-summary",
			messages=[
				{
					"role": "system",
					"content": (
						"Summarise this support ticket for the support team in the language of the "
						"messages. Use only what the messages say. Say what the customer wants, what "
						"was done and what is still open."
					),
				},
				{"role": "user", "content": transcript},
			],
		)
	)
	return {
		"summary": response.text,
		# `uretim` is `kural` or `model`. `uretim_nedeni` says why the rules answered, if a model was meant to.
		**interface.production_label(response),
		# The label is shown as it is, in the language of the person who asked.
		"label": _(interface.output_label(response)),
		"provider": response.provider,
		"model": response.model,
		"key_label": response.key_label,
		"mode": "draft",
		"scope": {
			"source": thread.source,
			"project": thread.project,
			"ticket_code": thread.ticket_code,
			"channel": thread.channel,
		},
		"sources": sources,
	}
