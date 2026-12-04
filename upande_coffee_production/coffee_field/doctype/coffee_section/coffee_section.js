frappe.ui.form.on("Coffee Section", {
	refresh(frm) {
		frm.add_custom_button(__("Load sections from cost centers"), () =>
			frappe.call("upande_coffee_production.coffee_field.sections.load_sections").then((r) => {
				frappe.show_alert(__("{0} sections, {1} blocks added", [r.message.sections, r.message.blocks]));
				frm.reload_doc();
			}));
	},
});
frappe.ui.form.on("Coffee Section Block", {
	block(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.block) return;
		frappe.db.get_value("Coffee Block Profile", { block: row.block }, ["area_ha", "variety_protocol"]).then((r) => {
			const p = r.message || {};
			if (p.area_ha && !row.ha) frappe.model.set_value(cdt, cdn, "ha", p.area_ha);
			if (p.variety_protocol && !row.variety) frappe.model.set_value(cdt, cdn, "variety", p.variety_protocol);
		});
	},
});
