"""Copy upande_coffee's Coffee Flowering Events into Key Coffee Events (type Flowering) once.

The stage clock reads Key Coffee Events only. The originals are kept; each copy
remembers its source, so running again copies nothing twice."""

import frappe

from upande_coffee_production.coffee_field.events import ensure_event_types


def execute():
	if not frappe.db.table_exists("Coffee Flowering Event"):
		return
	ensure_event_types()
	done = set(frappe.get_all("Key Coffee Event", filters={"source_flowering_event": ["is", "set"]}, pluck="source_flowering_event"))
	for f in frappe.get_all("Coffee Flowering Event", fields=["name", "block", "flowering_date", "intensity", "pct_of_block", "notes"]):
		if f.name in done or not f.flowering_date:
			continue
		frappe.get_doc({
			"doctype": "Key Coffee Event", "event_type": "Flowering", "block": f.block,
			"planned_date": f.flowering_date, "done_date": f.flowering_date, "intensity": f.intensity,
			"pct_of_block": f.pct_of_block, "notes": f.notes, "source_flowering_event": f.name,
		}).insert(ignore_permissions=True)
