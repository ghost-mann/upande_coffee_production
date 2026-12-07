# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""Field production: the coffee farm by section and block, through one season.

  Sections & blocks  Coffee Section (a section cost center) and its blocks: ha,
                     row x tree spacing, census counts -> live, potential and
                     missing trees; variety coverage
  Budget & harvest   Coffee Budget (target) against Harvest Log buckets (picked)
                     and weighed pickups (harvested); still to come = budget -
                     harvested, ready to pick = picked - harvested
  Rain               the irrigation app's Weather Readings for the rain farm
  Key events         Key Coffee Events: planned, done, overdue, by type
  Stages             % of each block in each development stage, projected from
                     flowering events and corrected by Coffee Stage Checks
  Berry estimate     Coffee Berry Estimate: the 40-tree count per block

The page at /coffee-field and the Field Production workspace read this.
"""

from datetime import timedelta

import frappe
from frappe.utils import add_days, cint, flt, getdate, nowdate

from upande_coffee_production.coffee_field.calc import (
	DEFAULT_LENGTHS,
	FIELD_OF,
	STAGES,
	stage_mix,
	week_starts,
)

# Pickup lines saved without a block (e.g. month-end catch-up weighings) still
# count in the estate's picked and harvested totals, under this key, so the
# totals match the Coffee dashboard; they never show as a block of their own.
NO_BLOCK = "(no block)"

RIPENING_SOON_PCT = 30
RIPENING_SOON_WEEKS = 4


def _season(season=None):
	if season and frappe.db.exists("Coffee Season", season):
		return frappe.get_doc("Coffee Season", season)
	name = frappe.db.get_value("Coffee Season", {"is_active": 1}, "name", order_by="start_date desc")
	name = name or frappe.db.get_value("Coffee Season", {}, "name", order_by="start_date desc")
	return frappe.get_doc("Coffee Season", name) if name else None


def _rows(sql, values=None):
	return frappe.db.sql(sql, values or {}, as_dict=True)


def _settings():
	return frappe.get_cached_doc("Coffee Field Settings")


def season_window(s):
	today = getdate(nowdate())
	if s:
		return getdate(s.start_date), getdate(s.end_date)
	return add_days(today, -300), add_days(today, 65)


def season_harvest(f, t):
	"""{block: {picked_kg, harvested_kg, buckets, weighed_buckets, kg_per_bucket}} for the dates.

	The same rule as upande_coffee's block_actuals, over the season instead of a
	rolling year: harvested = kg weighed on submitted pickups; picked = every
	bucket logged by the harvesters at the block's own kg per bucket (weighed kg /
	weighed buckets), or the estate's where the block has not been weighed yet.
	"""
	if not frappe.db.table_exists("Harvest Pickup Detail"):
		return {}
	weighed = {
		(r.block or NO_BLOCK): r
		for r in _rows(
			"""select nullif(d.block, '') block, sum(d.weight_kg) kg, sum(d.bucket_count) buckets
			from `tabHarvest Pickup Detail` d join `tabHarvest Pickup` p on p.name = d.parent
			where p.docstatus = 1 and p.date between %(f)s and %(t)s group by nullif(d.block, '')""",
			{"f": f, "t": t},
		)
	}
	logged = {
		(r.block or NO_BLOCK): flt(r.buckets)
		for r in _rows(
			"""select nullif(block, '') block, sum(bucket_count) buckets from `tabHarvest Log`
			where docstatus < 2 and date between %(f)s and %(t)s group by nullif(block, '')""",
			{"f": f, "t": t},
		)
	}
	# the estate rate comes from real blocks only: block-less catch-up weighings
	# carry odd bucket counts (one is 9,225 kg for 5 buckets)
	tot_kg = sum(flt(w.kg) for b, w in weighed.items() if b != NO_BLOCK)
	tot_b = sum(flt(w.buckets) for b, w in weighed.items() if b != NO_BLOCK)
	estate_rate = tot_kg / tot_b if tot_b else 0.0
	out = {}
	for b in set(weighed) | set(logged):
		w = weighed.get(b)
		kg, wb = (flt(w.kg), flt(w.buckets)) if w else (0.0, 0.0)
		rate = kg / wb if wb else estate_rate
		lb = logged.get(b, 0.0)
		picked = kg + max(lb - wb, 0.0) * rate
		out[b] = {"picked_kg": round(picked, 1), "harvested_kg": round(kg, 1), "buckets": max(lb, wb),
				  "weighed_buckets": wb, "kg_per_bucket": round(rate, 2)}
	return out


def harvest_weeks(f, t):
	if not frappe.db.table_exists("Harvest Pickup Detail"):
		return []
	return _rows(
		"""select date_sub(p.date, interval weekday(p.date) day) week, sum(d.weight_kg) kg
		from `tabHarvest Pickup Detail` d join `tabHarvest Pickup` p on p.name = d.parent
		where p.docstatus = 1 and p.date between %(f)s and %(t)s group by week order by week""",
		{"f": f, "t": t},
	)


def budget_by_block(s):
	total, rows = 0.0, {}
	if s and frappe.db.exists("Coffee Budget", s.name):
		b = frappe.get_doc("Coffee Budget", s.name)
		total = flt(b.total_target_kg)
		for r in b.blocks:
			rows[r.block] = flt(r.target_kg)
	if not total and s:
		total = flt(s.get("target_cherry_kg"))
	return total or sum(rows.values()), rows


def rain(farm, f, t):
	if not farm or not frappe.db.table_exists("Weather Reading"):
		return []
	return _rows(
		"""select date d, sum(rainfall_mm) mm from `tabWeather Reading`
		where farm = %(farm)s and date between %(f)s and %(t)s group by date order by date""",
		{"farm": farm, "f": f, "t": t},
	)


def sections_and_blocks():
	sections = _rows(
		"""select name, section_name, total_ha, total_live, total_potential, total_dead, total_missing
		from `tabCoffee Section` order by section_name"""
	)
	blocks = _rows(
		"""select parent section, block, variety, ha, row_spacing_m, tree_spacing_m, year_planted, irrigated,
			cycle_year, mature, young, infills, dead, total_live, potential, missing, spacing_shortfall,
			expected_per_ha, actual_per_ha, sheet_potential, sheet_mismatch, census_date
		from `tabCoffee Section Block` where parenttype = 'Coffee Section' order by parent, idx"""
	)
	return sections, blocks


def variety_coverage(blocks):
	total_ha = sum(flt(b.ha) for b in blocks) or 0
	n = len(blocks) or 0
	out = {}
	for b in blocks:
		v = out.setdefault(b.variety or "Not set", {"variety": b.variety or "Not set", "ha": 0.0, "blocks": 0, "live": 0, "missing": 0})
		v["ha"] += flt(b.ha)
		v["blocks"] += 1
		v["live"] += cint(b.total_live)
		v["missing"] += cint(b.missing)
	for v in out.values():
		v["ha"] = round(v["ha"], 2)
		v["pct_ha"] = round(100 * v["ha"] / total_ha, 1) if total_ha else 0
		v["pct_blocks"] = round(100 * v["blocks"] / n, 1) if n else 0
	return sorted(out.values(), key=lambda v: -v["ha"])


def stage_lengths():
	s = _settings()
	per = {}
	for r in s.stage_lengths:
		per[r.variety] = {stage: cint(r.get(FIELD_OF[stage])) or DEFAULT_LENGTHS[stage] for stage in DEFAULT_LENGTHS}
	return per


def stages(blocks, sections, f, t):
	"""Per block and section, the stage mix at the start of each week from f to t."""
	weeks = week_starts(f, t)
	lengths = stage_lengths()
	flowerings = {}
	for e in _rows(
		"""select block, section, coalesce(done_date, planned_date) d, pct_of_block p
		from `tabKey Coffee Event` where event_type = 'Flowering' and coalesce(done_date, planned_date) <= %(t)s
		order by d""",
		{"t": t},
	):
		targets = [e.block] if e.block else [b.block for b in blocks if b.section == e.section]
		for b in targets:
			flowerings.setdefault(b, []).append((e.d, flt(e.p) or 100))
	checks = {}
	for c in _rows(
		"""select block, check_date, {fields} from `tabCoffee Stage Check` where check_date <= %(t)s order by check_date""".format(
			fields=", ".join(FIELD_OF.values())
		),
		{"t": t},
	):
		checks.setdefault(c.block, []).append(c)
	by_block = {}
	for b in blocks:
		L = lengths.get(b.variety) or DEFAULT_LENGTHS
		fl = flowerings.get(b.block, [])
		ch = checks.get(b.block, [])
		row = []
		for w in weeks:
			last = None
			for c in ch:
				if getdate(c.check_date) <= w:
					last = c
			mix = stage_mix(
				fl, w, L,
				check={st: flt(last.get(fn)) for st, fn in FIELD_OF.items()} if last else None,
				check_date=last.check_date if last else None,
			)
			row.append(mix)
		by_block[b.block] = row
	by_section = {}
	for s in sections:
		mine = [b for b in blocks if b.section == s.name and by_block.get(b.block)]
		ha = sum(flt(b.ha) or 1 for b in mine)
		rows = []
		for i in range(len(weeks)):
			mix = dict.fromkeys(STAGES, 0.0)
			for b in mine:
				wgt = (flt(b.ha) or 1) / ha if ha else 0
				for st, v in by_block[b.block][i].items():
					mix[st] += v * wgt
			rows.append({k: round(v, 1) for k, v in mix.items()})
		by_section[s.name] = rows
	today = getdate(nowdate())
	soon_until = today + timedelta(weeks=RIPENING_SOON_WEEKS)
	soon = []
	for b in blocks:
		for i, w in enumerate(weeks):
			if today - timedelta(days=6) <= w <= soon_until and by_block[b.block][i]["Ripening"] >= RIPENING_SOON_PCT:
				soon.append({"block": b.block, "section": b.section, "week": str(w), "pct": by_block[b.block][i]["Ripening"]})
				break
	return {
		"stages": STAGES,
		"weeks": [str(w) for w in weeks],
		"blocks": by_block,
		"sections": by_section,
		"ripening_soon": soon,
		"has_flowering": bool(flowerings or checks),
	}


def events(today):
	rows = _rows(
		"""select e.name, e.event_type, t.colour, e.block, e.section, e.planned_date, e.status, e.done_date,
			e.total_cost, e.repeat_of
		from `tabKey Coffee Event` e left join `tabKey Coffee Event Type` t on t.name = e.event_type
		where (e.status = 'Overdue')
			or (e.planned_date between %(f)s and %(t)s)
			or (e.done_date between %(df)s and %(today)s)
		order by e.planned_date""",
		{"f": add_days(today, -6), "t": add_days(today, 56), "df": add_days(today, -30), "today": today},
	)
	types = _rows("select name, colour from `tabKey Coffee Event Type` order by name")
	return {"rows": rows, "types": types}


def latest_estimates():
	return _rows(
		"""select e.name, e.block, e.estimate_date, e.trees_counted, e.avg_berries_per_tree, e.berries_per_ha,
			e.kg_per_ha, e.kg_block, e.total_live
		from `tabCoffee Berry Estimate` e
		join (select block, max(estimate_date) d from `tabCoffee Berry Estimate` where docstatus < 2 group by block) m
			on m.block = e.block and m.d = e.estimate_date
		order by e.block"""
	)


@frappe.whitelist()
def dashboard(season=None, from_date=None, to_date=None):
	if not frappe.has_permission("Coffee Section", "read"):
		frappe.throw("You need access to Coffee Section to open field production.", frappe.PermissionError)
	s = _season(season)
	cfg = _settings()
	today = getdate(nowdate())
	f, t = season_window(s)
	sf = getdate(from_date) if from_date else add_days(today, -28)
	st = getdate(to_date) if to_date else add_days(today, 140)
	if st < sf:
		sf, st = st, sf

	budget_total, budget_rows = budget_by_block(s)
	harvest = season_harvest(f, t)
	sections, blocks = sections_and_blocks()
	estimates = {e.block: e for e in latest_estimates()}

	block_out = []
	for b in blocks:
		h = harvest.get(b.block, {})
		budget = budget_rows.get(b.block, 0)
		block_out.append({
			**b,
			"budget_kg": budget,
			"picked_kg": h.get("picked_kg", 0),
			"harvested_kg": h.get("harvested_kg", 0),
			"to_come_kg": max(budget - h.get("harvested_kg", 0), 0),
			"ready_kg": max(h.get("picked_kg", 0) - h.get("harvested_kg", 0), 0),
			"estimate_kg": flt(estimates[b.block].kg_block) if b.block in estimates else None,
		})
	picked = sum(flt(h["picked_kg"]) for h in harvest.values())
	harvested = sum(flt(h["harvested_kg"]) for h in harvest.values())
	rain_rows = rain(cfg.rain_farm, add_days(today, -365), today)
	rain_30 = sum(flt(r.mm) for r in rain_rows if getdate(r.d) > add_days(today, -30))

	totals = {
		"budget_kg": budget_total,
		"picked_kg": round(picked, 1),
		"harvested_kg": round(harvested, 1),
		"unassigned_kg": round(flt(harvest.get(NO_BLOCK, {}).get("harvested_kg")), 1),
		"to_come_kg": round(max(budget_total - harvested, 0), 1),
		"ready_kg": round(max(picked - harvested, 0), 1),
		"rain_mm_30d": round(rain_30, 1),
		"rain_farm": cfg.rain_farm,
		"sections": len(sections),
		"blocks": len(blocks),
		"ha": round(sum(flt(b.ha) for b in blocks), 2),
		"live": sum(cint(b.total_live) for b in blocks),
		"potential": round(sum(flt(b.potential) for b in blocks)),
		"dead": sum(cint(b.dead) for b in blocks),
		"missing": sum(cint(b.missing) for b in blocks),
		"mismatches": len([b for b in blocks if b.sheet_mismatch]),
		"estimate_kg": round(sum(flt(e.kg_block) for e in estimates.values())),
	}
	return {
		"season": {"name": s.name if s else None, "start": str(f), "end": str(t)},
		"seasons": frappe.get_all("Coffee Season", pluck="name", order_by="start_date desc"),
		"range": {"from": str(sf), "to": str(st)},
		"totals": totals,
		"weeks": harvest_weeks(f, t),
		"rain": rain_rows,
		"sections": sections,
		"blocks": block_out,
		"varieties": variety_coverage(blocks),
		"events": events(today),
		"stages": stages(blocks, sections, sf, st),
		"estimates": list(estimates.values()),
		"settings": {
			"berries_per_kg": flt(cfg.berries_per_kg_cherry),
			"sections_parent": cfg.sections_parent_cost_center,
			"lengths": [dict(r.as_dict(), variety=r.variety) for r in cfg.stage_lengths],
		},
	}


@frappe.whitelist()
def workspace_summary():
	"""Small figures for the Field Production workspace and the Production card."""
	if not frappe.has_permission("Coffee Section", "read"):
		return {}
	s = _season()
	today = getdate(nowdate())
	f, t = season_window(s)
	budget_total, _ = budget_by_block(s)
	harvest = season_harvest(f, t)
	picked = sum(flt(h["picked_kg"]) for h in harvest.values())
	harvested = sum(flt(h["harvested_kg"]) for h in harvest.values())
	overdue = _rows("select distinct coalesce(block, section) b from `tabKey Coffee Event` where status = 'Overdue'")
	last_check = frappe.db.sql("select max(check_date) from `tabCoffee Stage Check`")[0][0]
	out = {
		"season": s.name if s else None,
		"blocks": frappe.db.count("Coffee Section Block", {"parenttype": "Coffee Section"}),
		"sections": frappe.db.count("Coffee Section"),
		"budget_kg": budget_total,
		"picked_kg": round(picked, 1),
		"harvested_kg": round(harvested, 1),
		"unassigned_kg": round(flt(harvest.get(NO_BLOCK, {}).get("harvested_kg")), 1),
		"to_come_kg": round(max(budget_total - harvested, 0), 1),
		"ready_kg": round(max(picked - harvested, 0), 1),
		"ready_blocks": len([h for h in harvest.values() if h["picked_kg"] > h["harvested_kg"]]),
		"overdue_blocks": len(overdue),
		"overdue_events": frappe.db.count("Key Coffee Event", {"status": "Overdue"}),
		"events_due_7d": frappe.db.count("Key Coffee Event", {"status": "Planned", "planned_date": ["<=", add_days(today, 7)]}),
		"rounds_open": 0,
		"days_since_ripeness": (today - getdate(last_check)).days if last_check else None,
		"missing_trees": cint(frappe.db.sql("select coalesce(sum(total_missing),0) from `tabCoffee Section`")[0][0]),
	}
	out["counts"] = {
		dt: frappe.db.count(dt)
		for dt in (
			"Coffee Section",
			"Coffee Variety Protocol",
			"Coffee Budget",
			"Key Coffee Event",
			"Coffee Stage Check",
			"Coffee Berry Estimate",
			"Coffee Census Import",
		)
	}
	return out
