# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class CoffeeCensusImport(Document):
	@frappe.whitelist()
	def run_import(self):
		from upande_coffee_production.coffee_field.census import import_census

		frappe.only_for(("System Manager", "Coffee Harvest Manager"))
		return import_census(self)
