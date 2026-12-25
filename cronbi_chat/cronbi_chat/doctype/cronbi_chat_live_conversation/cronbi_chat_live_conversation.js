// A visitor may ask for the deletion of the own texts. Only a chat manager sees the button.
frappe.ui.form.on("Cronbi Chat Live Conversation", {
	refresh(frm) {
		if (frm.doc.status === "Deleted") return;
		if (frm.doc.thread) {
			frm.add_custom_button(__("Open the conversation"), () => window.open(`/raven/threads/${encodeURIComponent(frm.doc.thread)}`, "_blank", "noopener"));
		}
		frm.add_custom_button(__("Delete the texts"), () =>
			frappe.confirm(__("Delete all texts and files of this conversation for good? Nobody can bring them back."), () =>
				frappe
					.call({ method: "cronbi_chat.live.retention.delete_now", args: { conversation: frm.doc.name }, freeze: true })
					.then(() => frm.reload_doc())
			)
		);
	},
});
