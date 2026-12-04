import frappe
from frappe.tests import IntegrationTestCase

from upande_coffee_production.coffee_nursery.nursery import compute_consignment

EXTRA_TEST_RECORD_DEPENDENCIES = []
IGNORE_TEST_RECORD_DEPENDENCIES = ["Warehouse", "Item", "Cost Center", "User", "Coffee Variety Protocol", "Nursery Purchase", "Key Coffee Event Type"]


class TestSeedConsignment(IntegrationTestCase):
	def test_variety_lines_total(self):
		doc = frappe.new_doc("Seed Consignment")
		doc.append("varieties", {"variety": "A", "kg_ordered": 10, "cost_per_kg": 2000, "seeds_per_kg": 3000})
		doc.append("varieties", {"variety": "B", "kg_ordered": 5, "cost_per_kg": 3000, "seeds_per_kg": 3000})
		compute_consignment(doc)
		self.assertEqual(doc.qty_kg, 15)
		self.assertEqual(doc.cost, 35000)
		self.assertEqual(doc.est_seeds, 45000)
		self.assertFalse(doc.variety)

	def test_single_line_sets_variety(self):
		doc = frappe.new_doc("Seed Consignment")
		doc.append("varieties", {"variety": "A", "kg_ordered": 4, "cost_per_kg": 2500})
		compute_consignment(doc)
		self.assertEqual(doc.variety, "A")
		self.assertEqual(doc.cost, 10000)

	def test_no_lines_keeps_old_behaviour(self):
		doc = frappe.new_doc("Seed Consignment")
		doc.update({"variety": "A", "qty_kg": 2, "seeds_per_kg": 3500, "cost": 999})
		compute_consignment(doc)
		self.assertEqual(doc.est_seeds, 7000)
		self.assertEqual(doc.cost, 999)
		self.assertEqual(doc.variety, "A")
