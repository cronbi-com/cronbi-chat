// The person's record in the desk. A chat manager closes, opens and starts accounts here.
frappe.ui.form.on("Raven User", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.type === "Bot" || !["Raven Admin", "Cronbi Chat Owner"].some((role) => frappe.user.has_role(role))) return;
		if (frm.doc.user === frappe.session.user) return;
		const call = (action) => frappe.call({ method: `cronbi_chat.accounts.${action}`, args: { user: frm.doc.user }, freeze: true });
		if (!frm.doc.enabled) {
			frm.add_custom_button(__("Open the account"), () => call("reopen").then(() => frm.reload_doc()));
			return;
		}
		frm.add_custom_button(__("Close the account"), () =>
			frappe.confirm(
				__("Close the account of {0}? The person cannot enter chat any more. The messages stay.", [frappe.utils.escape_html(frm.doc.full_name)]),
				() => call("close").then(() => frm.reload_doc())
			)
		);
		frm.add_custom_button(__("Password link"), () =>
			call("password_link").then(({ message }) => {
				if (!message) return;
				const dialog = new frappe.ui.Dialog({
					title: __("Password link"),
					fields: [
						{ fieldtype: "HTML", options: `<p>${__("Send this link to the person only. It works once, for {0} minutes.", [message.minutes])}</p>` },
						{ fieldtype: "Small Text", fieldname: "link", label: __("Link"), read_only: 1, default: message.link },
					],
					primary_action_label: __("Copy"),
					primary_action() {
						frappe.utils.copy_to_clipboard(message.link);
						dialog.hide();
					},
				});
				dialog.show();
			})
		);
	},
});
