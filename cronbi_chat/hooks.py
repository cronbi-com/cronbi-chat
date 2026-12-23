app_name = "cronbi_chat"
app_title = "Cronbi Chat"
app_publisher = "Cronbi"
app_description = "Raven üzerinde çalışan ekip sohbeti, CRM köprüsü ve AI katmanı"
app_license = "MIT"

required_apps = ["frappe/raven"]

# These two are logs. They must not block deleting a channel in Raven.
ignore_links_on_delete = ["Cronbi Chat Event", "Cronbi Chat Ticket Thread", "Cronbi Chat SSO Code"]

# A panel on another address may call this site only if it belongs to a source.
before_request = [
	"cronbi_chat.sso.cors.allow_source_origin",
	"cronbi_chat.sso.guard.restrict_sso_token",
]

# The OAuth client of single sign-on is made here, never by a visitor's request.
after_install = "cronbi_chat.sso.exchange.ensure_oauth_client"
after_migrate = ["cronbi_chat.sso.exchange.ensure_oauth_client"]

doc_events = {
	"User": {"on_update": "cronbi_chat.sso.exchange.revoke_tokens_of_disabled_user"},
}
