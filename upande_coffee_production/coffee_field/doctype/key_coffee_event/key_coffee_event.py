# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, getdate, nowdate

MAX_REPEATS = 104


def event_status(planned_date, done_date, today=None):
	if done_date:
		return "Done"
	if planned_date and getdate(planned_date) < getdate(today or nowdate()):
		return "Overdue"
	return "Planned"


class KeyCoffeeEvent(Document):
	def validate(self):
		if self.repeat_until and self.planned_date and getdate(self.repeat_until) < getdate(self.planned_date):
			frappe.throw(_("Repeat until is before the planned date."))
		if self.repeat_every_days and self.repeat_every_days < 1:
			frappe.throw(_("Repeat every must be at least 1 day."))
		self.status = event_status(self.planned_date, self.done_date)
		self.total_cost = flt(sum(flt(r.cost) for r in self.breakdown), 2)

	def after_insert(self):
		"""A repeating event lays out its following planned dates once, when it is created."""
		if self.repeat_of or not (self.repeat_every_days and self.repeat_until):
			return
		day, made = add_days(self.planned_date, self.repeat_every_days), 0
		while getdate(day) <= getdate(self.repeat_until) and made < MAX_REPEATS:
			nxt = frappe.copy_doc(self)
			nxt.update({"planned_date": day, "done_date": None, "done_by": None, "repeat_of": self.name,
						"repeat_every_days": 0, "repeat_until": None})
			nxt.insert(ignore_permissions=True)
			day, made = add_days(day, self.repeat_every_days), made + 1


def mark_overdue():
	"""Daily: planned events whose date has passed become Overdue, so list filters show them."""
	frappe.db.sql(
		"""update `tabKey Coffee Event` set status = 'Overdue'
		where status = 'Planned' and done_date is null and planned_date < %s""",
		nowdate(),
	)
