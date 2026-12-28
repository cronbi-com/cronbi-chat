import time

from frappe.tests import UnitTestCase

from cronbi_chat.live import messages

CRM = "https://crm.ornek.test"
BOOKING = f"{CRM}{messages.CRM_PAGE}?yol=randevu/{'Ab-_9' * 8}abc"


def plain(html: str) -> str:
	return "".join(part["text"] for part in messages.to_parts(html))


class TestVisitorText(UnitTestCase):
	def test_html_of_a_visitor_is_shown_as_text(self):
		html = messages.visitor_html('<img src=x onerror=alert(1)> <span data-type="userMention">', "Ziyaretçi")
		self.assertNotIn("<img", html)
		self.assertNotIn("<span", html)
		self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)

	def test_visitor_text_comes_back_unchanged(self):
		text = "Merhaba <b>x</b> & \"y\"\n\nİkinci satır\nüçüncü"
		self.assertEqual(plain(messages.without_author(messages.visitor_html(text, "Ayşe <i>"))), text)

	def test_control_and_direction_characters_are_removed(self):
		self.assertEqual(messages.clean_text("  a\x00b\u202ec\u2066d\r\ne\t f \x07 "), "abcd\ne f")

	def test_a_visitor_name_is_one_short_line(self):
		self.assertEqual(messages.clean_line("  Ayşe\n  Yılmaz  ", 60), "Ayşe Yılmaz")
		self.assertEqual(len(messages.clean_line("a" * 200, 60)), 60)


class TestNoteRule(UnitTestCase):
	def test_messages_that_stay_inside_the_team(self):
		for html in (
			"<p>not: indirim yapmayın</p>",
			"<p>NOT: x</p>",
			"<p>Not : x</p>",
			"<p>  not:x</p>",
			"<p></p><p>not: x</p>",
			"<p><br></p><p>not: x</p>",
			"<p><strong>not</strong>: x</p>",
			"<p><strong>n</strong>ot: x</p>",
			"<p>n\u200bot: x</p>",
			"<p>\ufeffnot\uff1a x</p>",
			"<p>“not: x”</p>",
			"<ul><li><p>not: x</p></li></ul>",
			'<p><span data-type="userMention" data-id="a@ornek.test">@Ada Geliştirici</span> not: bakar mısın</p>',
			"<blockquote><p>alıntı</p></blockquote><p>not: x</p>",
			"<blockquote><p>not: x</p></blockquote>",
			"<blockquote><p>not: eski not</p></blockquote><p>Tamam, öyle yapalım</p>",
			"<p>Buna bakın</p><blockquote><p>alıntı</p><blockquote><p>not: x</p></blockquote></blockquote>",
			"<blockquote><blockquote><p>iç alıntı</p></blockquote><p>not: x</p></blockquote><p>Tamam</p>",
			'<p><a href="https://ornek.test">not:</a> x</p>',
		):
			self.assertTrue(messages.is_note(html), html)

	def test_messages_the_visitor_sees(self):
		for html in ("<p>Notu aldım: teşekkürler</p>", "<p>notlar: x</p>", "<p>Merhaba, not: x</p>", "<p>not</p>", "<blockquote><p>Kargom nerede?</p></blockquote><p>Yolda</p>"):
			self.assertFalse(messages.is_note(html), html)

	def test_a_strange_text_takes_no_time(self):
		for text in ("@_" * 20_000, "@a" * 20_000, "@a-" * 20_000, "_@a " * 20_000):
			started = time.perf_counter()
			messages.is_note(f"<p>{text}</p>")
			self.assertLess(time.perf_counter() - started, 1, text[:8])


class TestAgentParts(UnitTestCase):
	def test_only_web_links_stay_links(self):
		html = (
			'<p>Bakın: <a href="https://ornek.test/a?b=1&amp;c=2" onclick="x()">sayfa</a> '
			'<a href="javascript:alert(1)">kötü</a> <a href="data:text/html,x">veri</a> '
			'<a href="//ornek.test">adres</a> <a href="https://u:p@ornek.test">kimlik</a> '
			'<a href=" jAvAscript:alert(1)">b</a></p>'
		)
		parts = messages.to_parts(html)
		self.assertEqual([p for p in parts if "href" in p], [{"text": "sayfa", "href": "https://ornek.test/a?b=1&c=2"}])
		self.assertIn("kötü", plain(html))

	def test_scripts_and_pictures_are_dropped(self):
		self.assertEqual(
			plain('<p>a<script>alert(1)</script><style>x{}</style><img src="https://ornek.test/x.png">b</p><!-- gizli -->'),
			"ab",
		)

	def test_blocks_become_lines(self):
		self.assertEqual(plain("<p>bir<br>iki</p><p>üç</p>"), "bir\niki\n\nüç")
		self.assertEqual(plain("<p>x</p><ul><li><p>a</p></li><li><p>b</p></li></ul>"), "x\n\n• a\n• b")
		self.assertEqual(plain("<p></p><p>a</p><p></p><p></p><p></p><p>b</p><p></p>"), "a\n\nb")

	def test_colleagues_and_channels_stay_private(self):
		html = (
			'<p><span data-type="userMention" data-id="ada@ornek.test" data-label="Ada Geliştirici">@Ada Geliştirici</span> '
			'size yazacak. <span data-type="channelMention" data-id="gizli-kanal">#gizli kanal</span></p>'
		)
		self.assertEqual(plain(html), "Ada size yazacak.")

	def test_a_booking_link_of_the_crm_is_marked(self):
		parts = messages.to_parts(f'<p>Saat seçin: <a href="{BOOKING}">{BOOKING}</a></p>', {CRM})
		self.assertEqual(parts[-1], {"text": BOOKING, "href": BOOKING, "kind": "appointment"})
		self.assertEqual(parts[0], {"text": "Saat seçin: "})

	def test_only_the_exact_booking_page_of_a_known_address_is_marked(self):
		token = "A" * 43
		for href in (
			BOOKING.replace(CRM, "https://crm.ornek.test.kotu.test"),
			BOOKING.replace(CRM, CRM + ":8443"),
			BOOKING.replace("https://", "http://"),
			BOOKING + ".ics",
			BOOKING + "&next=https://kotu.test",
			BOOKING + "/../../teklif",
			BOOKING.replace("?", ";x?"),
			f"{CRM}{messages.CRM_PAGE}?yol=teklif/{token}",
			f"{CRM}{messages.CRM_PAGE}?yol=randevu/kisa",
			f"{CRM}{messages.CRM_PAGE}?yol=randevu/{token}&yol=randevu/{token}",
			f"{CRM}/login?yol=randevu/{token}",
		):
			parts = messages.to_parts(f'<p><a href="{href.replace("&", "&amp;")}">x</a></p>', {CRM})
			self.assertEqual(parts, [{"text": "x", "href": href}], href)
		# Without a known address nothing is marked.
		self.assertNotIn("kind", messages.to_parts(f'<a href="{BOOKING}">x</a>')[0])

	def test_an_encoded_booking_link_is_marked(self):
		href = BOOKING.replace("randevu/", "randevu%2F")
		self.assertEqual(messages.to_parts(f'<a href="{href}">x</a>', {CRM})[0].get("kind"), "appointment")

	def test_only_the_first_name_of_an_agent_is_shown(self):
		self.assertEqual(messages.first_name("Cem Can Destek"), "Cem")
		for hidden in ("", None, "cem@ornek.test", "Administrator", "Guest", "   "):
			self.assertEqual(messages.first_name(hidden), "")
