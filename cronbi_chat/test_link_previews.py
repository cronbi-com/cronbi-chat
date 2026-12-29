"""No message shows a card for its link. The link itself stays.

Acceptance: a new message, an edited one, a bot's one, a reply in a thread and a message from
before this rule all carry Raven's own mark for "no preview", and this server opens no linked page.
"""

import frappe

from cronbi_chat import link_previews
from cronbi_chat.push.test_push import PushTestCase
from cronbi_chat.test_owner import OWNER

LINK = "https://ornek.test/gorev/1"
TEXT = f'<p>Görev: <a href="{LINK}">{LINK}</a></p>'


class TestLinkPreviews(PushTestCase):
	def write(self, **values):
		return self.message(OWNER, **{"text": TEXT, **values})

	def hidden(self, message) -> int:
		return frappe.db.get_value("Raven Message", message.name, "hide_link_preview")

	def test_a_new_message_has_no_card_and_keeps_its_link(self):
		message = self.write()
		self.assertEqual(self.hidden(message), 1)
		self.assertIn(f'href="{LINK}"', message.text)
		# The search for links reads these.
		self.assertEqual([row.url for row in message.links_table], [LINK])

	def test_a_bot_and_a_thread_have_no_card_either(self):
		from raven.api.threads import create_thread

		frappe.set_user("Administrator")
		bot = frappe.get_doc({"doctype": "Raven Bot", "bot_name": "Önizleme Deneme Botu"}).insert()
		bot.send_message(self.channel, TEXT)
		sent = frappe.get_last_doc("Raven Message", {"channel_id": self.channel, "is_bot_message": 1})
		self.assertEqual(self.hidden(sent), 1)

		root = self.write()
		frappe.set_user(OWNER)
		thread = create_thread(root.name)["thread_id"]
		self.assertEqual(self.hidden(self.write(channel=thread)), 1)

	def test_nobody_brings_the_card_back(self):
		from raven.api.preview_links import hide_link_preview

		message = self.write()
		hide_link_preview(message.name, hide=False)
		self.assertEqual(self.hidden(message), 1)

		message = frappe.get_doc("Raven Message", message.name)
		message.text = TEXT.replace("gorev/1", "gorev/2")
		message.save()
		self.assertEqual(self.hidden(message), 1)

	def test_the_linked_page_is_never_opened(self):
		message = self.write()
		message.text = TEXT.replace("gorev/1", "gorev/2")
		message.save()
		# PushTestCase holds every job back and keeps the list.
		jobs = [
			call.args[0] if call.args else call.kwargs.get("method") for call in frappe.enqueue.call_args_list
		]
		self.assertNotIn("raven.links.process_message_links", jobs)

	def test_an_old_message_loses_its_card_and_nothing_else(self):
		message = self.write()
		frappe.db.set_value("Raven Message", message.name, "hide_link_preview", 0, update_modified=False)
		before = frappe.db.get_value("Raven Message", message.name, "*", as_dict=True)
		link_previews.hide_old_ones()
		after = frappe.db.get_value("Raven Message", message.name, "*", as_dict=True)
		self.assertEqual(after, {**before, "hide_link_preview": 1})

	def test_an_uploaded_picture_stays(self):
		message = self.write(message_type="Image", text="", file="/files/ornek.png")
		self.assertEqual((message.file, message.message_type), ("/files/ornek.png", "Image"))
