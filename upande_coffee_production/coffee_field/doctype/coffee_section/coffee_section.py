# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from upande_coffee_production.coffee_field.calc import block_figures

SHEET_TOLERANCE = 0.02


def compute_block_row(r):
	fig = block_figures(r.ha, r.row_spacing_m, r.tree_spacing_m, r.mature, r.young, r.infills, r.dead)
	r.update(fig)
	sheet = flt(r.sheet_potential)
	r.sheet_mismatch = 1 if sheet and abs(sheet - fig["potential"]) > SHEET_TOLERANCE * sheet else 0
	if not sheet and flt(r.sheet_per_ha) and fig["expected_per_ha"]:
		r.sheet_mismatch = 1 if abs(flt(r.sheet_per_ha) - fig["expected_per_ha"]) > SHEET_TOLERANCE * flt(r.sheet_per_ha) else 0


class CoffeeSection(Document):
	def validate(self):
		seen = set()
		for r in self.blocks:
			if r.block in seen:
				frappe.throw(_("Block {0} is listed twice.").format(r.block))
			seen.add(r.block)
			compute_block_row(r)
		self.total_ha = flt(sum(flt(r.ha) for r in self.blocks), 2)
		self.total_live = sum(cint(r.total_live) for r in self.blocks)
		self.total_potential = cint(sum(flt(r.potential) for r in self.blocks))
		self.total_dead = sum(cint(r.dead) for r in self.blocks)
		self.total_missing = sum(cint(r.missing) for r in self.blocks)
		others = frappe.db.sql(
			"""select b.block, b.parent from `tabCoffee Section Block` b
			where b.parenttype = 'Coffee Section' and b.parent != %s and b.block in %s""",
			(self.name or "", tuple(seen) or ("",)),
		)
		if others:
			frappe.throw(_("Block {0} is already in section {1}.").format(others[0][0], others[0][1]))
