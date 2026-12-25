from frappe.model.document import Document


class CronbiChatPushSubscription(Document):
	"""One browser of one person. The name is the hash of the address the browser gave."""
