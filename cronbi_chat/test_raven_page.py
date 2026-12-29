from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase
from werkzeug.wrappers import Response

from cronbi_chat import raven_page as page

HTML = "<!doctype html><html><head><title>Raven</title></head><body><div id='root'></div></body></html>"
REPOSITORY = Path(frappe.get_app_path("cronbi_chat")).parent


class TestPage(IntegrationTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def answer(self, path="/raven", method="GET", status=200, mimetype="text/html", body=HTML):
		response = Response(body, status=status, mimetype=mimetype)
		page.add_scripts(response=response, request=frappe._dict(path=path, method=method))
		return response.get_data(as_text=True)

	def test_the_chat_page_gets_each_script_once(self):
		for path in ("/raven", "/raven/", "/raven/Helpdesk/a-kanali", "/raven/dm-channel/x"):
			body = self.answer(path)
			for folder in ("urun-secimi", "takim", "bildirim", "yenileme", "onizleme"):
				self.assertEqual(body.count(f"/assets/cronbi_chat/{folder}/raven.js?v="), 1, path)
			self.assertIn('<script type="module"', body.split("</head>")[0])
			self.assertEqual(body.replace(page.script_tags(), ""), HTML)

	def test_every_other_answer_stays_as_it_is(self):
		for change in (
			{"path": "/ravenous"},
			{"path": "/app"},
			{"path": "/api/method/raven.api.x"},
			{"method": "POST"},
			{"status": 302},
			{"status": 404},
			{"mimetype": "application/json"},
			{"body": "<p>head yok</p>"},
		):
			self.assertEqual(self.answer(**change), change.get("body", HTML), change)
		frappe.set_user("Guest")
		self.assertEqual(self.answer(), HTML)

	def test_a_streamed_file_is_not_read(self):
		response = Response(iter([b"x"]), mimetype="text/html", direct_passthrough=True)
		page.add_scripts(response=response, request=frappe._dict(path="/raven", method="GET"))
		self.assertTrue(response.direct_passthrough)

	def test_both_copies_of_the_picker_are_the_same(self):
		for name in ("urun-secimi.js", "urun-secimi.css"):
			self.assertEqual(
				(REPOSITORY / "frontend/sohbet-modulu" / name).read_bytes(),
				(page.PUBLIC / "urun-secimi" / name).read_bytes(),
				f"{name}: copy frontend/sohbet-modulu/{name} to cronbi_chat/public/urun-secimi/",
			)
