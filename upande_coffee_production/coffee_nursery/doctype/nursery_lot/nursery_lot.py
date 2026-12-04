# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


def consignment_varieties(name):
	rows = frappe.get_all("Seed Consignment Item", filters={"parent": name, "parenttype": "Seed Consignment"}, pluck="variety")
	return {v for v in rows if v} or {v for v in [frappe.db.get_value("Seed Consignment", name, "variety")] if v}

from upande_coffee_production.coffee_nursery.nursery import compute_lot, refresh_consignment


class NurseryLot(Document):
	def validate(self):
		for r in self.get("beds") or []:
			if not r.consignment:
				continue
			has = consignment_varieties(r.consignment)
			if has and r.variety not in has:
				frappe.throw(_("Row {0}: consignment {1} holds {2}, not {3}.").format(
					r.idx, r.consignment, ", ".join(sorted(has)), r.variety))
		compute_lot(self)

	def _consignments(self, doc=None):
		doc = doc or self
		return {r.consignment for r in doc.get("beds") or [] if r.consignment} | ({doc.consignment} if doc.consignment else set())

	def on_update(self):
		names = self._consignments()
		before = self.get_doc_before_save()
		if before:
			names |= self._consignments(before)
		for c in names:
			refresh_consignment(c)

	def on_trash(self):
		if frappe.db.exists("Seedling Dispatch Item", {"lot": self.name}):
			frappe.throw(_("Seedlings from this lot have been dispatched; close it instead of deleting."))

	def after_delete(self):
		for c in self._consignments():
			refresh_consignment(c)
