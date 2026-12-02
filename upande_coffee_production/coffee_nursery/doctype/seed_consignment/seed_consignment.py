# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from upande_coffee_production.coffee_nursery.nursery import compute_consignment


class SeedConsignment(Document):
	def validate(self):
		compute_consignment(self)
