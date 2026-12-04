import os
import tempfile

import frappe
import openpyxl
from frappe.tests import IntegrationTestCase

from upande_coffee_production.coffee_field.census import apply_census, read_census
from upande_coffee_production.coffee_field.events import ensure_field_setup

IGNORE_TEST_RECORD_DEPENDENCIES = ["Warehouse", "Item", "Cost Center", "User", "Coffee Variety Protocol", "Farm", "Company"]

HEAD1 = [None, "BLOCK", "Ha", "SPACING", "SPACING", "TREES", None, "LIVE ", None, None, "DEAD ", "PRODUCTIVE \nTREES"]
HEAD2 = ["BLOCK", "Sub-BLOCK", "Ha", "SPACING (ft)", "SPACING (m)", "PER Ha\n(Actuals)", "Per Ha\n(Calculated)", "MATURE",
		 "YOUNG", "INFILLS", "DEAD ", "PRODUCTIVE \nTREES", "Total\nLive", "Block\nCapacity", "Block\nPotential",
		 "Variance\nTrees", "Age", "Variety", "Irrigation", "Conversion Cycle"]


def row(group, block, ha, sp_m, per_ha, mature, young, infills, dead, potential, variety="TESTBATIAN ", sp_ft="8x6"):
	return [group, block, ha, sp_ft, sp_m, None, per_ha, mature, young, infills, dead, None, None, None, potential,
			None, 2013, variety, "Irrigated", "3-4"]


class TestCoffeeField(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.get_all("Company", pluck="name", limit=1)[0]
		cls.abbr = frappe.db.get_value("Company", cls.company, "abbr")
		root = frappe.db.get_value("Cost Center", {"company": cls.company, "is_group": 1, "parent_cost_center": ["in", ["", None]]}, "name")
		if not frappe.db.exists("Coffee Variety Protocol", "TestBatian"):
			frappe.get_doc({"doctype": "Coffee Variety Protocol", "variety_name": "TestBatian", "trees_per_ha": 2500}).insert()
		cls.section = cls._cc("TSECTION Z", root, 1)
		cls.blocks = {}
		for b in ("TZ7", "TZH4"):
			cls.blocks[b] = cls._cc(b, cls.section, 0)
			if not frappe.db.exists("Warehouse", cls.blocks[b]):
				wh = frappe.get_doc({"doctype": "Warehouse", "warehouse_name": b, "company": cls.company})
				wh.flags.ignore_mandatory = True  # site custom fields (e.g. a required farm) are not ours to fill
				wh.insert()
		ensure_field_setup()
		s = frappe.get_doc("Coffee Field Settings")
		s.append("variety_aliases", {"alias": "TESTBATIAN", "variety": "TestBatian"})
		s.save()
		if not frappe.db.exists("Coffee Section", cls.section):
			frappe.get_doc({"doctype": "Coffee Section", "cost_center": cls.section, "section_name": "Section Z"}).insert()

	@classmethod
	def _cc(cls, name, parent, is_group):
		full = f"{name} - {cls.abbr}"
		if not frappe.db.exists("Cost Center", full):
			frappe.get_doc({"doctype": "Cost Center", "cost_center_name": name, "parent_cost_center": parent,
							"is_group": is_group, "company": cls.company}).insert()
		return full

	def _book(self, rows):
		d = tempfile.mkdtemp()
		p = os.path.join(d, "census.xlsx")
		wb = openpyxl.Workbook()
		ws = wb.active
		ws.title = " 2026 Census"
		ws.append([None, "ENDEBESS COFFEE TREES POPULATION"])
		ws.append(HEAD1)
		ws.append(HEAD2)
		for r in rows:
			ws.append(r)
		ws.append([None, "GT", 295.21])
		ws.append(row("Z", "TZ7", 1, "2.4x1.8", 1, 1, 1, 1, 1, 1))  # after GT: never read
		wb.save(p)
		return p

	def _rows(self):
		return [
			row("Z", "TZ7", 7.54, "2.4x1.8", 2314.8148, 13032, 1239, 1098, 1095, 17453.7),
			row("Z", "TZH4", 4.53, "2.4x1.8", 2057.6132, 1136, None, None, 1033, 9320.99),
			["Z", "TZ3 Ex", "1.14 ha?", 2575, "2.4X1.8", "8x6", 2314.81, 1681, 203, 306, 191],  # Ha not a number
			row("Z", "ZZ9", 1.0, "2.4x1.8", 2314.81, 10, 0, 0, 0, 2314.81),  # no such warehouse
		]

	def test_census_import(self):
		rows, problems = read_census(self._book(self._rows()), " 2026 Census")
		self.assertEqual([r["block"] for r in rows], ["TZ7", "TZH4", "ZZ9"])
		self.assertTrue(any("TZ3 Ex" in p for p in problems))
		imported, log = apply_census(rows, "2025-04-01")
		self.assertEqual(imported, 2)
		self.assertTrue(any("ZZ9" in line and "no Warehouse" in line for line in log))
		sec = frappe.get_doc("Coffee Section", self.section)
		d7 = next(r for r in sec.blocks if r.block == self.blocks["TZ7"])
		self.assertEqual(d7.total_live, 15369)
		self.assertEqual(d7.missing, 2085)
		self.assertEqual(d7.variety, "TestBatian")
		self.assertFalse(d7.sheet_mismatch)
		h4 = next(r for r in sec.blocks if r.block == self.blocks["TZH4"])
		self.assertTrue(h4.sheet_mismatch)  # sheet used 2.7 x 1.8 for a 2.4 x 1.8 block
		self.assertTrue(any("TZH4" in line and "differs" in line for line in log))
		prof = frappe.get_doc("Coffee Block Profile", {"block": self.blocks["TZ7"]})
		self.assertEqual(prof.effective_trees, 15369)
		self.assertEqual(prof.area_ha, 7.54)
		# a second census replaces the counts, it does not add to them
		again = self._rows()
		again[0][7] = 14000
		rows, _ = read_census(self._book(again), " 2026 Census")
		apply_census(rows, "2026-04-01")
		sec = frappe.get_doc("Coffee Section", self.section)
		d7 = [r for r in sec.blocks if r.block == self.blocks["TZ7"]]
		self.assertEqual(len(d7), 1)
		self.assertEqual(d7[0].mature, 14000)
		self.assertEqual(d7[0].total_live, 16337)

	def test_berry_estimate_doc(self):
		doc = frappe.get_doc({"doctype": "Coffee Berry Estimate", "block": self.blocks["TZ7"], "trees_per_ha": 2000,
							  "total_live": 10000, "berries_per_kg": 550})
		doc.insert()
		self.assertEqual(len(doc.trees), 40)
		for r in doc.trees:
			r.update({"primaries": 10, "secondaries": 3, "clusters": 4, "berries_per_cluster": 5})
		doc.save()
		self.assertEqual(doc.avg_berries_per_tree, 600)
		self.assertEqual(doc.kg_block, 10909.09)
		self.assertEqual(doc.trees_counted, 40)

	def test_stage_check_must_total_100(self):
		bad = frappe.get_doc({"doctype": "Coffee Stage Check", "block": self.blocks["TZ7"], "check_date": "2026-01-01",
							  "flowering": 50, "pin_head": 30})
		self.assertRaises(frappe.ValidationError, bad.insert)
		bad.pre_flower = 20
		bad.insert()
