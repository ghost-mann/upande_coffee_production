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


VARIETY_ALIASES = (
	("BATIAN", "Batian"), ("BATIANS", "Batian"), ("RUIRU 11", "Ruiru 11"), ("SL28", "SL28"),
	("GEISHA", "Geisha"), ("B.MOUNT", "Blue Mountain"), ("BLUE MOUNTAIN", "Blue Mountain"),
)


def ensure_field_setup():
	"""Event types, and settings defaults the first time: berries per kg, the
	rain farm and sections parent where this site has them, stage lengths per
	variety, and the census's spellings of the varieties."""
	ensure_event_types()
	s = frappe.get_doc("Coffee Field Settings")
	changed = False
	if not s.berries_per_kg_cherry:
		s.berries_per_kg_cherry, changed = 550, True
	if not s.rain_farm and frappe.db.exists("DocType", "Farm") and frappe.db.exists("Farm", "Endebess"):
		s.rain_farm, changed = "Endebess", True
	if not s.sections_parent_cost_center:
		cc = frappe.db.get_value("Cost Center", {"name": ["like", "Production Endebess%"], "is_group": 1}, "name")
		if cc:
			s.sections_parent_cost_center, changed = cc, True
	varieties = frappe.get_all("Coffee Variety Protocol", pluck="name")
	have = {r.variety for r in s.stage_lengths}
	for v in varieties:
		if v not in have:
			s.append("stage_lengths", {"variety": v, "flowering": 14, "pin_head": 56, "bean_expansion": 126,
									   "hardening": 196, "ripening": 259})
			changed = True
	known = {r.alias.strip().casefold() for r in s.variety_aliases}
	lower = {v.casefold(): v for v in varieties}
	for alias, target in VARIETY_ALIASES:
		v = lower.get(target.casefold())
		if v and alias.casefold() not in known:
			s.append("variety_aliases", {"alias": alias, "variety": v})
			changed = True
	if changed:
		s.flags.ignore_permissions = True
		s.save()
