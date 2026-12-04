frappe.ui.form.on("Coffee Census Import", {
	refresh(frm) {
		if (frm.is_new() || !frm.doc.census_file) return;
		frm.add_custom_button(__(frm.doc.status === "Imported" ? "Import again" : "Import census"), () =>
			frm.call("run_import").then(() => frm.reload_doc()), null).addClass("btn-primary");
	},
});
