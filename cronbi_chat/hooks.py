app_name = "cronbi_chat"
app_title = "Cronbi Chat"
app_publisher = "Cronbi"
app_description = "Raven üzerinde çalışan ekip sohbeti, CRM köprüsü ve AI katmanı"
app_license = "MIT"

required_apps = ["frappe/raven"]

# These are logs. They must not block deleting a channel or a person in Raven.
ignore_links_on_delete = [
	"Cronbi Chat Event",
	"Cronbi Chat Ticket Thread",
	"Cronbi Chat SSO Code",
	"Cronbi Chat Live Conversation",
	"Cronbi Chat Live Message",
	"Cronbi Chat Push Subscription",
	"Cronbi Chat Team",
	"Cronbi Chat Team Member",
]

# A panel on another address may call this site only if it belongs to a source.
before_request = [
	"cronbi_chat.sso.cors.allow_source_origin",
	"cronbi_chat.sso.guard.restrict_sso_token",
	"cronbi_chat.live.cors.allow_live_site_origin",
]

# Raven's own page gets the product picker of "/", the switch for notifications and pull to refresh.
after_request = ["cronbi_chat.raven_page.add_scripts"]

# The OAuth client of single sign-on is made here, never by a visitor's request.
after_install = [
	"cronbi_chat.owner.ensure_role",
	"cronbi_chat.sso.exchange.ensure_oauth_client",
	"cronbi_chat.push.subscriptions.ensure_keys",
	"cronbi_chat.setup.brand.apply_on_migrate",
]
# The channel structure in this repository is applied on every migrate. People come
# from the site's private setting, never from the repository.
after_migrate = [
	"cronbi_chat.owner.ensure_role",
	"cronbi_chat.sso.exchange.ensure_oauth_client",
	"cronbi_chat.push.subscriptions.ensure_keys",
	"cronbi_chat.setup.migrate.apply_on_migrate",
	"cronbi_chat.setup.migrate.warn_about_closed_panels",
	"cronbi_chat.setup.live_sites.apply_on_migrate",
	"cronbi_chat.live.retention.apply_on_migrate",
	"cronbi_chat.antivirus.tell_state",
	"cronbi_chat.setup.brand.apply_on_migrate",
	"cronbi_chat.link_previews.hide_old_ones",
]

# The site holds nothing but chat, so its bare address opens Raven. 302: a browser must not keep it for ever.
website_redirects = [{"source": "/", "target": "/raven", "redirect_http_status": 302}]
# The frames of all mails in templates/emails use this. They carry the logo and fetch nothing.
jinja = {"methods": ["cronbi_chat.setup.mail.without_remote_content"]}
# The logo leaves as a part of the mail (cid), not as data in the HTML. Outlook warns about data.
make_email_body_message = "cronbi_chat.setup.mail.attach_pictures"
# After signing in as well. A manager opens /desk by typing it.
role_home_page = {"Raven User": "raven"}
# Raven's "add people" window works for a chat manager too.
override_whitelisted_methods = {
	"raven.api.raven_users.invite_user": "cronbi_chat.people.invite_user",
	# A person who still writes the former address gets the mail too.
	"frappe.core.doctype.user.user.reset_password": "cronbi_chat.sign_in_mail.reset_password",
	"frappe.www.login.send_login_link": "cronbi_chat.sign_in_mail.send_login_link",
}

# Buttons that close, open and start an account, on the person's record.
doctype_js = {"Raven User": "public/yonetim/raven_user.js"}

# Every app's answer must be yes. Raven's own rules stay in force.
has_permission = {
	"Raven Channel": "cronbi_chat.owner.may",
	"Raven Workspace": "cronbi_chat.owner.may",
	"Raven Message": "cronbi_chat.live.retention.may_delete_message",
}

extend_doctype_class = {
	# A file is scanned for viruses before it is stored. The site config names the scanner.
	"File": ["cronbi_chat.antivirus.ScannedFile"],
	# A link in a message has no preview card.
	"Raven Message": ["cronbi_chat.link_previews.MessageWithoutPreview"],
}

doc_events = {
	# Channel membership decides who may open a panel, so adding people is guarded there.
	"Raven Channel Member": {
		"validate": "cronbi_chat.sso.membership.only_managers_add_people",
		"after_delete": "cronbi_chat.thread_people.leave_threads",
	},
	"Raven Channel": {
		"before_insert": "cronbi_chat.owner.only_owner_opens",
		"validate": "cronbi_chat.owner.kind_stays",
		"before_rename": "cronbi_chat.sso.membership.only_managers_rename",
	},
	"Raven Message": {
		"before_validate": "cronbi_chat.teams.mark",
		"after_insert": "cronbi_chat.push.sender.on_message",
		"on_update": "cronbi_chat.teams.bring_into_thread",
	},
	"Raven Workspace": {"before_insert": "cronbi_chat.owner.only_owner_opens"},
	"Raven User": {
		"before_rename": "cronbi_chat.sso.membership.only_managers_rename",
		"after_delete": "cronbi_chat.teams.forget_person",
	},
	"User": {"on_update": "cronbi_chat.sso.exchange.revoke_tokens_of_disabled_user"},
}
