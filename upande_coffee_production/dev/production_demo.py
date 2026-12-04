# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""Demo data for field production, for a bench site only.

	bench --site webstore.localhost execute upande_coffee_production.dev.production_demo.run
	bench --site webstore.localhost execute upande_coffee_production.dev.production_demo.clear

It makes two demo sections (group cost centers "DEMO SECTION A/B") holding
eight existing block warehouses, with census counts; a season and its budget;
key coffee events around today; flowerings about five and seven months ago so
the stages page has a crop moving through; one stage check; and a 40-tree berry
estimate on three blocks. Every record carries "[demo]" in its notes (sections
and cost centers in their names) and `clear` removes only those.

Picked and harvested figures come from whatever Harvest Logs and Harvest
Pickups the site already has; the demo does not invent harvest records.
"""

import random

import frappe
from frappe.utils import add_days, flt, get_first_day, getdate, nowdate

from upande_coffee_production.coffee_field.census import update_block_profile
from upande_coffee_production.coffee_field.events import ensure_field_setup

ALLOWED = ("webstore.localhost", "webstore-test.localhost", "kaitet.local")
TAG = "[demo]"
SEASON = "Main Crop (demo)"
SECTIONS = ("DEMO SECTION A", "DEMO SECTION B")

# section, block, variety, ha, row m, tree m, mature, young, infills, dead, year planted, irrigated, cycle
BLOCKS = [
	(0, "BLOCK BLK 2 - KL", "Batian", 4.2, 2.4, 1.8, 8400, 310, 260, 420, "2014", 1, "3-4"),
	(0, "BLOCK BLK 3 - KL", "Ruiru 11", 3.6, 2.4, 1.8, 7350, 120, 180, 510, "2012", 0, "2-3"),
	(0, "BLOCK BLK 4 - KL", "SL28", 5.1, 2.7, 2.7, 6120, 240, 150, 380, "OLD", 0, "4-5"),
	(0, "BLOCK BLK 5 - KL", "SL28", 2.8, 2.7, 1.8, 4210, 90, 70, 330, "OLD", 0, "1-2"),
	(1, "AIRSTRIP BLK 1 - KL", "Batian", 6.0, 2.4, 1.8, 12100, 480, 610, 900, "2016", 1, "3-4"),
	(1, "AIRSTRIP BLK 2 - KL", "Batian", 3.9, 2.4, 1.8, 6050, 820, 560, 1140, "2013", 0, "2-3"),
	(1, "AIRSTRIP BLK 3 - KL", "Ruiru 11", 4.7, 2.7, 1.8, 7900, 410, 260, 520, "2015", 0, "4-5"),
	(1, "AIRSTRIP BLK 4 - KL", "Batian", 2.4, 2.4, 1.8, 0, 4980, 0, 120, "2022", 1, "YOUNG"),
]
# event type, block index (None = whole section 0), days from today, done?, breakdown rows
EVENTS = [
	("Pruning", 2, -40, True, [("Stumping", None, 0, "", 6, 9000)]),
	("Weed Control", None, -18, True, [("Slashing", None, 0, "", 12, 7200), ("Glyphosate", None, 3, "L/ha", 2, 5400)]),
	("Feeding", 0, -6, False, [("NPK 17:17:17", None, 200, "kg/ha", 3, 46000)]),
	("Pests & Diseases", 4, -3, False, [("Copper spray against CBD", None, 7, "kg/ha", 2, 12500)]),
	("Irrigation", 4, 2, False, [("Drip, 4 hours", None, 0, "", 1, 0)]),
	("Pests & Diseases", 5, 9, False, [("Antestia scouting and spot spray", None, 0, "", 1, 1800)]),
	("Feeding", 6, 16, False, [("CAN top dressing", None, 150, "kg/ha", 2, 21000)]),
	("Weed Control", None, 26, False, [("Slashing", None, 0, "", 12, 7200)]),
	("Pruning", 7, 41, False, [("Shaping young trees", None, 0, "", 4, 4800)]),
]


def _guard():
	if frappe.local.site not in ALLOWED:
		frappe.throw(f"production_demo only runs on {', '.join(ALLOWED)}")


def _abbr():
	return frappe.db.get_value("Company", {"abbr": "KL"}, "abbr") or frappe.db.get_value(
		"Company", frappe.get_all("Company", pluck="name", limit=1)[0], "abbr"
	)


def clear():
	_guard()
	for dt in ("Key Coffee Event", "Coffee Stage Check", "Coffee Berry Estimate", "Coffee Budget", "Coffee Block Profile",
			   # the earlier demo's records in upande_coffee's doctypes
			   "Coffee Crop Loss", "Coffee Picking Round", "Coffee Production Forecast", "Coffee Ripeness Observation",
			   "Coffee Berry Sample", "Coffee Cherry Weight Sample", "Coffee Flowering Event", "Coffee Rainfall Log"):
		if not frappe.db.table_exists(dt):
			continue
		meta = frappe.get_meta(dt)
		for name in frappe.get_all(dt, filters={"notes": ("like", f"%{TAG}%")}, pluck="name"):
			for t in meta.get_table_fields():
				frappe.db.delete(t.options, {"parent": name, "parenttype": dt})
			frappe.db.delete(dt, {"name": name})
	abbr = _abbr()
	for s in SECTIONS:
		cc = f"{s} - {abbr}"
		frappe.db.delete("Coffee Section Block", {"parent": cc, "parenttype": "Coffee Section"})
		frappe.db.delete("Coffee Section", {"name": cc})
		if frappe.db.exists("Cost Center", cc):
			frappe.delete_doc("Cost Center", cc, ignore_permissions=True, force=True)
	if frappe.db.exists("Coffee Season", SEASON):
		frappe.db.delete("Coffee Season", {"name": SEASON})
	frappe.db.commit()


def _ins(doc):
	doc.setdefault("notes", TAG)
	d = frappe.get_doc(doc)
	d.flags.ignore_permissions = True
	d.insert()
	return d


def _section_cc(name, abbr):
	full = f"{name} - {abbr}"
	if not frappe.db.exists("Cost Center", full):
		company = frappe.db.get_value("Company", {"abbr": abbr}, "name")
		root = frappe.db.get_value("Cost Center", {"company": company, "is_group": 1, "parent_cost_center": ["in", ["", None]]}, "name")
		cc = frappe.get_doc({"doctype": "Cost Center", "cost_center_name": name, "parent_cost_center": root,
							 "is_group": 1, "company": company})
		cc.flags.ignore_permissions = True
		cc.insert()
	return full


def run():
	_guard()
	random.seed(11)
	clear()
	ensure_field_setup()
	today = getdate(nowdate())
	missing = [b[1] for b in BLOCKS if not frappe.db.exists("Warehouse", b[1])]
	missing += [b[2] for b in BLOCKS if not frappe.db.exists("Coffee Variety Protocol", b[2])]
	if missing:
		frappe.throw(f"Missing on this site: {', '.join(sorted(set(missing)))}")
	# a block can sit in one section only: take the demo blocks out of any other
	for b in BLOCKS:
		frappe.db.delete("Coffee Section Block", {"block": b[1], "parenttype": "Coffee Section"})

	# 1. sections with their census
	abbr = _abbr()
	sections = []
	for i, name in enumerate(SECTIONS):
		cc = _section_cc(name, abbr)
		rows = [{"block": b[1], "variety": b[2], "ha": b[3], "row_spacing_m": b[4], "tree_spacing_m": b[5], "mature": b[6],
				 "young": b[7], "infills": b[8], "dead": b[9], "year_planted": b[10], "irrigated": b[11], "cycle_year": b[12],
				 "census_date": f"{today.year}-04-01"} for b in BLOCKS if b[0] == i]
		sec = frappe.get_doc({"doctype": "Coffee Section", "cost_center": cc, "section_name": f"Section {'AB'[i]} (demo)",
							  "farm": frappe.db.get_single_value("Coffee Field Settings", "rain_farm"),
							  "blocks": rows, "notes": TAG})
		sec.flags.ignore_permissions = True
		sec.insert()
		sections.append(sec)
		log = []
		for r in sec.blocks:
			update_block_profile(r, log)
		for name_ in frappe.get_all("Coffee Block Profile", filters={"block": ["in", [r.block for r in sec.blocks]]}, pluck="name"):
			frappe.db.set_value("Coffee Block Profile", name_, "notes", f"{TAG} block census", update_modified=False)

	# 2. season and budget (upande_coffee's doctypes)
	start = get_first_day(add_days(today, -300))
	end = add_days(add_days(start, 365), -1)
	active = frappe.db.exists("Coffee Season", {"is_active": 1})
	_ins({"doctype": "Coffee Season", "season_name": SEASON, "start_date": start, "end_date": end,
		  "week_one_start": add_days(start, -getdate(start).weekday()), "is_active": 0 if active else 1})
	budget_rows = []
	for b in BLOCKS:
		live = b[6] + b[7] + b[8]
		budget_rows.append({"block": b[1], "target_kg": round(live * random.uniform(1.6, 2.4), -2)})
	budget = _ins({"doctype": "Coffee Budget", "season": SEASON, "blocks": budget_rows})
	frappe.db.set_value("Coffee Season", SEASON, "target_cherry_kg", budget.total_target_kg)

	# 3. flowerings: the main flush about 165 days ago, a second about 120 days ago
	for k, b in enumerate(BLOCKS):
		lag = k % 4
		for days, pct, inten in ((165, random.choice([70, 75, 80]), "Heavy"), (120, random.choice([15, 20]), "Moderate")):
			when = add_days(today, -(days - lag))
			_ins({"doctype": "Key Coffee Event", "event_type": "Flowering", "block": b[1], "planned_date": when,
				  "done_date": when, "intensity": inten, "pct_of_block": pct})
	# a young block flowered late and lighter
	_ins({"doctype": "Key Coffee Event", "event_type": "Flowering", "block": BLOCKS[7][1],
		  "planned_date": add_days(today, -60), "done_date": add_days(today, -60), "intensity": "Light", "pct_of_block": 40})

	# 4. key coffee events around today
	for etype, bi, days, done, items in EVENTS:
		when = add_days(today, days)
		_ins({
			"doctype": "Key Coffee Event", "event_type": etype,
			"block": BLOCKS[bi][1] if bi is not None else None,
			"section": sections[0].name if bi is None else None,
			"planned_date": when, "done_date": when if done else None,
			"breakdown": [{"activity": a, "product": p, "rate": r, "unit": u, "labour_days": ld, "cost": c} for a, p, r, u, ld, c in items],
		})
	_ins({"doctype": "Key Coffee Event", "event_type": "Irrigation", "block": BLOCKS[0][1], "planned_date": add_days(today, 1),
		  "repeat_every_days": 7, "repeat_until": add_days(today, 50), "breakdown": [{"activity": "Drip, 3 hours", "labour_days": 0.5}]})

	# 5. one stage check: the field saw AIRSTRIP BLK 2 behind the projection
	_ins({"doctype": "Coffee Stage Check", "block": BLOCKS[5][1], "check_date": add_days(today, -10),
		  "pre_flower": 15, "pin_head": 5, "bean_expansion": 30, "hardening": 50})

	# 6. berry estimates: 40 trees, 10 groups of 4, on three blocks
	for bi in (0, 2, 4):
		e = frappe.new_doc("Coffee Berry Estimate")
		e.update({"block": BLOCKS[bi][1], "estimate_date": add_days(today, -12 + bi), "notes": TAG})
		e.lay_out_trees()
		base = 1.0 if BLOCKS[bi][2] != "SL28" else 0.8
		for r in e.trees:
			r.update({"primaries": random.randint(26, 40), "secondaries": round(random.uniform(1.5, 3), 1),
					  "clusters": round(random.uniform(2, 4), 1), "berries_per_cluster": round(random.uniform(6, 12) * base, 1)})
		e.flags.ignore_permissions = True
		e.insert()

	frappe.db.commit()
	print(f"Field production demo: {len(SECTIONS)} sections, {len(BLOCKS)} blocks, season {SEASON} ({start} to {end}).")
