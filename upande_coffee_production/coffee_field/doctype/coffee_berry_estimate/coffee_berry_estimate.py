# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt

from upande_coffee_production.coffee_field.calc import berry_estimate, tree_berries

GROUPS, TREES_PER_GROUP = 10, 4


def block_census_row(block):
	rows = frappe.get_all(
		"Coffee Section Block", filters={"block": block, "parenttype": "Coffee Section"},
		fields=["ha", "actual_per_ha", "total_live"], limit=1,
	)
	return rows[0] if rows else None


class CoffeeBerryEstimate(Document):
	def onload(self):
		if self.is_new() and not self.trees:
			self.lay_out_trees()

	def before_insert(self):
		if not self.trees:
			self.lay_out_trees()

	def lay_out_trees(self):
		for g in range(1, GROUPS + 1):
			for t in range(1, TREES_PER_GROUP + 1):
				self.append("trees", {"group": g, "tree_no": t})

	def validate(self):
		if self.block and not (flt(self.trees_per_ha) and cint(self.total_live)):
			row = block_census_row(self.block)
			if row:
				self.ha = self.ha or row.ha
				self.trees_per_ha = self.trees_per_ha or row.actual_per_ha
				self.total_live = self.total_live or row.total_live
		if not flt(self.berries_per_kg):
			self.berries_per_kg = flt(frappe.db.get_single_value("Coffee Field Settings", "berries_per_kg_cherry")) or 550
		trees = [r.as_dict() for r in self.trees]
		for r in self.trees:
			r.berries = tree_berries(r.as_dict())
		e = berry_estimate(trees, self.trees_per_ha, self.total_live, self.berries_per_kg)
		self.trees_counted = len([r for r in self.trees if r.berries])
		self.avg_berries_per_tree = e["avg_per_tree"]
		self.berries_per_ha = e["berries_per_ha"]
		self.berries_block = e["berries_block"]
		self.kg_per_ha = e["kg_per_ha"]
		self.kg_block = e["kg_block"]
		self.group_averages = ", ".join(f"G{g}: {v:,.0f}" for g, v in e["group_avgs"].items())
