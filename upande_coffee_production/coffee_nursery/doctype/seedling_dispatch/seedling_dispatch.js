// Copyright (c) 2026, Upande and contributors
// For license information, please see license.txt

frappe.ui.form.on("Seedling Dispatch", {
	setup(frm) {
		frm.set_query("reservation", () => ({
			filters: {
				status: ["in", ["Reserved", "Partly Dispatched"]],
				...(frm.doc.purpose ? { purpose: frm.doc.purpose } : {}),
			},
		}));
		frm.set_query("lot", "items", () => ({
			query: "upande_coffee_production.coffee_nursery.nursery.lots_with_stock",
			filters: frm.__res_variety ? { variety: frm.__res_variety } : {},
		}));
	},
	refresh(frm) {
		frm.trigger("reservation");
	},
	reservation(frm) {
		frm.__res_variety = null;
		if (!frm.doc.reservation) return;
		frappe.db.get_value("Seedling Reservation", frm.doc.reservation, ["purpose", "variety", "balance_qty"]).then((r) => {
			const m = r.message || {};
			frm.__res_variety = m.variety || null;
			if (m.purpose && frm.doc.docstatus === 0 && frm.doc.purpose !== m.purpose) frm.set_value("purpose", m.purpose);
			if (frm.doc.docstatus === 0) frm.set_intro(__("Reservation still to dispatch: {0} seedlings", [m.balance_qty]), "blue");
		});
	},
});
frappe.ui.form.on("Seedling Dispatch Item", {
	lot(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		r.lot_bed = null;
		if (!r.lot) return;
		frappe.call("upande_coffee_production.coffee_nursery.nursery.lot_beds", { lot: r.lot }).then((x) => {
			const rows = (x.message || []).filter((b) => !frm.__res_variety || b.variety === frm.__res_variety);
			const pick = rows.sort((a, b) => b.healthy - a.healthy)[0];
			if (!pick) return;
			frappe.model.set_value(cdt, cdn, { variety: pick.variety, lot_bed: pick.name, bed: pick.potting_bed || pick.bed, available: pick.healthy });
		});
	},
	variety(frm, cdt, cdn) {
		const r = locals[cdt][cdn];
		if (!r.lot || !r.variety) return;
		frappe.call("upande_coffee_production.coffee_nursery.nursery.lot_beds", { lot: r.lot }).then((x) => {
			const pick = (x.message || []).filter((b) => b.variety === r.variety).sort((a, b) => b.healthy - a.healthy)[0];
			if (pick) frappe.model.set_value(cdt, cdn, { lot_bed: pick.name, bed: pick.potting_bed || pick.bed, available: pick.healthy });
		});
	},
	qty: (frm) => frm.set_value("total_qty", (frm.doc.items || []).reduce((s, r) => s + cint(r.qty), 0)),
});
