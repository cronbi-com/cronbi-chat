app_name = "cronbi_chat"
app_title = "Cronbi Chat"
app_publisher = "Cronbi"
app_description = "Raven üzerinde çalışan ekip sohbeti, CRM köprüsü ve AI katmanı"
app_license = "MIT"

required_apps = ["frappe/raven"]

# These are logs. They must not block deleting a channel in Raven.
ignore_links_on_delete = [
	"Cronbi Chat Event",
	"Cronbi Chat Ticket Thread",
	"Cronbi Chat SSO Code",
	"Cronbi Chat Live Conversation",
	"Cronbi Chat Live Message",
]

# A panel on another address may call this site only if it belongs to a source.
before_request = [
	"cronbi_chat.sso.cors.allow_source_origin",
	"cronbi_chat.sso.guard.restrict_sso_token",
	"cronbi_chat.live.cors.allow_live_site_origin",
]

# Typing "/" in Raven's own message box offers products of the linked site.
after_request = ["cronbi_chat.products.page.add_product_picker"]

# The OAuth client of single sign-on is made here, never by a visitor's request.
after_install = "cronbi_chat.sso.exchange.ensure_oauth_client"
# The channel structure in this repository is applied on every migrate. People come
# from the site's private setting, never from the repository.
after_migrate = [
	"cronbi_chat.sso.exchange.ensure_oauth_client",
	"cronbi_chat.setup.migrate.apply_on_migrate",
	"cronbi_chat.setup.migrate.warn_about_closed_panels",
	"cronbi_chat.setup.live_sites.apply_on_migrate",
]

doc_events = {
	# Channel membership decides who may open a panel, so adding people is guarded there.
	"Raven Channel Member": {
		"validate": "cronbi_chat.sso.membership.only_managers_add_people",
		"after_delete": "cronbi_chat.live.people.leave_conversations",
	},
	"Raven Channel": {"before_rename": "cronbi_chat.sso.membership.only_managers_rename"},
	"Raven User": {"before_rename": "cronbi_chat.sso.membership.only_managers_rename"},
	"User": {"on_update": "cronbi_chat.sso.exchange.revoke_tokens_of_disabled_user"},
}
