import frappe
from frappe.model.document import Document


class CronbiChatLiveConversation(Document):
	"""One visitor's conversation. The texts are in Raven only, the visitor's token only as a hash."""

	def on_trash(self):
		frappe.db.delete("Cronbi Chat Live Message", {"conversation": self.name})
