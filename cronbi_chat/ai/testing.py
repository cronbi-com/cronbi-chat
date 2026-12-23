"""The base class for every test that may reach the AI layer.

Safety net: a test that forgets to put in a fake provider must never reach a
real address. Two nets are set for every test:

1. The pool adapter gets an empty fake transport. It refuses every request.
2. Building the core's real transport fails outright.

A site may hold a real key on Frappe's own screen. Without these nets a
forgetful test would send a request with that key.
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.ai import depo as depo_module
from cronbi_chat.ai import pool
from cronbi_chat.ai.cekirdek import belge, havuz
from cronbi_chat.ai.cekirdek.sinama import SahteTasiyici

REAL_TRANSPORT_REFUSED = "A test tried to reach a real AI provider. Give the call a fake transport."


def refuse_real_transport(*args, **kwargs):
	raise AssertionError(REAL_TRANSPORT_REFUSED)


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
		nets = [patch.object(pool, "transport", lambda: SahteTasiyici())]
		nets += [patch.object(module, "IstekTasiyici", refuse_real_transport) for module in (havuz, belge)]
		for net in nets:
			net.start()
			self.addCleanup(net.stop)
		clear_ai_records()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		super().tearDown()
