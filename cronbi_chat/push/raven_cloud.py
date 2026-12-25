"""The chat owner connects this site to Raven Cloud, the only way to the phone app of Raven.

Raven lets a System Manager alone type the two keys. The chat owner is no System Manager on
purpose, because that role may not enter the chat from a panel. The address is fixed here,
so the owner can send the keys to nobody else.
"""

from __future__ import annotations

import frappe
import requests
from frappe import _

from cronbi_chat.owner import is_owner
from cronbi_chat.sso import membership

SERVER = "https://cloud.ravenchat.ai"
TIMEOUT_SECONDS = 15


@frappe.whitelist(methods=["POST"])
def connect(api_key: str, api_secret: str) -> None:
	"""Registers the site first. Keys that Raven Cloud refuses are never stored."""
	if getattr(frappe.local, membership.SSO_REQUEST, False) or not is_owner():
		frappe.throw(_("Only the chat owner can connect phone notifications."), frappe.PermissionError)
	api_key, api_secret = api_key.strip(), api_secret.strip()
	if not api_key or not api_secret:
		frappe.throw(_("Enter both keys."))
	public = _register(api_key, api_secret)
	settings = frappe.get_single("Raven Settings")
	settings.update(
		{
			"push_notification_service": "Raven",
			"push_notification_server_url": SERVER,
			"push_notification_api_key": api_key,
			"push_notification_api_secret": api_secret,
			"config": public["config"],
			"vapid_public_key": public["vapid_public_key"],
		}
	)
	settings.save(ignore_permissions=True)
	frappe.db.after_commit.add(_send_phones)


def _send_phones() -> None:
	"""The phones that signed in before this moment. The keys are saved, so a stopped queue is no failure."""
	try:
		frappe.enqueue("raven.raven_cloud_notifications.sync_users_tokens_to_raven_cloud", queue="short")
	except Exception:
		frappe.logger("cronbi_chat").exception("the phones could not be sent to Raven Cloud")


def _register(api_key: str, api_secret: str) -> dict:
	from raven.raven_cloud_notifications import get_site_name

	if not (api_key + api_secret).isascii():
		frappe.throw(_("Raven Cloud did not accept the keys. Copy both keys again."))
	try:
		answer = requests.post(
			f"{SERVER}/api/method/raven_cloud.api.notification.register_site",
			auth=(api_key, api_secret),
			json={"site_name": get_site_name()},
			timeout=TIMEOUT_SECONDS,
			allow_redirects=False,
		)
		status = answer.status_code
		public = answer.json().get("message") if status == 200 else None
	except (requests.RequestException, ValueError):
		status, public = 0, None
	if isinstance(public, dict) and public.get("config") and public.get("vapid_public_key"):
		return public
	frappe.logger("cronbi_chat").warning(f"Raven Cloud did not register this site: {status}")
	if status in (401, 403):
		frappe.throw(_("Raven Cloud did not accept the keys. Copy both keys again."))
	if 400 <= status < 500:
		frappe.throw(_("Raven Cloud refused this site. Tell the system manager."))
	frappe.throw(_("Raven Cloud did not answer. Try again in a few minutes."))
