// Copyright (c) 2026, Upande and contributors
// For license information, please see license.txt

frappe.ui.form.on("Nursery Lot", {
	setup(frm) {
		frm.set_query("bed", "beds", () => ({ filters: { is_active: 1, bed_type: ["in", ["Seed Bed", "Potting Bed", "Hardening"]] } }));
		frm.set_query("potting_bed", "beds", () => ({ filters: { is_active: 1, bed_type: ["in", ["Potting Bed", "Hardening"]] } }));
	},
	refresh(frm) {
		if (frm.is_new() || frm.doc.closed) return;
		const next = (frm.doc.steps || []).find((r) => !r.actual_date);
		if (next) {
			frm.add_custom_button(__("{0} done today", [__(next.step)]), () => {
				frappe.model.set_value(next.doctype, next.name, "actual_date", frappe.datetime.get_today());
				frm.save();
			});
		}
		frm.add_custom_button(__("Dispatch seedlings"), () => {
			frappe.new_doc("Seedling Dispatch", {}, (d) => {
				const row = frappe.model.add_child(d, "items");
				const b = (frm.doc.beds || []).slice().sort((x, y) => y.healthy - x.healthy)[0] || {};
				row.lot = frm.doc.name;
				row.lot_bed = b.name;
				row.variety = b.variety;
				row.bed = b.potting_bed || b.bed;
				row.available = b.healthy;
			});
		}, __("Create"));
		frm.add_custom_button(__("Dashboard"), () => window.open("/coffee-nursery?tab=lots", "_blank"));
		if (frm.doc.days_behind > 0) {
			frm.dashboard.set_headline_alert(
				__("{0} days behind plan — next: {1}", [frm.doc.days_behind, frm.doc.next_step]), "orange");
		}
	},
});
frappe.ui.form.on("Nursery Lot Bed", {
	consignment(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		if (r.consignment && !frm.doc.planned_start) {
			frappe.db.get_value("Seed Consignment", r.consignment, "expected_arrival").then((x) => {
				frm.set_value("planned_start", x.message.expected_arrival);
			});
		}
	},
});
