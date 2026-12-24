"""One command prepares the sources of the known panels. The key leaves the site in a private file only."""

import io
import os
import shutil
import stat
import tempfile
from contextlib import redirect_stdout

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils.password import get_decrypted_password

from cronbi_chat.setup import migrate, sources, structure

LIVE = ["segika", "istoc", "thoptan"]


class TestPrepareSources(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		config = migrate._as_config(migrate.committed_structure(), [])
		structure.apply(config, allow_empty=True)
		frappe.db.delete("Cronbi Chat Source", {"name": ["in", sources.known_names()]})
		frappe.db.delete("Cronbi Chat SSO Channel", {"parent": ["in", sources.known_names()]})
		self.folder = os.path.join(tempfile.mkdtemp(), "anahtar")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		shutil.rmtree(os.path.dirname(self.folder), ignore_errors=True)

	def key(self, name):
		return get_decrypted_password("Cronbi Chat Source", name, "signing_key")

	def test_live_panels_are_prepared_with_their_own_keys(self):
		out = io.StringIO()
		with redirect_stdout(out):
			report = sources.prepare(self.folder)
		self.assertEqual(report["created"], LIVE)
		keys = {self.key(name) for name in LIVE}
		self.assertEqual(len(keys), 3)
		said = out.getvalue() + frappe.as_json(report) + frappe.as_json(frappe.get_all("Error Log", ["error"]))
		for key in keys:
			self.assertGreaterEqual(len(key), 48)
			self.assertNotIn(key, said)
		for name in LIVE:
			path = os.path.join(self.folder, f"{name}.txt")
			with open(path, encoding="utf-8") as handle:
				self.assertIn(self.key(name), handle.read())
			self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
		self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)

	def test_addresses_and_channels(self):
		sources.prepare(self.folder)
		segika = frappe.get_doc("Cronbi Chat Source", "segika")
		self.assertEqual(segika.origins(), ["https://crm.segika.com"])
		self.assertEqual([row.channel for row in segika.sso_channels], ["helpdesk-segika-crm"])
		self.assertEqual(segika.sso_enabled, 1)
		istoc = frappe.get_doc("Cronbi Chat Source", "istoc")
		thoptan = frappe.get_doc("Cronbi Chat Source", "thoptan")
		self.assertEqual((istoc.origins(), thoptan.origins()), (["https://istoc.com"], ["https://thoptan.com"]))
		shared = {row.channel for row in istoc.sso_channels}
		self.assertEqual(shared, {row.channel for row in thoptan.sso_channels})
		self.assertFalse(shared & {row.channel for row in segika.sso_channels})

	def test_product_search_is_open_where_the_products_are(self):
		sources.prepare(self.folder)
		found = {name: frappe.get_doc("Cronbi Chat Source", name) for name in LIVE}
		self.assertEqual([found[name].product_search_enabled for name in LIVE], [0, 1, 1])
		self.assertEqual(found["thoptan"].product_site(), "https://thoptan.com")
		# The first route names the project whose stock and storefront are used.
		self.assertEqual([found[name].routes[0].project for name in LIVE], LIVE)

	def test_a_search_that_is_off_is_reported_and_stays_off(self):
		sources.prepare(self.folder)
		frappe.db.set_value("Cronbi Chat Source", "istoc", "product_search_enabled", 0)
		frappe.clear_document_cache("Cronbi Chat Source", "istoc")
		report = sources.prepare(self.folder)
		self.assertEqual(report["differs"], [{"source": "istoc", "field": "product_search_enabled"}])
		self.assertEqual(frappe.db.get_value("Cronbi Chat Source", "istoc", "product_search_enabled"), 0)

	def test_second_run_changes_nothing(self):
		sources.prepare(self.folder)
		keys = [self.key(name) for name in LIVE]
		report = sources.prepare(self.folder)
		self.assertEqual((report["created"], report["existing"], report["differs"]), ([], LIVE, []))
		self.assertEqual(report["key_files"], [])
		self.assertEqual([self.key(name) for name in LIVE], keys)

	def test_a_test_site_gets_its_own_source_key_and_channel(self):
		sources.prepare(self.folder)
		report = sources.prepare(self.folder, ["istoc-test"])
		self.assertEqual(report["created"], ["istoc-test"])
		test = frappe.get_doc("Cronbi Chat Source", "istoc-test")
		self.assertEqual(test.origins(), ["https://alpha.istoc.com"])
		live = {row.channel for name in LIVE for row in frappe.get_doc("Cronbi Chat Source", name).sso_channels}
		self.assertFalse(live & {row.channel for row in test.sso_channels})
		self.assertFalse(live & {row.channel for row in test.routes})
		self.assertNotEqual(self.key("istoc-test"), self.key("istoc"))

	def test_both_project_codes_reach_the_team_from_either_site(self):
		sources.prepare(self.folder)
		for name in ("istoc", "thoptan"):
			source = frappe.get_doc("Cronbi Chat Source", name)
			for project in ("istoc", "thoptan"):
				self.assertEqual(source.channel_for(project), "helpdesk-thoptan-istoc-crm")

	def test_an_open_or_public_folder_is_refused(self):
		os.mkdir(self.folder, 0o755)
		os.chmod(self.folder, 0o755)
		for folder in (self.folder, frappe.get_site_path("public", "files"), "goreli/yol"):
			with self.assertRaises(frappe.ValidationError):
				sources.prepare(folder)
		self.assertFalse(frappe.db.exists("Cronbi Chat Source", "segika"))

	def test_an_old_key_file_is_never_overwritten(self):
		os.mkdir(self.folder, 0o700)
		path = os.path.join(self.folder, "istoc.txt")
		with open(path, "w", encoding="utf-8") as handle:
			handle.write("eski")
		with self.assertRaises(frappe.ValidationError):
			sources.prepare(self.folder)
		with open(path, encoding="utf-8") as handle:
			self.assertEqual(handle.read(), "eski")
		self.assertEqual(os.listdir(self.folder), ["istoc.txt"])
		self.assertFalse(frappe.db.exists("Cronbi Chat Source", "segika"))

	def test_a_failure_leaves_no_key_file_and_no_source(self):
		from unittest.mock import patch

		ensure = sources._ensure_bot

		def fail_on_second(bot):
			if frappe.db.exists("Cronbi Chat Source", "segika"):
				raise RuntimeError("yarıda kaldı")
			ensure(bot)

		with patch.object(sources, "_ensure_bot", fail_on_second), self.assertRaises(RuntimeError):
			sources.prepare(self.folder)
		self.assertEqual(os.listdir(self.folder), [])
		self.assertFalse(frappe.db.exists("Cronbi Chat Source", "segika"))

	def test_unknown_name_and_ordinary_person_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			sources.prepare(self.folder, ["yok"])
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			sources.prepare(self.folder)
