// Raven shows its "Add User" button to a System Manager only. A chat manager opens an account here.
frappe.listview_settings["Cronbi Chat Source"] = {
	onload(listview) {
		if (!frappe.user.has_role(["Raven Admin", "System Manager"])) return;
		listview.page.add_inner_button(__("Add a person to chat"), () => add_person());
		if (frappe.user.has_role("Cronbi Chat Owner")) {
			listview.page.add_inner_button(__("Connect phone notifications"), () => connect_phones());
		}
	},
};

async function add_person() {
	const workspaces = await frappe.db.get_list("Raven Workspace", {
		fields: ["name", "workspace_name"],
		order_by: "workspace_name asc",
		limit: 0,
	});
	const dialog = new frappe.ui.Dialog({
		title: __("Add a person to chat"),
		fields: [
			{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Email"), reqd: 1 },
			{ fieldname: "first_name", fieldtype: "Data", label: __("First Name"), reqd: 1 },
			{ fieldname: "last_name", fieldtype: "Data", label: __("Last Name") },
			{
				fieldname: "workspaces",
				fieldtype: "MultiCheck",
				label: __("Workspaces the person joins"),
				options: workspaces.map((row) => ({
					value: row.name,
					label: frappe.utils.escape_html(row.workspace_name || row.name),
				})),
			},
			{
				fieldname: "next",
				fieldtype: "HTML",
				options: `<p>${__("Then open the channel in Raven and add the person there.")}</p>`,
			},
		],
		primary_action_label: __("Add the person"),
		async primary_action(values) {
			dialog.disable_primary_action();
			try {
				await frappe.call({
					method: "cronbi_chat.people.invite_user",
					args: {
						email: values.email,
						first_name: values.first_name,
						last_name: values.last_name,
						workspaces: values.workspaces || [],
					},
				});
				dialog.hide();
				frappe.show_alert({ message: __("The person was added to chat."), indicator: "green" });
			} finally {
				dialog.enable_primary_action();
			}
		},
	});
	dialog.show();
}

// Raven's phone app hears only of Raven Cloud. The server registers the site and stores the keys.
function connect_phones() {
	const dialog = new frappe.ui.Dialog({
		title: __("Connect phone notifications"),
		fields: [
			{
				fieldname: "about",
				fieldtype: "HTML",
				options: `<p>${__("Copy the two keys from the API Keys page of Raven Cloud.")}</p>`,
			},
			{ fieldname: "api_key", fieldtype: "Data", label: __("API Key"), reqd: 1 },
			{ fieldname: "api_secret", fieldtype: "Data", label: __("API Secret"), reqd: 1 },
		],
		primary_action_label: __("Connect"),
		async primary_action(values) {
			dialog.disable_primary_action();
			try {
				await frappe.call({
					method: "cronbi_chat.push.raven_cloud.connect",
					args: { api_key: values.api_key, api_secret: values.api_secret },
				});
				dialog.hide();
				frappe.show_alert({ message: __("Phone notifications are connected."), indicator: "green" });
			} finally {
				dialog.enable_primary_action();
			}
		},
	});
	// Hidden like a password. Frappe's password field would send it away to measure its strength.
	dialog.get_field("api_secret").$input.attr({ type: "password", autocomplete: "new-password" });
	dialog.show();
}
