"""Creates the live support records of the public websites. They start turned off.

The CRM channel of the website is chosen when it is there. An administrator checks
the channel and turns the site on. A record that exists is never changed, so the command is safe to repeat.

Usage: bench --site <site> execute cronbi_chat.setup.live_sites.apply
"""

from __future__ import annotations

import frappe

from cronbi_chat.setup.sources import _ensure_bot

BOT = "Canlı Destek"
WEBSITES = {"segika": "Segika", "istoc": "iSTOÇ", "thoptan": "Thoptan"}
# The people of a website already work in its CRM channel, so visitors land there.
CHANNELS = {
	"segika": "helpdesk-segika-crm",
	"istoc": "helpdesk-thoptan-istoc-crm",
	"thoptan": "helpdesk-thoptan-istoc-crm",
}

# Weekdays 09:00 to 17:00, Saturday 09:00 to 13:00, Sunday closed. Decided on 25 December 2026.
HOURS = {
	"open_days": "Monday to Saturday",
	"opens_at": "09:00:00",
	"closes_at": "17:00:00",
	"saturday_opens_at": "09:00:00",
	"saturday_closes_at": "13:00:00",
}


def apply() -> dict:
	created = []
	for site_key, title in WEBSITES.items():
		if frappe.db.exists("Cronbi Chat Live Site", site_key):
			continue
		_ensure_bot(BOT)
		frappe.get_doc(
			{
				"doctype": "Cronbi Chat Live Site",
				"site_key": site_key,
				"title": title,
				"enabled": 0,
				"channel": _crm_channel(site_key),
				"bot": BOT,
				"allowed_origins": f"https://{site_key}.com\nhttps://www.{site_key}.com",
				"welcome_text": "Merhaba. Sorunuzu yazın, ekibimiz size buradan yanıt verir.",
				"outside_hours_text": "Şu anda çalışma saatleri dışındayız. Mesajınızı yazın, açılınca yanıt veririz.",
				**HOURS,
				"privacy_url": f"https://{site_key}.com/gizlilik",
				"welcome_text_en": "Hello. Write your question and our team will answer you here.",
				"outside_hours_text_en": "We are closed right now. Leave your message and we will answer when we open.",
			}
		).insert(ignore_permissions=True)
		created.append(site_key)
	return {"created": created}


def _crm_channel(site_key: str) -> str | None:
	"""Only a private channel in use may receive visitors, so any other one is left out."""
	return frappe.db.exists(
		"Raven Channel", {"name": CHANNELS[site_key], "type": "Private", "is_archived": 0}
	)


def apply_on_migrate() -> None:
	"""`after_migrate` hook."""
	frappe.db.savepoint("cronbi_chat_live_sites")
	try:
		result = apply()
	except Exception:
		# A fault here must not fail a deployment. The error log has the details.
		frappe.db.rollback(save_point="cronbi_chat_live_sites")
		frappe.log_error(title="Cronbi Chat: the live support sites could not be created")
		return
	print(f"Cronbi Chat live support sites: +{len(result['created'])}")
