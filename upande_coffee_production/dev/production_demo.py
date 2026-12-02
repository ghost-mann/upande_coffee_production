# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""Demo data for field production, for a bench site only.

	bench --site webstore.localhost execute upande_coffee_production.dev.production_demo.run
	bench --site webstore.localhost execute upande_coffee_production.dev.production_demo.clear

It writes one season of eight blocks into upande_coffee's own production
doctypes, dated around today so the demo always sits mid-harvest: flowering
about eight months ago, the main crop peaking about six weeks ago, a second
lighter crop still coming in. Every record it makes carries "[demo]" in its
notes and `clear` removes only those, so real records on the same site stay.

On a real estate the picked kilograms come from the weighbridge (Harvest
Pickup) and Picking Round / Production Forecast read them on save. The demo has
no weighbridge tickets, so it writes those figures straight onto the rounds and
forecasts after saving them; that is the only place it steps around the model.
"""

import random

import frappe
from frappe.utils import add_days, flt, get_first_day, getdate, nowdate

ALLOWED = ("webstore.localhost", "webstore-test.localhost", "kaitet.local")
TAG = "[demo]"
SEASON = "Main Crop (demo)"

# block, variety, area ha, year planted, pruning cycle year, gap %, days after
# the estate's main flowering, how well it is looked after (1 = well)
BLOCKS = [
	("BLOCK BLK 2 - KL", "Batian", 4.2, 2014, "3-4", 4, 0, 1.0),
	("BLOCK BLK 3 - KL", "Ruiru 11", 3.6, 2012, "2-3", 6, 3, 1.0),
	("BLOCK BLK 4 - KL", "SL28", 5.1, 2003, "4-5", 9, 1, 0.95),
	("BLOCK BLK 5 - KL", "SL34", 2.8, 2005, "1-2", 7, 6, 0.9),
	("AIRSTRIP BLK 1 - KL", "Batian", 6.0, 2016, "3-4", 3, 2, 1.0),
	("AIRSTRIP BLK 2 - KL", "K7", 3.9, 2008, "2-3", 11, 8, 0.8),
	("AIRSTRIP BLK 3 - KL", "Ruiru 11", 4.7, 2015, "4-5", 5, 4, 1.0),
	("AIRSTRIP BLK 4 - KL", "SL28", 2.4, 2022, "YOUNG", 2, 5, 1.0),
]
SETTINGS = {
	"ripening_weeks": 32, "ripening_spread_weeks": 6, "round_interval_days": 14,
	"avg_cherry_weight_g": 1.6, "expected_drop_pct": 15, "cherry_to_parchment": 0.2,
	"parchment_to_clean": 0.8, "cherry_price_per_kg": 80, "picker_rate_per_kg": 12,
	"kg_per_debe": 17, "default_kg_per_worker": 60,
}
TAGGED = [
	"Coffee Crop Loss",
	"Coffee Picking Round",
	"Coffee Production Forecast",
	"Coffee Ripeness Observation",
	"Coffee Berry Sample",
	"Coffee Cherry Weight Sample",
	"Coffee Flowering Event",
	"Coffee Rainfall Log",
	"Coffee Budget",
	"Coffee Block Profile",
]
# ripeness through the harvest: (weeks from the block's peak, unripe, ripe, overripe, dropped)
RIPENESS_CURVE = [
	(-9, 97, 2, 0, 1), (-6, 92, 6, 0, 2), (-4, 80, 16, 1, 3), (-2, 58, 35, 4, 3),
	(0, 40, 50, 6, 3), (2, 40, 48, 6, 3), (4, 45, 43, 5, 3), (6, 50, 38, 4, 3),
	(8, 56, 33, 4, 3), (10, 62, 29, 3, 3),
]


def _guard():
	if frappe.local.site not in ALLOWED:
		frappe.throw(f"production_demo only runs on {', '.join(ALLOWED)}")


def clear():
	_guard()
	for dt in TAGGED:
		meta = frappe.get_meta(dt)
		for name in frappe.get_all(dt, filters={"notes": ("like", f"%{TAG}%")}, pluck="name"):
			for t in meta.get_table_fields():
				frappe.db.delete(t.options, {"parent": name, "parenttype": dt})
			frappe.db.delete(dt, {"name": name})
	if frappe.db.exists("Coffee Season", SEASON):
		frappe.db.delete("Coffee Season", {"name": SEASON})
	frappe.db.commit()
	# the variety plateaus were measured from the demo berry counts; re-measure
	for v in frappe.get_all("Coffee Variety Protocol", pluck="name"):
		frappe.get_doc("Coffee Variety Protocol", v).save(ignore_permissions=True)
	frappe.db.commit()


def _ins(doc):
	doc.setdefault("notes", TAG)
	d = frappe.get_doc(doc)
	d.flags.ignore_permissions = True
	d.insert()
	return d


def _interp(t):
	"""Ripeness mix at t weeks from the peak, read off RIPENESS_CURVE."""
	c = RIPENESS_CURVE
	if t <= c[0][0]:
		return list(c[0][1:])
	for a, b in zip(c, c[1:], strict=False):
		if a[0] <= t <= b[0]:
			k = (t - a[0]) / (b[0] - a[0])
			return [a[i] + (b[i] - a[i]) * k for i in range(1, 5)]
	return list(c[-1][1:])


def run():
	_guard()
	random.seed(11)
	clear()
	today = getdate(nowdate())

	missing = [b[0] for b in BLOCKS if not frappe.db.exists("Warehouse", b[0])]
	if missing:
		frappe.throw(f"These block warehouses are missing: {', '.join(missing)}")
	missing = [b[1] for b in BLOCKS if not frappe.db.exists("Coffee Variety Protocol", b[1])]
	if missing:
		frappe.throw(f"These varieties are missing: {', '.join(set(missing))}")

	# 1. settings: fill only what the estate has not set
	for k, v in SETTINGS.items():
		if not flt(frappe.db.get_single_value("Coffee Production Settings", k)):
			frappe.db.set_single_value("Coffee Production Settings", k, v)
	frappe.clear_document_cache("Coffee Production Settings", "Coffee Production Settings")
	cfg = frappe.get_doc("Coffee Production Settings")
	lag = int(cfg.ripening_weeks or 32) * 7
	interval = int(cfg.round_interval_days or 14)

	# the estate's main flowering: its crop peaks about six weeks before today
	main_flower = add_days(today, -(lag + 42))
	second_flower = add_days(main_flower, 38)
	start = get_first_day(add_days(main_flower, -30))
	end = add_days(add_days(start, 365), -1)

	# 2. season
	active = frappe.db.exists("Coffee Season", {"is_active": 1})
	_ins({
		"doctype": "Coffee Season", "season_name": SEASON, "start_date": start, "end_date": end,
		"week_one_start": add_days(start, -getdate(start).weekday()), "is_active": 0 if active else 1,
	})

	# 3. block census
	profiles = {}
	for block, variety, area, planted, cycle, gap_pct, _lag, _care in BLOCKS:
		tph = frappe.db.get_value("Coffee Variety Protocol", variety, "trees_per_ha") or 1330
		trees = int(area * tph * random.uniform(0.96, 1.02))
		profiles[block] = _ins({
			"doctype": "Coffee Block Profile", "block": block, "variety_protocol": variety,
			"cycle_year": cycle, "status": "Active", "area_ha": area, "year_planted": planted,
			"tree_count": trees, "gap_count": int(trees * gap_pct / 100),
			"last_pruned": f"{today.year - 3}-07-15", "supervisor": random.choice(["Supervisor A", "Supervisor B", "Supervisor C"]),
			"pruning_cycle_years": 5, "notes": f"{TAG} block census",
		})

	# 4. budget, set before the season's counts, from the curve (a young block
	# has no curve yield yet; it is budgeted at a first-crop rate per tree)
	curve = {b: flt(p.expected_kg_per_tree) or 0.7 for b, p in profiles.items()}
	rows = [{"block": b, "target_kg": round(curve[b] * flt(p.effective_trees) * random.uniform(0.95, 1.06), -2)}
		for b, p in profiles.items()]
	budget = _ins({"doctype": "Coffee Budget", "season": SEASON, "blocks": rows,
		"notes": f"{TAG} season target per block, from the variety curve"})
	frappe.db.set_value("Coffee Season", SEASON, "target_cherry_kg", budget.total_target_kg)

	# 5. rain: dry spell, then the rain that sets the flowering, then the long rains
	gauge = BLOCKS[0][0]
	d = add_days(main_flower, -75)
	while d <= today:
		days = (getdate(d) - getdate(main_flower)).days
		mm = 0.0
		if days in (-8, -7):
			mm = random.uniform(28, 42)  # the trigger
		elif days in (30, 31):
			mm = random.uniform(22, 30)  # the second trigger
		elif -75 <= days < -12:
			mm = random.uniform(1, 6) if random.random() < 0.07 else 0
		elif -12 <= days < 90:
			mm = random.uniform(2, 24) if random.random() < 0.45 else 0
		elif 90 <= days < 150:
			mm = random.uniform(1, 10) if random.random() < 0.18 else 0
		else:
			mm = random.uniform(2, 18) if random.random() < 0.35 else 0
		if mm >= 1:
			_ins({"doctype": "Coffee Rainfall Log", "reading_date": d, "block": gauge,
				"rainfall_mm": round(mm, 1), "source": "Gauge"})
		d = add_days(d, 1)

	# 6. flowering: a heavy main flush and a lighter second one per block
	peaks = {}
	for block, _v, _a, _p, cycle, _g, lag_days, _care in BLOCKS:
		f1 = _ins({"doctype": "Coffee Flowering Event", "block": block,
			"flowering_date": add_days(main_flower, lag_days), "intensity": "Heavy",
			"pct_of_block": random.choice([75, 80, 85]), "rainfall_mm": 36})
		_ins({"doctype": "Coffee Flowering Event", "block": block,
			"flowering_date": add_days(second_flower, lag_days), "intensity": random.choice(["Light", "Moderate"]),
			"pct_of_block": random.choice([15, 20, 25]), "rainfall_mm": 26})
		peaks[block] = getdate(f1.expected_peak_date)

	# 7. berry counts about 15 weeks before the peak, after a cherry weight sample
	# the walker counts the tree's structure; berries per node here are chosen
	# so the count lands near the curve (within about 10%), as a real count does
	keep = 1 - flt(cfg.expected_drop_pct or 15) / 100
	grams = {}
	for block, *_rest in BLOCKS:
		when = add_days(peaks[block], -105)
		n = random.choice([200, 250, 300])
		g = random.uniform(1.45, 1.8)
		grams[block] = round(n * g, 1) / n
		_ins({"doctype": "Coffee Cherry Weight Sample", "block": block, "sample_date": add_days(when, -3),
			"cherries_counted": n, "total_weight_g": round(n * g, 1)})
	for block, _v, _a, _p, cycle, _g, _l, care in BLOCKS:
		young = cycle in ("YOUNG", "0-1")
		prim = round(random.uniform(14, 20) if young else random.uniform(28, 42), 1)
		sec = round(random.uniform(0.1, 0.3) if young else random.uniform(0.4, 0.9), 2)
		npb = round(random.uniform(3, 4) if young else random.uniform(4, 6), 1)
		nodes = prim * (1 + sec) * npb
		target = curve[block] * random.uniform(0.9, 1.1) * care
		_ins({"doctype": "Coffee Berry Sample", "block": block, "sample_date": add_days(peaks[block], -105),
			"trees_sampled": 20, "bearing_primaries": prim, "secondaries_per_primary": sec, "nodes_per_branch": npb,
			"bearing_nodes_per_tree": 1, "berries_per_node": round(target * 1000 / (nodes * grams[block] * keep), 1),
			"sampled_by": "Administrator"})
	for p in profiles.values():
		p.reload()

	# 8. picking: rounds every interval from three weeks before the peak, with
	# the crop spread over them; past rounds are picked, the current one is part
	# way, the rest are planned. Weekly forecasts follow the same spread.
	user = frappe.session.user
	per_day = flt(cfg.default_kg_per_worker) or 60
	# two picking gangs alternate weeks; share the crop evenly between them
	gang, load = {}, [0.0, 0.0]
	for b in sorted(profiles, key=lambda b: -flt(profiles[b].expected_kg_cherry)):
		g = 0 if load[0] <= load[1] else 1
		gang[b] = g
		load[g] += flt(profiles[b].expected_kg_cherry)
	for k, (block, _v, _a, _p, cycle, _g, _l, care) in enumerate(BLOCKS):
		p = profiles[block]
		crop = flt(p.expected_kg_cherry)
		start_wk = getdate(add_days(main_flower, lag - 21))
		start_wk = add_days(start_wk, -start_wk.weekday())
		first = add_days(start_wk, gang[block] * 7 + k % 3)
		starts = []
		d = first
		while getdate(d) <= add_days(peaks[block], 77):
			starts.append(getdate(d))
			d = add_days(d, interval)
		# main crop peaks at round 2, the second flush adds a shoulder late on
		weights = [max(0.15, 1 - abs(i - 1.5) / 3.2) + (0.35 if i >= len(starts) - 3 else 0) for i in range(len(starts))]
		tot = sum(weights)
		for i, s in enumerate(starts):
			kg_plan = crop * weights[i] / tot
			e = add_days(s, 3)
			if getdate(e) < today:
				status, kg = "Completed", kg_plan * random.uniform(0.82, 1.08) * care
			elif getdate(s) <= today:
				status, kg = "In Progress", kg_plan * random.uniform(0.35, 0.55)
			else:
				status, kg = "Planned", 0
			r = _ins({"doctype": "Coffee Picking Round", "block": block, "season": SEASON,
				"round_number": i + 1, "status": status, "start_date": s, "end_date": e if status != "Planned" else None})
			if kg:
				pickers = max(4, round(kg / (per_day * random.uniform(0.85, 1.1) * 3)))
				frappe.db.set_value("Coffee Picking Round", r.name, {
					"cherry_kg": round(kg), "buckets": round(kg / 15), "pickers": pickers,
					"kg_per_picker_day": round(kg / (pickers * 3), 1),
				}, update_modified=False)
			wk = add_days(s, -getdate(s).weekday())
			fc = _ins({"doctype": "Coffee Production Forecast", "block": block, "week_start": wk,
				"revised_forecast_kg": round(kg_plan, -1)})
			if kg:
				frappe.db.set_value("Coffee Production Forecast", fc.name, "actual_kg", round(kg), update_modified=False)

		# 9. ripeness walks, weekly from nine weeks before the peak to today
		d = add_days(peaks[block], -63)
		while getdate(d) <= today:
			t = (getdate(d) - peaks[block]).days / 7.0
			u, rp, ov, dr = _interp(t)
			if care < 0.85 and t > 0:  # a block picked too slowly goes over
				ov, dr = ov + 7, dr + 5
			j = lambda v: max(0, round(v + random.uniform(-2.5, 2.5)))  # noqa: E731
			_ins({"doctype": "Coffee Ripeness Observation", "block": block, "obs_date": d,
				"trees_looked_at": 30, "observed_by": user,
				"pct_unripe": j(u), "pct_ripe": j(rp), "pct_overripe": j(ov), "pct_dropped": j(dr)})
			d = add_days(d, 7)

	# 10. losses
	for block, days, cause, sev, pct, note in [
		("BLOCK BLK 4 - KL", -150, "Coffee Berry Disease", "Moderate", 6, "CBD on the lower canopy after the long rains; sprayed"),
		("AIRSTRIP BLK 3 - KL", -120, "Hail", "Severe", 12, "Hail strip across the eastern rows"),
		("BLOCK BLK 5 - KL", -80, "Antestia Bug", "Minor", 3, "Above threshold at two scouting points"),
		("AIRSTRIP BLK 2 - KL", -20, "Cherry Drop", "Moderate", 5, "Rounds fell behind; ripe cherry on the ground"),
		("BLOCK BLK 3 - KL", -9, "Theft", "Minor", 1.5, "Night picking on the road side"),
	]:
		_ins({"doctype": "Coffee Crop Loss", "block": block, "loss_date": add_days(today, days), "cause": cause,
			"severity": sev, "pct_of_crop": pct, "notes": f"{TAG} {note}"})

	frappe.db.commit()
	print(f"Field production demo: {len(BLOCKS)} blocks, season {SEASON} ({start} to {end}).")
