"""No AI test may reach a real provider. This file checks the rule itself."""

from pathlib import Path

from frappe.tests import UnitTestCase

from cronbi_chat.ai.cekirdek import sinama
from cronbi_chat.ai.cekirdek.sinama import ag_kilidini_kur

ag_kilidini_kur()


class TestNetworkLock(UnitTestCase):
	def test_the_lock_is_set(self):
		self.assertTrue(sinama.ag_kilidi_kurulu())

	def test_every_ai_test_file_sets_the_lock_and_none_takes_it_off(self):
		# Three rules of the shared core: each file sets the lock while it loads, none
		# touches the real send function, none loads a network library.
		self.assertEqual(sinama.ag_kilidi_ihlalleri(Path(__file__).resolve().parent), [])
