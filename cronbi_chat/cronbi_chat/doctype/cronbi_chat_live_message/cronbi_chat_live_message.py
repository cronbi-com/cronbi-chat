from frappe.model.document import Document


class CronbiChatLiveMessage(Document):
	"""Says which bot message in a thread was written by the visitor. It never holds the text."""
