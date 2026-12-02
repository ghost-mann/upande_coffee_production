# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""Field production: one season of a coffee estate, end to end.

The records are upande_coffee's own production model; this file only reads them
and lays them out in the order a season actually runs:

  1. Setup        Variety Protocol (yield curve) -> Block Profile (census) ->
                  expected kg per block
  2. Budget       Coffee Budget: the season's target per block
  3. Flowering    Rainfall Log (>= 20 mm wakes the trees) -> Flowering Event ->
                  expected ripening window (flowering + ripening weeks)
  4. Estimate     Berry Sample + Cherry Weight Sample -> kg per tree on the
                  block itself, which overrides the curve
  5. Ripeness     Ripeness Observation -> Not Ready / Approaching / Pick Now /
                  Overdue
  6. Plan         Production Forecast per block per week -> pickers needed
  7. Pick         Picking Round -> cherry kg (from the weighbridge)
  8. Losses       Crop Loss -> kg and money lost, by cause

The dashboard at /coffee-field and the Field Production workspace read this.
"""

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

READY = ("Pick Now", "Overdue")


def _season(season=None):
	if season and frappe.db.exists("Coffee Season", season):
		return frappe.get_doc("Coffee Season", season)
	name = frappe.db.get_value("Coffee Season", {"is_active": 1}, "name", order_by="start_date desc")
	name = name or frappe.db.get_value("Coffee Season", {}, "name", order_by="start_date desc")
	return frappe.get_doc("Coffee Season", name) if name else None


def _settings():
	s = frappe.get_cached_doc("Coffee Production Settings")
	return {
		"ripening_weeks": int(s.ripening_weeks or 32),
		"ripening_spread_weeks": int(s.ripening_spread_weeks or 6),
		"round_interval_days": int(s.round_interval_days or 14),
		"avg_cherry_weight_g": flt(s.avg_cherry_weight_g),
		"expected_drop_pct": flt(s.expected_drop_pct),
		"cherry_to_parchment": flt(s.cherry_to_parchment),
		"parchment_to_clean": flt(s.parchment_to_clean),
		"cherry_price_per_kg": flt(s.cherry_price_per_kg),
		"default_kg_per_worker": flt(s.default_kg_per_worker),
	}


def _rows(sql, values=None):
	return frappe.db.sql(sql, values or {}, as_dict=True)


def _by_block(rows, key="block"):
	out = {}
	for r in rows:
		out.setdefault(r[key], []).append(r)
	return out


@frappe.whitelist()
def dashboard(season=None):
	if not frappe.has_permission("Coffee Block Profile", "read"):
		frappe.throw("You need access to Coffee Block Profile to open field production.", frappe.PermissionError)
	s = _season(season)
	cfg = _settings()
	today = getdate(nowdate())
	if s:
		f, t = getdate(s.start_date), getdate(s.end_date)
	else:
		f, t = add_days(today, -300), add_days(today, 65)
	span = {"f": f, "t": t}

	profiles = _rows(
		"""select bp.name, bp.block, bp.variety_protocol variety, bp.cycle_year, bp.status, bp.area_ha,
			bp.year_planted, bp.tree_age, bp.tree_count, bp.gap_count, bp.effective_trees, bp.gap_pct,
			bp.expected_kg_cherry, bp.expected_kg_per_tree, bp.yield_basis, bp.supervisor, bp.last_pruned,
			w.parent_warehouse section
		from `tabCoffee Block Profile` bp left join `tabWarehouse` w on w.name = bp.block
		order by w.parent_warehouse, bp.block"""
	)
	budget_rows = {}
	budget_total = 0
	if s and frappe.db.exists("Coffee Budget", s.name):
		b = frappe.get_doc("Coffee Budget", s.name)
		budget_total = flt(b.total_target_kg)
		for r in b.blocks:
			budget_rows[r.block] = flt(r.target_kg)
	if not budget_total and s:
		budget_total = flt(s.target_cherry_kg)

	flowering = _rows(
		"""select name, block, flowering_date, intensity, pct_of_block, expected_peak_date,
			expected_from_date, expected_to_date, rainfall_mm
		from `tabCoffee Flowering Event`
		where flowering_date between %(ff)s and %(t)s order by flowering_date""",
		{"ff": add_days(f, -cfg["ripening_weeks"] * 7 - 60), "t": t},
	)
	# a flowering counts for this season when its crop ripens inside it
	flowering = [x for x in flowering if getdate(x.expected_peak_date) >= f]
	rain = _rows(
		"""select reading_date d, max(rainfall_mm) mm, max(triggers_flowering) trig
		from `tabCoffee Rainfall Log`
		where reading_date between %(ff)s and %(t)s group by reading_date order by reading_date""",
		{"ff": add_days(f, -cfg["ripening_weeks"] * 7 - 60), "t": t},
	)
	samples = _rows(
		"""select name, block, sample_date, trees_sampled, bearing_nodes_per_tree, berries_per_node,
			avg_cherry_weight_g, drop_pct, est_kg_per_tree, est_block_kg
		from `tabCoffee Berry Sample` order by sample_date desc"""
	)
	weights = _rows(
		"""select name, block, sample_date, cherries_counted, avg_cherry_weight_g, vs_default_pct
		from `tabCoffee Cherry Weight Sample` order by sample_date desc limit 50"""
	)
	ripeness = _rows(
		"""select name, block, obs_date, trees_looked_at, pct_unripe, pct_ripe, pct_overripe, pct_dropped,
			readiness, quality_risk
		from `tabCoffee Ripeness Observation`
		where obs_date between %(f)s and %(t)s order by obs_date""",
		span,
	)
	rounds = _rows(
		"""select name, block, round_number, status, start_date, end_date, cherry_kg, buckets, pickers,
			kg_per_picker_day
		from `tabCoffee Picking Round`
		where start_date between %(f)s and %(t)s order by start_date, block""",
		span,
	)
	forecast = _rows(
		"""select block, week_start, revised_forecast_kg, actual_kg, kg_per_worker, computed_workers_needed,
			workers_needed
		from `tabCoffee Production Forecast`
		where week_start between %(f)s and %(t)s order by week_start""",
		span,
	)
	losses = _rows(
		"""select name, block, loss_date, cause, severity, pct_of_crop, est_kg_lost, est_value_lost, notes
		from `tabCoffee Crop Loss`
		where loss_date between %(ff)s and %(t)s order by loss_date desc""",
		{"ff": add_days(f, -200), "t": t},
	)
	varieties = _rows(
		"""select name, trees_per_ha, plateau_kg_cherry_per_tree, measured_plateau_kg, plateau_sample_count,
			plateau_basis, disease_resistant, cup_potential, biennial_swing_pct
		from `tabCoffee Variety Protocol` order by name"""
	)
	curves = {}
	for v in varieties:
		curves[v.name] = _rows(
			"""select cycle_year, pct_of_plateau from `tabCoffee Cycle Stage`
			where parent = %(p)s and parenttype = 'Coffee Variety Protocol' order by idx""",
			{"p": v.name},
		)

	rip_b = _by_block(ripeness)
	rnd_b = _by_block(rounds)
	smp_b = _by_block(samples)
	loss_b = _by_block(losses)
	flw_b = _by_block(flowering)
	fc_b = _by_block(forecast)

	blocks = []
	for p in profiles:
		b = p.block
		picked = sum(flt(r.cherry_kg) for r in rnd_b.get(b, []))
		lost = sum(flt(x.est_kg_lost) for x in loss_b.get(b, []))
		last_rip = (rip_b.get(b) or [None])[-1]
		smp = (smp_b.get(b) or [None])[0]
		fl = flw_b.get(b, [])
		window = (
			[min(x.expected_from_date for x in fl), max(x.expected_to_date for x in fl)] if fl else None
		)
		future_fc = sum(flt(x.revised_forecast_kg) for x in fc_b.get(b, []) if getdate(x.week_start) > today)
		active = [r for r in rnd_b.get(b, []) if r.status in ("Planned", "In Progress")]
		blocks.append(
			{
				**p,
				"budget_kg": budget_rows.get(b, 0),
				"berry_kg": flt(smp.est_block_kg) if smp else 0,
				"berry_kg_per_tree": flt(smp.est_kg_per_tree) if smp else 0,
				"berry_date": smp.sample_date if smp else None,
				"picked_kg": picked,
				"lost_kg": lost,
				"to_come_kg": future_fc,
				"readiness": last_rip.readiness if last_rip else None,
				"ripe_pct": flt(last_rip.pct_ripe) if last_rip else None,
				"risk": last_rip.quality_risk if last_rip else None,
				"rip_date": last_rip.obs_date if last_rip else None,
				"window": window,
				"rounds_done": len([r for r in rnd_b.get(b, []) if r.status == "Completed"]),
				"next_round": active[0] if active else None,
			}
		)

	weeks = {}
	for x in forecast:
		w = str(x.week_start)
		a = weeks.setdefault(w, {"week": w, "forecast": 0, "actual": 0, "workers": 0, "past": getdate(w) <= today})
		a["forecast"] += flt(x.revised_forecast_kg)
		a["actual"] += flt(x.actual_kg)
		a["workers"] += flt(x.workers_needed or x.computed_workers_needed)

	expected = sum(flt(p.expected_kg_cherry) for p in profiles)
	berry_total = sum(b["berry_kg"] or flt(b["expected_kg_cherry"]) for b in blocks)
	picked_total = sum(b["picked_kg"] for b in blocks)
	lost_total = sum(flt(x.est_kg_lost) for x in losses)
	fc_total = sum(flt(x.revised_forecast_kg) for x in forecast)
	to_come = sum(b["to_come_kg"] for b in blocks)

	return {
		"season": {
			"name": s.name if s else None,
			"start": f,
			"end": t,
			"target_kg": flt(s.target_cherry_kg) if s else 0,
		},
		"seasons": frappe.get_all("Coffee Season", pluck="name", order_by="start_date desc"),
		"today": today,
		"settings": cfg,
		"totals": {
			"blocks": len(profiles),
			"area_ha": sum(flt(p.area_ha) for p in profiles),
			"trees": sum(int(p.effective_trees or 0) for p in profiles),
			"gaps": sum(int(p.gap_count or 0) for p in profiles),
			"expected_kg": expected,
			"budget_kg": budget_total,
			"berry_kg": berry_total,
			"forecast_kg": fc_total,
			"picked_kg": picked_total,
			"to_come_kg": to_come,
			"outlook_kg": picked_total + to_come,
			"lost_kg": lost_total,
			"lost_value": sum(flt(x.est_value_lost) for x in losses),
			"ready_blocks": len([b for b in blocks if b["readiness"] in READY]),
			# the ratio is kept either way round on different sites (5 for 5:1, or 0.2)
			"parchment_kg": (picked_total / r if r > 1 else picked_total * r) if (r := cfg["cherry_to_parchment"]) else 0,
		},
		"blocks": blocks,
		"flowering": flowering,
		"rain": rain,
		"samples": samples,
		"weights": weights,
		"ripeness": ripeness,
		"rounds": rounds,
		"weeks": sorted(weeks.values(), key=lambda w: w["week"]),
		"losses": losses,
		"varieties": varieties,
		"curves": curves,
	}


@frappe.whitelist()
def workspace_summary():
	"""Small figures for the Field Production workspace and the Production card."""
	if not frappe.has_permission("Coffee Block Profile", "read"):
		return {}
	s = _season()
	today = getdate(nowdate())
	out = {"season": s.name if s else None, "blocks": frappe.db.count("Coffee Block Profile")}
	f, t = (getdate(s.start_date), getdate(s.end_date)) if s else (add_days(today, -300), add_days(today, 65))
	out["budget_kg"] = (
		flt(frappe.db.get_value("Coffee Budget", s.name, "total_target_kg")) if s and frappe.db.exists("Coffee Budget", s.name) else 0
	) or (flt(s.target_cherry_kg) if s else 0)
	out["picked_kg"] = flt(
		frappe.db.sql(
			"""select coalesce(sum(cherry_kg),0) from `tabCoffee Picking Round`
			where start_date between %s and %s""",
			(f, t),
		)[0][0]
	)
	out["to_come_kg"] = flt(
		frappe.db.sql(
			"""select coalesce(sum(revised_forecast_kg),0) from `tabCoffee Production Forecast`
			where week_start > %s and week_start <= %s""",
			(today, t),
		)[0][0]
	)
	latest = frappe.db.sql(
		"""select r.block, r.readiness from `tabCoffee Ripeness Observation` r
		join (select block, max(obs_date) d from `tabCoffee Ripeness Observation` group by block) m
			on m.block = r.block and m.d = r.obs_date""",
		as_dict=True,
	)
	out["ready_blocks"] = len({r.block for r in latest if r.readiness in READY})
	out["overdue_blocks"] = len({r.block for r in latest if r.readiness == "Overdue"})
	out["rounds_open"] = frappe.db.count("Coffee Picking Round", {"status": "In Progress"})
	last_rip = frappe.db.sql("select max(obs_date) from `tabCoffee Ripeness Observation`")[0][0]
	out["days_since_ripeness"] = (today - getdate(last_rip)).days if last_rip else None
	out["counts"] = {
		dt: frappe.db.count(dt)
		for dt in (
			"Coffee Block Profile",
			"Coffee Variety Protocol",
			"Coffee Budget",
			"Coffee Rainfall Log",
			"Coffee Flowering Event",
			"Coffee Berry Sample",
			"Coffee Cherry Weight Sample",
			"Coffee Ripeness Observation",
			"Coffee Production Forecast",
			"Coffee Picking Round",
			"Coffee Crop Loss",
		)
	}
	return out
