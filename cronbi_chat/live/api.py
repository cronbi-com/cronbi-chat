"""The public HTTP endpoints of live support. Each one takes a JSON body by POST.

POST /api/method/cronbi_chat.live.api.{config,start,send,poll,close}
"""

from __future__ import annotations

import frappe

from cronbi_chat.live import cleanup, service


@frappe.whitelist(allow_guest=True, methods=["POST"])
def config():
	return _answer("config")


@frappe.whitelist(allow_guest=True, methods=["POST"])
def start():
	return _answer("start")


@frappe.whitelist(allow_guest=True, methods=["POST"])
def send():
	return _answer("send")


@frappe.whitelist(allow_guest=True, methods=["POST"])
def poll():
	return _answer("poll")


@frappe.whitelist(allow_guest=True, methods=["POST"])
def close():
	return _answer("close")


def _answer(action: str) -> dict:
	try:
		return _run(action)
	finally:
		# Frappe collects messages for its own screens, for example about a value that
		# must be unique. They name internal fields, so none of them leaves the site.
		frappe.clear_messages()


def _run(action: str) -> dict:
	request = frappe.request
	try:
		# A token in an address would end up in server logs.
		if request.args:
			raise service.LiveError(400, "invalid")
		if frappe.session.user != "Guest":
			raise service.LiveError(403, "unavailable")
		result = service.handle(
			action, request.headers.get("Origin") or "", request.get_data(), frappe.local.request_ip or ""
		)
	except service.LiveError as error:
		frappe.db.rollback()
		answer = {"ok": False, "code": error.code}
		if error.retry_after:
			answer["retry_after"] = error.retry_after
		# "Support is off" is a normal answer to this question, not a browser error on every page.
		if not (action == "config" and error.code == "unavailable"):
			frappe.local.response["http_status_code"] = error.status
		return answer
	except Exception:
		frappe.db.rollback()
		# The file log only: Frappe's error record would also store the visitor's text and token.
		frappe.logger("cronbi_chat").exception(f"live support request failed: {action}")
		frappe.local.response["http_status_code"] = 503
		return {"ok": False, "code": "unavailable"}
	request.after_response.add(cleanup.run_if_due)
	return {"ok": True, **result}
