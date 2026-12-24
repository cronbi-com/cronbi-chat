import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat.cronbi_chat.doctype.cronbi_chat_source.cronbi_chat_source import stored_key
from cronbi_chat.setup import migrate, sources, structure
from cronbi_chat.setup.test_structure import example_config

GIVEN_KEY = "given-test-key-0123456789abcdefghij"  # noqa: S105 - made-up test value


def source_config(**overrides) -> dict:
	row = {
		"source_key": "a-sirketi",
		"title": "A Şirketi CRM",
		"base_url": "https://a-sirketi.example",
		"bot": "Destek Bildirimi Kurulum Testi",
		"routes": [{"project": "a-projesi", "workspace": "Test Helpdesk", "channel": "a sirketi crm"}],
	}
	row.update(overrides)
	return {"sources": [row]}


class TestSources(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())

	def test_creates_bot_source_and_route(self):
		report = sources.apply(source_config())

		self.assertEqual(report["created"], ["a-sirketi"])
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertEqual(source.base_url, "https://a-sirketi.example")
		self.assertEqual(source.routes[0].project, "a-projesi")
		self.assertEqual(source.routes[0].channel, "test-helpdesk-a-sirketi-crm")
		self.assertTrue(frappe.db.exists("Raven Bot", "Destek Bildirimi Kurulum Testi"))

	def test_missing_key_is_generated_and_never_returned(self):
		report = sources.apply(source_config())

		key = stored_key("a-sirketi", "signing_key")
		self.assertGreaterEqual(len(key), 32)
		self.assertNotIn(key, frappe.as_json(report))

	def test_given_key_is_stored(self):
		sources.apply(source_config(signing_key=GIVEN_KEY))
		key = stored_key("a-sirketi", "signing_key")
		self.assertEqual(key, GIVEN_KEY)

	def test_second_run_keeps_the_key_and_adds_new_routes(self):
		sources.apply(source_config(signing_key=GIVEN_KEY))
		config = source_config(signing_key="another-test-key-0123456789abcdefgh")
		config["sources"][0]["routes"].append(
			{"project": "a-ikinci-proje", "workspace": "Test Helpdesk", "channel": "b sirketi crm"}
		)

		report = sources.apply(config)

		self.assertEqual(report["created"], [])
		self.assertEqual(report["existing"], ["a-sirketi"])
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertEqual(stored_key(source.name, "signing_key"), GIVEN_KEY)
		self.assertEqual({row.project for row in source.routes}, {"a-projesi", "a-ikinci-proje"})

	def test_changed_config_is_reported_not_silently_ignored(self):
		sources.apply(source_config())
		config = source_config(base_url="https://yeni-adres.example")
		config["sources"][0]["routes"][0]["channel"] = "b sirketi crm"

		report = sources.apply(config)

		fields = {(row["source"], row["field"]) for row in report["differs"]}
		self.assertEqual(fields, {("a-sirketi", "base_url"), ("a-sirketi", "route:a-projesi")})
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertEqual(source.base_url, "https://a-sirketi.example")
		self.assertEqual(source.routes[0].channel, "test-helpdesk-a-sirketi-crm")

	def test_source_key_and_project_cannot_hold_a_separator(self):
		for change in ({"source_key": "a:sirketi"}, {"routes": [{"project": "a:b", "workspace": "Test Helpdesk", "channel": "a sirketi crm"}]}):
			with self.assertRaises(frappe.ValidationError):
				sources.apply(source_config(**change))

	def test_short_key_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			sources.apply(source_config(signing_key="kisa"))

	def test_new_source_can_be_set_up_for_single_sign_on(self):
		channel = {"workspace": "Test Helpdesk", "channel": "a sirketi crm"}
		sources.apply(
			source_config(
				sso={"enabled": 1, "allowed_origins": ["https://panel.a-sirketi.example"], "channels": [channel, channel]}
			)
		)

		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertEqual(source.sso_enabled, 1)
		self.assertEqual(source.origins(), ["https://panel.a-sirketi.example"])
		self.assertEqual([row.channel for row in source.sso_channels], ["test-helpdesk-a-sirketi-crm"])

	def test_an_old_person_list_stops_with_a_clear_error(self):
		with self.assertRaises(frappe.ValidationError):
			sources.apply(source_config(sso={"enabled": 1, "allowed_origins": [], "users": ["destek1@ornek.test"]}))
		self.assertFalse(frappe.db.exists("Cronbi Chat Source", "a-sirketi"))

	def test_changed_sign_on_channels_are_reported_for_an_existing_source(self):
		def with_channels(*names):
			channels = [{"workspace": "Test Helpdesk", "channel": name} for name in names]
			return source_config(sso={"enabled": 1, "allowed_origins": [], "channels": channels})

		sources.apply(with_channels("a sirketi crm"))
		report = sources.apply(with_channels("a sirketi crm", "b sirketi crm"))
		self.assertIn({"source": "a-sirketi", "field": "sso"}, report["differs"])
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		self.assertEqual([row.channel for row in source.sso_channels], ["test-helpdesk-a-sirketi-crm"])

	def test_unknown_channel_stops_with_a_clear_error(self):
		config = source_config()
		config["sources"][0]["routes"][0]["channel"] = "yok boyle kanal"
		with self.assertRaises(frappe.ValidationError) as caught:
			sources.apply(config)
		self.assertIn("yok-boyle-kanal", str(caught.exception))
		self.assertFalse(frappe.db.exists("Cronbi Chat Source", "a-sirketi"))

	def test_only_system_manager_may_apply(self):
		frappe.set_user("destek1@ornek.test")
		with self.assertRaises(frappe.PermissionError):
			sources.apply(source_config())

	def test_a_source_that_opens_for_nobody_is_named_after_a_migration(self):
		sources.apply(source_config())
		source = frappe.get_doc("Cronbi Chat Source", "a-sirketi")
		source.update({"sso_enabled": 1, "allowed_origins": "https://a-sirketi.example"})
		source.save()
		self.assertIn("a-sirketi", migrate.closed_panels())
		source.append("sso_channels", {"channel": "test-helpdesk-a-sirketi-crm"})
		source.save()
		self.assertNotIn("a-sirketi", migrate.closed_panels())
