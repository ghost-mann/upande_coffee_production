# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from upande_coffee_production.coffee_nursery.nursery import pick_lot_bed, refresh_lot, refresh_reservation


class SeedlingDispatch(Document):
	def validate(self):
		need = {}
		for r in self.items:
			if cint(r.qty) <= 0:
				frappe.throw(_("Row {0}: quantity must be more than zero.").format(r.idx))
			if frappe.db.get_value("Nursery Lot", r.lot, "closed"):
				frappe.throw(_("Row {0}: lot {1} is closed.").format(r.idx, r.lot))
			want = r.variety if r.variety and not r.lot_bed else None
			if self.reservation and not want and not r.lot_bed:
				want = frappe.db.get_value("Seedling Reservation", self.reservation, "variety")
			row = pick_lot_bed(r.lot, want, r.lot_bed)
			if not row:
				frappe.throw(_("Row {0}: lot {1} has no such bed row.").format(r.idx, r.lot))
			r.lot_bed, r.variety, r.bed, r.available = row.name, row.variety, row.potting_bed or row.bed, cint(row.healthy)
			need[row.name] = need.get(row.name, 0) + cint(r.qty)
			if self.docstatus == 0 and need[row.name] > cint(row.healthy):
				frappe.throw(
					_("Lot {0} has {1} healthy {2} seedlings on {3}; {4} asked for.").format(
						r.lot, row.healthy, row.variety, r.bed, need[row.name])
				)
		self.total_qty = sum(cint(r.qty) for r in self.items)
		if self.reservation:
			res = frappe.db.get_value(
				"Seedling Reservation", self.reservation,
				["purpose", "status", "variety", "balance_qty", "recipient", "destination_block"], as_dict=True,
			)
			if res.status == "Cancelled":
				frappe.throw(_("Reservation {0} is cancelled.").format(self.reservation))
			if res.purpose != self.purpose:
				frappe.throw(_("Reservation {0} is for {1}, not {2}.").format(self.reservation, res.purpose, self.purpose))
			if res.variety:
				for r in self.items:
					if r.variety != res.variety:
						frappe.throw(_("Row {0}: reservation wants {1}, lot {2} is {3}.").format(
							r.idx, res.variety, r.lot, r.variety))
			if self.docstatus == 0 and self.total_qty > cint(res.balance_qty):
				frappe.msgprint(
					_("This sends {0} seedlings; the reservation only has {1} left to dispatch.").format(
						self.total_qty, res.balance_qty), indicator="orange", alert=True)
			self.recipient = self.recipient or res.recipient
			self.destination_block = self.destination_block or res.destination_block

	def on_submit(self):
		self._refresh()

	def on_cancel(self):
		self._refresh()

	def _refresh(self):
		for lot in {r.lot for r in self.items}:
			refresh_lot(lot)
		refresh_reservation(self.reservation)
