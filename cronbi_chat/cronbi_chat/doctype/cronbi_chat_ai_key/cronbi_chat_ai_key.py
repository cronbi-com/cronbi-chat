from frappe.model.document import Document
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password

from cronbi_chat.ai.cekirdek import guvenlik
from cronbi_chat.ai.cekirdek.turler import DURUM_HAZIR


class CronbiChatAIKey(Document):
	def validate(self):
		"""A new key value is a new key: its version goes up and the old key's state is dropped."""
		if (self.source or "own") != "own":
			return
		key_value = self.api_key
		if not key_value or self.is_dummy_password(key_value):
			return
		saved = None if self.is_new() else get_decrypted_password(self.doctype, self.name, "api_key", raise_exception=False)
		if key_value == saved:
			return
		self.last_four = guvenlik.son_dort(key_value)
		self.secret_version = cint(self.secret_version) + 1
		self.status = DURUM_HAZIR
		self.last_error_class = None
		for field in ("status_until", "consecutive_errors", "circuit_until", "circuit_count", "limit_count"):
			self.set(field, 0)
