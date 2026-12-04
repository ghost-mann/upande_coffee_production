import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from upande_coffee_production.coffee_field.doctype.key_coffee_event.key_coffee_event import event_status, mark_overdue
from upande_coffee_production.coffee_field.events import ensure_event_types

EXTRA_TEST_RECORD_DEPENDENCIES = []
IGNORE_TEST_RECORD_DEPENDENCIES = ["Warehouse", "Item", "Cost Center", "User", "Coffee Variety Protocol", "Nursery Purchase", "Key Coffee Event Type"]


class TestKeyCoffeeEvent(IntegrationTestCase):
	def setUp(self):
		ensure_event_types()

	def _event(self, **kw):
		d = {"doctype": "Key Coffee Event", "event_type": "Feeding", "planned_date": nowdate()}
		d.update(kw)
		return frappe.get_doc(d).insert()

	def test_status(self):
		self.assertEqual(event_status(add_days(nowdate(), -1), None), "Overdue")
		self.assertEqual(event_status(add_days(nowdate(), 3), None), "Planned")
		self.assertEqual(event_status(add_days(nowdate(), -1), nowdate()), "Done")

	def test_repeat_creates_following_events(self):
		ev = self._event(repeat_every_days=7, repeat_until=add_days(nowdate(), 21))
		kids = frappe.get_all("Key Coffee Event", filters={"repeat_of": ev.name}, pluck="planned_date", order_by="planned_date")
		self.assertEqual([str(d) for d in kids], [add_days(nowdate(), n) for n in (7, 14, 21)])

	def test_breakdown_total_and_overdue(self):
		ev = self._event(planned_date=add_days(nowdate(), 2), breakdown=[{"activity": "Spray", "cost": 1500}, {"activity": "Labour", "cost": 500}])
		self.assertEqual(ev.total_cost, 2000)
		frappe.db.set_value("Key Coffee Event", ev.name, "planned_date", add_days(nowdate(), -2))
		mark_overdue()
		self.assertEqual(frappe.db.get_value("Key Coffee Event", ev.name, "status"), "Overdue")
