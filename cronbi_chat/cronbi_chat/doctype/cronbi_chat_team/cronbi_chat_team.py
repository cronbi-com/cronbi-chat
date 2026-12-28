import frappe
from frappe import _
from frappe.model.document import Document

from cronbi_chat import teams


class CronbiChatTeam(Document):
	def autoname(self):
		self.team_name = (self.team_name or "").strip().lstrip("@＠")
		_check_name(self.team_name)
		self.name = self.team_name

	def validate(self):
		aliases = list(dict.fromkeys(teams.split_names(self.aliases)))
		self.aliases = ", ".join(aliases)
		taken = teams.names(without=self.name)
		for name in (self.team_name, *aliases):
			_check_name(name)
			if teams.fold(name) in taken:
				frappe.throw(_("Another team already has the name {0}.").format(frappe.bold(name)))


def _check_name(name: str) -> None:
	if len(name) > teams.MAX_NAME_CHARS or not teams.NAME.fullmatch(name):
		shown = frappe.bold(frappe.utils.escape_html(name))
		frappe.throw(_("{0} cannot be a team name. Use one word of letters and numbers, 40 characters at most.").format(shown))
