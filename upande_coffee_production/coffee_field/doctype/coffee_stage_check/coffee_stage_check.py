# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from upande_coffee_production.coffee_field.calc import FIELD_OF


class CoffeeStageCheck(Document):
	def validate(self):
		self.total_pct = flt(sum(flt(self.get(f)) for f in FIELD_OF.values()), 1)
		if abs(self.total_pct - 100) > 0.5:
			frappe.throw(_("The stages add up to {0}%; they must add up to 100%.").format(self.total_pct))

	def as_mix(self):
		return {stage: flt(self.get(f)) for stage, f in FIELD_OF.items()}
