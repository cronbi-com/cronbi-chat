import frappe

from cronbi_chat.live import cors
from cronbi_chat.live.test_service import ORIGIN, SITE, LiveTestCase

POLL = "/api/method/cronbi_chat.live.api.poll"


class TestLiveCors(LiveTestCase):
	def test_the_site_may_call_the_six_methods_only(self):
		for name in ("config", "start", "send", "poll", "file", "close"):
			self.assertTrue(cors.should_allow(ORIGIN, f"/api/method/cronbi_chat.live.api.{name}", {}))
		for path in (
			"/api/method/raven.api.raven_message.send_message",
			"/api/method/cronbi_chat.sso.exchange.redeem_code",
			"/api/method/cronbi_chat.live.api.handle",
			"/api/resource/User",
			POLL + "/x",
		):
			self.assertFalse(cors.should_allow(ORIGIN, path, {}), path)

	def test_other_addresses_and_signed_in_people_are_refused(self):
		self.assertFalse(cors.should_allow("https://kotu.example", POLL, {}))
		self.assertFalse(cors.should_allow("null", POLL, {}))
		self.assertFalse(cors.should_allow(ORIGIN, POLL, {"sid": "abc"}))
		self.assertTrue(cors.should_allow(ORIGIN, POLL, {"sid": "Guest"}))

	def test_a_disabled_site_can_hear_that_it_is_unavailable(self):
		# Otherwise every page of the website would log a browser error until support is turned on.
		frappe.db.set_value(SITE, "test-a", "enabled", 0)
		self.assertTrue(cors.should_allow(ORIGIN, POLL, {}))

	def test_a_new_address_works_at_once(self):
		self.assertFalse(cors.should_allow("https://yeni.example", POLL, {}))
		frappe.set_user("Administrator")
		self.site.reload()
		self.site.allowed_origins += "\nhttps://yeni.example"
		self.site.save()
		self.assertTrue(cors.should_allow("https://yeni.example", POLL, {}))
