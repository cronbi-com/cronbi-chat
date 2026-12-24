import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from cronbi_chat.bridge import signature
from cronbi_chat.bridge.test_receiver import KEY_A, KEY_B, channel_id
from cronbi_chat.products import search
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config
from cronbi_chat.sso.test_exchange import ORIGIN_A, ORIGIN_B, USER_A, sso_source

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

	def ask(self, text="kalem", channel=None, answer=None, answers=None):
		answers = answers or [answer if answer is not None else FakeResponse()]
		with patch.object(search.requests, "post", side_effect=answers) as post:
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

	def test_someone_else_is_only_told_that_there_is_nothing(self):
		# The question comes with every "/", so it is not an error for the page.
		for channel in (channel_id("b-sirketi-crm"), "yok-boyle-kanal", "", None):
			self.assertEqual(search.search(channel), {"available": False})
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			search.search(self.channel)

	def make_thread(self, channel):
		message = frappe.get_doc(
			{
				"doctype": "Raven Message",
				"channel_id": channel,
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
		return message.name

	def test_a_thread_uses_its_parent_channel(self):
		frappe.set_user("Administrator")
		thread = self.make_thread(self.channel)
		frappe.set_user(USER_A)
		result, _post = self.ask(channel=thread)
		self.assertTrue(result["available"])

	def test_a_thread_is_closed_to_people_outside_its_parent_channel(self):
		frappe.set_user("Administrator")
		other = channel_id("b-sirketi-crm")
		sso_source("b-sirketi", KEY_B, ORIGIN_B, other, product_search_enabled=1)
		thread = self.make_thread(other)
		# Even a member of the thread itself needs the parent channel.
		frappe.get_doc(
			{"doctype": "Raven Channel Member", "channel_id": thread, "user_id": USER_A}
		).db_insert()
		frappe.set_user(USER_A)
		self.assertEqual(search.search(thread), {"available": False})
		with patch.object(search.requests, "post") as post, self.assertRaises(frappe.PermissionError):
			search.search(thread, "kalem")
		post.assert_not_called()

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
		"""A real server that sends one byte at a time, each well inside the read timeout."""

		class Drip(BaseHTTPRequestHandler):
			def do_POST(self):
				self.send_response(200)
				self.send_header("Content-Length", "8192")
				self.end_headers()
				try:
					while True:
						self.wfile.write(b" ")
						time.sleep(0.05)
				except OSError:
					pass

			def log_message(self, *_args):
				pass

		server = ThreadingHTTPServer(("127.0.0.1", 0), Drip)
		server.daemon_threads = True
		threading.Thread(target=server.serve_forever, daemon=True).start()
		self.addCleanup(server.server_close)
		self.addCleanup(server.shutdown)
		started = time.monotonic()
		with patch.object(search, "TOTAL_SECONDS", 0.5), self.assertRaises(search.SearchFailed):
			search._post(f"http://127.0.0.1:{server.server_port}/", b"{}", {})
		self.assertLess(time.monotonic() - started, 2)

	def test_a_site_that_is_down_is_not_asked_again_at_once(self):
		for answer in (
			requests.Timeout(),
			requests.ConnectionError(),
			FakeResponse(status=500),
			FakeResponse(status=502),
		):
			frappe.cache.delete_value(search.down_key("a-sirketi"))
			self.ask(answer=answer)
			result, post = self.ask()
			self.assertEqual(result["error"], "unavailable")
			post.assert_not_called()

	def two_sites(self):
		"""Two shops share the channel, like two brands of one team."""
		frappe.set_user("Administrator")
		self.addCleanup(frappe.cache.delete_value, search.down_key("b-sirketi"))
		sso_source(
			"b-sirketi",
			KEY_B,
			ORIGIN_B,
			channel_id("b-sirketi-crm"),
			product_search_enabled=1,
			routes=[{"project": "b-projesi", "channel": self.channel}],
		)
		frappe.set_user(USER_A)

	def ask_two(self, first, second):
		def answer(url, **_request):
			return first if url.startswith(ORIGIN_A) else second

		with patch.object(search.requests, "post", side_effect=answer) as post:
			return search.search(self.channel, "kalem"), post

	def test_every_site_of_the_channel_is_asked_with_its_own_key(self):
		self.two_sites()
		cap = {**PEN, "code": "KPK-1", "title": "Kapak", "image": "", "link": f"{ORIGIN_B}/urun/kapak"}
		result, post = self.ask_two(
			FakeResponse(body={"products": [PEN] * 8}), FakeResponse(body={"products": [cap, cap]})
		)
		self.assertEqual(
			[product["code"] for product in result["products"]],
			["LST-1", "KPK-1", "LST-1", "KPK-1", "LST-1", "LST-1", "LST-1", "LST-1"],
		)
		# The person sees which shop a product belongs to.
		hosts = [url.split("//")[1] for url in (ORIGIN_A, ORIGIN_B)]
		self.assertEqual([product["site"] for product in result["products"][:2]], hosts)
		self.assertNotIn("error", result)
		for call in post.call_args_list:
			first = call.args[0].startswith(ORIGIN_A)
			headers, body = call.kwargs["headers"], call.kwargs["data"]
			self.assertEqual(json.loads(body)["project"], "a-projesi" if first else "b-projesi")
			self.assertTrue(
				signature.verify(
					KEY_A if first else KEY_B,
					"a-sirketi" if first else "b-sirketi",
					headers[signature.HEADER_TIMESTAMP],
					headers[signature.HEADER_EVENT_ID],
					body,
					headers[signature.HEADER_SIGNATURE],
				)
			)

	def test_a_site_may_not_link_to_the_other_site(self):
		self.two_sites()
		result, _post = self.ask_two(FakeResponse(body={"products": []}), FakeResponse())
		self.assertEqual(result["products"], [])

	def test_one_closed_site_does_not_hide_the_other_one(self):
		self.two_sites()
		result, _post = self.ask_two(FakeResponse(), FakeResponse(status=500))
		self.assertEqual([product["code"] for product in result["products"]], ["LST-1"])
		self.assertNotIn("error", result)
		# The closed site is left alone, the open one is still asked.
		result, post = self.ask_two(FakeResponse(), FakeResponse())
		self.assertEqual((len(result["products"]), post.call_count), (1, 1))
		# Nothing found and one site silent: "not found" would be a guess.
		result, _post = self.ask_two(FakeResponse(body={"products": []}), FakeResponse())
		self.assertEqual(result, {"available": True, "products": [], "error": "unavailable"})

	def test_a_broken_letter_or_a_missing_key_never_shows_the_keys(self):
		"""An error in a site's thread must not reach Frappe's error record: it stores local variables."""
		self.two_sites()
		result, post = self.ask_two(FakeResponse(), FakeResponse())
		self.assertEqual(len(result["products"]), 1)
		with patch.object(search.requests, "post", side_effect=AssertionError("not asked")):
			result = search.search(self.channel, "kalem\ud83d")
		self.assertEqual(result, {"available": True, "products": [], "error": "unavailable"})
		question = search._question(frappe.get_doc("Cronbi Chat Source", "a-sirketi"), None, "kalem")
		self.assertNotIn(KEY_A, repr(question))
		with patch.object(search.auth, "signing_keys", side_effect=lambda source: [] if source.name == "b-sirketi" else [KEY_A]):
			result, _post = self.ask_two(FakeResponse(), FakeResponse())
		self.assertEqual([product["code"] for product in result["products"]], ["LST-1"])

	def test_two_slow_sites_are_asked_at_the_same_time(self):
		self.two_sites()

		def slow(_url, **_request):
			time.sleep(0.4)
			return FakeResponse(body={"products": []})

		with patch.object(search.requests, "post", side_effect=slow):
			started = time.monotonic()
			search.search(self.channel, "kalem")
		self.assertLess(time.monotonic() - started, 0.75)

	def test_one_refused_search_does_not_stop_the_next_one(self):
		for answer in (
			FakeResponse(status=503),
			FakeResponse(status=400),
			FakeResponse(status=404),
			FakeResponse(chunks=[b"<html>"]),
		):
			result, _post = self.ask(answer=answer)
			self.assertEqual(result["error"], "unavailable")
			result, _post = self.ask()
			self.assertEqual(result["products"], [PEN], answer.status_code)

	def test_the_previous_key_is_tried_once_while_keys_change(self):
		"""The product site may still hold the old key for a while."""
		old = "eski-anahtar-" + "e" * 40
		with patch.object(search.auth, "signing_keys", return_value=[KEY_A, old]):
			refused = FakeResponse(status=401)
			result, post = self.ask(answers=[refused, FakeResponse()])
			self.assertEqual(result["products"], [PEN])
			self.assertTrue(refused.closed)
			sent = [call.kwargs for call in post.call_args_list]
			ids = [call["headers"][signature.HEADER_EVENT_ID] for call in sent]
			self.assertNotEqual(*ids)
			for call, request_id, key in zip(sent, ids, (KEY_A, old), strict=True):
				self.assertEqual(json.loads(call["data"])["request_id"], request_id)
				headers = call["headers"]
				self.assertTrue(
					signature.verify(
						key,
						"a-sirketi",
						headers[signature.HEADER_TIMESTAMP],
						request_id,
						call["data"],
						headers[signature.HEADER_SIGNATURE],
					)
				)
			_result, post = self.ask(answers=[FakeResponse(status=401)] * 2)
			self.assertEqual(post.call_count, 2)
			# Only a refused key is a reason to ask again.
			_result, post = self.ask(answer=FakeResponse(status=404))
			self.assertEqual(post.call_count, 1)
		_result, post = self.ask(answer=FakeResponse(status=401))
		self.assertEqual(post.call_count, 1)

	def test_an_unsafe_address_is_never_asked(self):
		frappe.db.set_value("Cronbi Chat Source", "a-sirketi", "base_url", "http://a-sirketi.example")
		frappe.clear_document_cache("Cronbi Chat Source", "a-sirketi")
		result, post = self.ask()
		self.assertEqual(result, {"available": False})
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

	def test_the_base_address_must_be_safe_too_when_products_are_open(self):
		self.assertEqual(self.make(base_url="http://a-sirketi.example").product_site(), "")
		with self.assertRaises(frappe.ValidationError):
			self.make(base_url="http://a-sirketi.example", product_search_enabled=1)
		self.make(base_url="http://a-sirketi.example", product_search_enabled=1, product_site_url=SHOP)
		self.make(base_url="http://a-sirketi.localhost:8000", product_search_enabled=1)

	def test_the_base_address_is_used_when_no_product_address_is_given(self):
		self.assertEqual(self.make(base_url=ORIGIN_A + "/panel").product_site(), ORIGIN_A)
