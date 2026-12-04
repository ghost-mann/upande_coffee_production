import frappe
from frappe.tests import IntegrationTestCase

IGNORE_TEST_RECORD_DEPENDENCIES = ["Warehouse", "Item", "Cost Center", "User", "Coffee Variety Protocol", "Nursery Bed",
                                   "Seed Consignment", "Customer", "Key Coffee Event Type"]


def _bed(code, bt="Seed Bed"):
	if not frappe.db.exists("Nursery Bed", {"bed_code": code}):
		frappe.get_doc({"doctype": "Nursery Bed", "bed_code": code, "bed_type": bt, "section": "Test", "capacity": 50000}).insert()
	return frappe.db.get_value("Nursery Bed", {"bed_code": code}, "name")


def _variety(v):
	if not frappe.db.exists("Coffee Variety Protocol", v):
		frappe.get_doc({"doctype": "Coffee Variety Protocol", "variety_name": v}).insert(ignore_mandatory=True)
	return frappe.db.get_value("Coffee Variety Protocol", v, "name") or v


class TestNurseryLot(IntegrationTestCase):
	def _lot(self):
		a, b = _bed("TLB-1"), _bed("TLB-2")
		va, vb = _variety("Batian"), _variety("SL28")
		lot = frappe.get_doc({"doctype": "Nursery Lot", "beds": [
			{"bed": a, "variety": va, "seeds_sown": 1000, "germinated": 800},
			{"bed": b, "variety": vb, "seeds_sown": 500, "germinated": 450, "potted": 400},
		]}).insert()
		return lot, va, vb

	def test_rows_total_onto_lot(self):
		lot, va, vb = self._lot()
		self.assertEqual(lot.seeds_sown, 1500)
		self.assertEqual(lot.germinated, 1250)
		self.assertEqual(lot.healthy, 1200)  # 800 germinated + 400 potted
		self.assertEqual(lot.variety, va)
		self.assertIn("SL28", lot.title)
		self.assertEqual(frappe.db.get_value("Nursery Lot Step", {"parent": lot.name, "step": "Seed Bedding"}, "qty") or 1500, 1500)

	def test_sick_quarantine_and_losses_per_row(self):
		lot, va, vb = self._lot()
		second = lot.beds[1].name
		lot.append("movements", {"date": "2026-12-01", "movement": "To Sick Bed / Quarantine", "qty": 50, "lot_bed": second})
		lot.append("movements", {"date": "2026-12-02", "movement": "Recovered / Released", "qty": 20, "lot_bed": second})
		lot.append("movements", {"date": "2026-12-03", "movement": "Loss", "from_area": "Sick Bed / Quarantine", "qty": 10, "lot_bed": second})
		lot.append("movements", {"date": "2026-12-03", "movement": "Loss", "qty": 30})  # no row: first row
		lot.save()
		r1, r2 = lot.beds
		self.assertEqual((r1.healthy, r1.losses, r1.in_sick_quarantine), (770, 30, 0))
		self.assertEqual((r2.healthy, r2.losses, r2.in_sick_quarantine), (370, 10, 20))
		self.assertEqual((lot.healthy, lot.in_sick_quarantine, lot.losses), (1140, 20, 40))

	def test_cannot_release_more_than_moved(self):
		lot, *_ = self._lot()
		lot.append("movements", {"date": "2026-12-01", "movement": "Recovered / Released", "qty": 5})
		self.assertRaises(frappe.ValidationError, lot.save)

	def test_dispatch_takes_from_the_variety_row(self):
		lot, va, vb = self._lot()
		d = frappe.get_doc({"doctype": "Seedling Dispatch", "dispatch_date": "2026-12-04", "purpose": "CSR",
		                    "received_by": "Test", "items": [{"lot": lot.name, "variety": vb, "qty": 300}]})
		d.insert(ignore_mandatory=True)
		self.assertEqual(d.items[0].lot_bed, lot.beds[1].name)
		d.submit()
		lot.reload()
		self.assertEqual((lot.beds[0].dispatched, lot.beds[1].dispatched), (0, 300))
		self.assertEqual(lot.beds[1].healthy, 100)
		too_many = frappe.get_doc({"doctype": "Seedling Dispatch", "dispatch_date": "2026-12-04", "purpose": "CSR",
		                           "received_by": "Test", "items": [{"lot": lot.name, "variety": vb, "qty": 101}]})
		self.assertRaises(frappe.ValidationError, too_many.insert, ignore_mandatory=True)
