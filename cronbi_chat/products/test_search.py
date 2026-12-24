import json
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge import signature
from cronbi_chat.bridge.test_receiver import KEY_A, channel_id
from cronbi_chat.products import search
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso.test_exchange import ORIGIN_A, USER_A, sso_source

SHOP = "https://shop.a-sirketi.example"
PEN = {
	"kind": "listing",
	"code": "LST-1",
	"title": "Kırmızı Kalem",
	"price": "12 ₺ + KDV",
	"stock": "Stokta 5 Adet",
	"image": f"{ORIGIN_A}/files/kalem.png",
	"link": f"{SHOP}/urun/kirmizi-kalem",
}


class FakeResponse:
	def __init__(self, body=None, status=200, chunks=None):
		raw = json.dumps(body if body is not None else {"products": [PEN]}).encode()
		self.status_code = status
		self.chunks = chunks if chunks is not None else [raw]
		self.closed = False

	def iter_content(self, _size):
		yield from self.chunks

	def close(self):
		self.closed = True


class TestSearch(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())
		self.channel = channel_id("a-sirketi-crm")
		self.source = self.make_source()
		frappe.cache.delete_value(search.down_key("a-sirketi"))
		frappe.set_user(USER_A)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.cache.delete_value(search.down_key("a-sirketi"))

	def make_source(self, **extra):
		values = {
			"routes": [{"project": "a-projesi", "channel": self.channel}],
			"product_search_enabled": 1,
			"product_link_origins": SHOP,
			**extra,
		}
		return sso_source("a-sirketi", KEY_A, ORIGIN_A, self.channel, **values)

	def ask(self, text="kalem", channel=None, answer=None):
		answer = answer if answer is not None else FakeResponse()
		with patch.object(search.requests, "post", side_effect=[answer]) as post:
			return search.search(channel or self.channel, text), post

	def test_products_come_from_the_source_of_the_channel(self):
		result, post = self.ask()

		self.assertEqual(result, {"available": True, "products": [PEN]})
		self.assertEqual(
			post.call_args.args[0],
			f"{ORIGIN_A}/api/method/sales_partner_core.rest.yonlendir?yol=sohbet/urunler",
		)
		self.assertIs(post.call_args.kwargs["allow_redirects"], False)
		self.assertLessEqual(sum(post.call_args.kwargs["timeout"]), 8)
		body = json.loads(post.call_args.kwargs["data"])
		self.assertEqual(
			{key: body[key] for key in ("purpose", "query", "project", "limit")},
			{
				"purpose": "products.search",
				"query": "kalem",
				"project": "a-projesi",
				"limit": search.MAX_PRODUCTS,
			},
		)
		headers = post.call_args.kwargs["headers"]
		self.assertEqual(headers[signature.HEADER_EVENT_ID], body["request_id"])
		self.assertTrue(
			signature.verify(
				KEY_A,
				"a-sirketi",
				headers[signature.HEADER_TIMESTAMP],
				body["request_id"],
				post.call_args.kwargs["data"],
				headers[signature.HEADER_SIGNATURE],
			)
		)
		# Who searched is not the business of the other site.
		self.assertNotIn(USER_A, str(post.call_args))

	def test_without_text_only_the_availability_is_told(self):
		result, post = self.ask(text=None)
		self.assertEqual(result, {"available": True})
		post.assert_not_called()

	def test_empty_text_asks_for_the_newest_products(self):
		_result, post = self.ask(text="")
		self.assertEqual(json.loads(post.call_args.kwargs["data"])["query"], "")

	def test_only_members_of_the_channel_may_search(self):
		for channel in (channel_id("b-sirketi-crm"), "yok-boyle-kanal", "", None):
			with self.assertRaises(frappe.PermissionError):
				search.search(channel, "kalem")
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			search.search(self.channel, "kalem")

	def test_a_thread_uses_its_parent_channel(self):
		message = frappe.get_doc(
			{
				"doctype": "Raven Message",
				"channel_id": self.channel,
				"text": "<p>Kök</p>",
				"message_type": "Text",
			}
		).insert(ignore_permissions=True)
		thread = frappe.get_doc(
			{
				"doctype": "Raven Channel",
				"name": message.name,
				"channel_name": message.name,
				"type": "Private",
				"is_thread": 1,
			}
		)
		thread.db_insert()
		result, _post = self.ask(channel=message.name)
		self.assertTrue(result["available"])

	def test_a_channel_without_an_open_source_has_no_products(self):
		frappe.set_user("Administrator")
		for change in ({"product_search_enabled": 0}, {"enabled": 0}):
			self.make_source(**change)
			frappe.set_user(USER_A)
			result, post = self.ask()
			self.assertEqual(result, {"available": False})
			post.assert_not_called()
			frappe.set_user("Administrator")

	def test_a_sign_on_channel_is_enough(self):
		frappe.set_user("Administrator")
		other = channel_id("b-sirketi-crm")
		self.make_source(routes=[{"project": "a-projesi", "channel": other}])
		frappe.set_user(USER_A)
		_result, post = self.ask()
		self.assertNotIn("project", json.loads(post.call_args.kwargs["data"]))

	def test_the_product_site_may_have_its_own_address(self):
		frappe.set_user("Administrator")
		self.make_source(product_site_url=SHOP + "/", product_link_origins="")
		frappe.set_user(USER_A)
		result, post = self.ask()
		self.assertTrue(post.call_args.args[0].startswith(SHOP + "/api/method/"))
		self.assertEqual(result["products"][0]["link"], PEN["link"])

	def test_failures_are_told_without_details(self):
		refused = {"available": True, "products": [], "error": "unavailable"}
		for answer in (
			requests.ConnectionError("gizli adres"),
			requests.Timeout(),
			FakeResponse(status=302),
			FakeResponse(status=404),
			FakeResponse(status=500),
			FakeResponse(chunks=[b"<html>"]),
			FakeResponse(chunks=[b"[" * 100000]),
			FakeResponse(body={"message": "x"}),
			FakeResponse(body=[1]),
			FakeResponse(chunks=[b"a" * 40000] * 2),
		):
			frappe.cache.delete_value(search.down_key("a-sirketi"))
			result, _post = self.ask(answer=answer)
			self.assertEqual(result, refused, answer)
			if isinstance(answer, FakeResponse):
				self.assertTrue(answer.closed)

	def test_a_site_that_drips_its_answer_is_cut_off(self):
		def drip():
			while True:
				yield b" "

		clock = iter(range(0, 1000))
		with patch.object(search.time, "monotonic", side_effect=lambda: next(clock)):
			result, _post = self.ask(answer=FakeResponse(chunks=drip()))
		self.assertEqual(result["error"], "unavailable")

	def test_a_site_that_is_down_is_not_asked_again_at_once(self):
		self.ask(answer=requests.Timeout())
		result, post = self.ask()
		self.assertEqual(result["error"], "unavailable")
		post.assert_not_called()

	def test_links_and_images_stay_on_the_addresses_of_the_source(self):
		for bad in (
			"https://evil.example/urun/x",
			"javascript:alert(1)",
			"//evil.example/x",
			"/urun/x",
			"http://shop.a-sirketi.example/urun/x",
			"https://shop.a-sirketi.example@evil.example/x",
			f"{SHOP}.evil.example/x",
			f"{SHOP}\\@evil.example/x",
			f"{SHOP}/a\nb",
			"https://[bad/x",
			"",
			None,
			5,
			SHOP + "/" + "a" * 600,
		):
			result, _post = self.ask(
				answer=FakeResponse(body={"products": [{**PEN, "link": bad}, {**PEN, "image": bad}]})
			)
			self.assertEqual([product["image"] for product in result["products"]], [""], bad)

	def test_the_answer_is_cleaned(self):
		products = [
			{**PEN, "title": "Uzun " * 100, "cost": 5, "supplier": "Gizli"},
			{**PEN, "title": "Satır\nbir\u202e ters", "price": 12, "stock": None},
			{**PEN, "title": "  "},
			{**PEN, "kind": "user"},
			"x",
		] + [PEN] * 20
		result, _post = self.ask(answer=FakeResponse(body={"products": products}))
		found = result["products"]
		self.assertEqual(len(found), search.MAX_PRODUCTS)
		self.assertEqual(set(found[0]), set(PEN))
		self.assertLessEqual(len(found[0]["title"]), search.MAX_TITLE_CHARS)
		self.assertEqual(
			[found[1]["title"], found[1]["price"], found[1]["stock"]], ["Satır bir ters", "", ""]
		)
		self.assertEqual(found[2]["title"], PEN["title"])

	def test_long_text_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			search.search(self.channel, "a" * (search.MAX_TEXT_CHARS + 1))

	def test_each_person_has_a_limit(self):
		frappe.local.request = frappe._dict(method="POST")
		frappe.local.request_ip = "203.0.113.9"
		key = frappe.cache.make_key(f"rl:cronbi_chat.products.search.search:{USER_A}:60")
		frappe.cache.delete(key)
		self.addCleanup(lambda: (frappe.cache.delete(key), setattr(frappe.local, "request", None)))
		for _turn in range(search.SEARCHES_PER_MINUTE):
			search.search(self.channel)
		with self.assertRaises(frappe.RateLimitExceededError):
			search.search(self.channel)


class TestProductFields(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		structure.apply(example_config())

	def tearDown(self):
		frappe.db.rollback()

	def make(self, **extra):
		return sso_source("a-sirketi", KEY_A, ORIGIN_A, channel_id("a-sirketi-crm"), **extra)

	def test_product_search_is_off_by_default(self):
		self.assertFalse(self.make().product_search_enabled)

	def test_addresses_are_normalised(self):
		source = self.make(
			product_site_url=" HTTPS://Shop.example:443/ ",
			product_link_origins="https://b.example/\n\nhttps://b.example",
		)
		self.assertEqual(source.product_site_url, "https://shop.example")
		self.assertEqual(source.product_link_origins, "https://b.example")
		self.assertEqual(source.product_site(), "https://shop.example")
		self.assertEqual(source.product_origins(), {ORIGIN_A, "https://shop.example", "https://b.example"})

	def test_plain_http_is_for_a_developer_machine_only(self):
		for value in ("http://shop.example", "https://shop.example/yol", "shop.example"):
			with self.assertRaises(frappe.ValidationError):
				self.make(product_site_url=value)
			with self.assertRaises(frappe.ValidationError):
				self.make(product_link_origins=value)
		self.assertEqual(
			self.make(product_site_url="http://shop.localhost:8000").product_site(),
			"http://shop.localhost:8000",
		)
		self.assertEqual(
			self.make(product_site_url="http://host.docker.internal:8000").product_site(),
			"http://host.docker.internal:8000",
		)

	def test_the_base_address_is_used_when_no_product_address_is_given(self):
		self.assertEqual(self.make(base_url=ORIGIN_A + "/panel").product_site(), ORIGIN_A)
