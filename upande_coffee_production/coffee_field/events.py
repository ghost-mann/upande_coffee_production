"""Key coffee events: the seeded event types."""

import frappe

EVENT_TYPES = (
	("Pruning", "#8a6437", 0),
	("Weed Control", "#4d7c0f", 30),
	("Pests & Diseases", "#b91c1c", 14),
	("Feeding", "#0d9488", 60),
	("Irrigation", "#2563eb", 7),
	("Flowering", "#a8457f", 0),
)


def ensure_event_types():
	for name, colour, days in EVENT_TYPES:
		if not frappe.db.exists("Key Coffee Event Type", name):
			frappe.get_doc({"doctype": "Key Coffee Event Type", "event_type": name, "colour": colour,
							"default_interval_days": days}).insert(ignore_permissions=True)
