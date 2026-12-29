"""Puts the CronBI brand on the pages and e-mails that Frappe draws itself.

Frappe shows its own name and logo wherever a site has set none: in the password
e-mail, on the sign-in page and in the browser tab. This fills those empty places
on every `bench migrate`. What somebody chose on the site stays.

The logo here is for the pages. A mail must not load a picture, so the frames in
`templates/emails/` carry the logo themselves.
"""

from __future__ import annotations

import frappe

FILES = "/assets/cronbi_chat/marka/"
BRAND = {
	"app_name": "CronBI",
	"app_logo": FILES + "cronbi-logo.png",
	"favicon": FILES + "cronbi-simge.svg",
	# Without a text here every page ends with "Built on Frappe".
	"footer_powered": "CronBI",
}
# Frappe's own first value counts as "nobody chose a name".
UNTOUCHED = {"app_name": ("Frappe",)}


def apply_on_migrate() -> None:
	"""`after_migrate` hook."""
	settings = frappe.get_doc("Website Settings")
	missing = {
		field: value
		for field, value in BRAND.items()
		if not settings.get(field) or settings.get(field) in UNTOUCHED.get(field, ())
	}
	if not missing:
		return
	settings.update(missing)
	settings.flags.ignore_permissions = True
	settings.save()
