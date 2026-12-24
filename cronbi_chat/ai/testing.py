"""The base class for every test that may reach the AI layer.

Safety net: a test that forgets to put in a fake provider must never reach a
real address. Two nets are set for every test:

1. The pool adapter gets an empty fake transport. It refuses every request.
2. The shared core's network lock. It replaces the real transport's send
   function, so no path can open a connection. Its error is not an `Exception`,
   so no `except Exception` can swallow it. The lock cannot be taken off again.

A site may hold a real key on Frappe's own screen. Without these nets a
forgetful test would send a request with that key.

Every AI test file also sets the lock itself, while it is loaded. The check for
that rule is in `test_network_lock.py`.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.ai import depo as depo_module
from cronbi_chat.ai import pool
from cronbi_chat.ai.cekirdek.sinama import SahteTasiyici, ag_kilidini_kur

ag_kilidini_kur()


def clear_ai_records() -> None:
	"""Remove what the site or another test left behind. The test's rollback puts it back."""
	frappe.db.set_single_value("Flow Settings", "small_model", None)
	frappe.db.delete("Flow Model")
	for name in frappe.get_all("Flow Provider", pluck="name"):
		frappe.delete_doc("Flow Provider", name, force=True)
	for doctype in (depo_module.KEY, depo_module.TRANSITION, depo_module.USAGE):
		frappe.db.delete(doctype)
	frappe.db.delete("Singles", {"doctype": depo_module.SETTINGS})


class AITestCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		ag_kilidini_kur()
		net = patch.object(pool, "transport", lambda: SahteTasiyici())
		net.start()
		self.addCleanup(net.stop)
		clear_ai_records()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()
