"""Pure field arithmetic: tree population, berry estimate, stage mix.

No database access here, so every rule can be tested on its own and the
census import, the forms and the dashboard all count the same way.
"""

import re
from datetime import date, timedelta

STAGES = ["Pre-flower", "Flowering", "Pin head", "Bean expansion", "Hardening", "Ripening", "Harvested"]
# the five stages a flowering moves through, in order; each ends on a day after flowering
GROWTH = STAGES[1:6]
DEFAULT_LENGTHS = {"Flowering": 14, "Pin head": 56, "Bean expansion": 126, "Hardening": 196, "Ripening": 259}
FIELD_OF = {
	"Pre-flower": "pre_flower",
	"Flowering": "flowering",
	"Pin head": "pin_head",
	"Bean expansion": "bean_expansion",
	"Hardening": "hardening",
	"Ripening": "ripening",
	"Harvested": "harvested",
}

_SPACING = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)\s*$")


def _f(v):
	try:
		return float(v or 0)
	except (TypeError, ValueError):
		return 0.0


def parse_spacing(text):
	"""'2.4x1.8' / '2.4X1.8' / '3X1' -> (2.4, 1.8). Anything else -> None."""
	if text is None:
		return None
	m = _SPACING.match(str(text))
	if not m:
		return None
	a, b = float(m.group(1)), float(m.group(2))
	return (a, b) if a > 0 and b > 0 else None


def block_figures(ha, row_m, tree_m, mature=0, young=0, infills=0, dead=0):
	"""The census arithmetic for one block.

	Expected trees come from the spacing (10,000 m² / row x tree); missing
	trees are every hole against that: potential - live, dead included. The
	spacing shortfall is what is left once the counted dead are taken out (it
	is negative where a block stands denser than its spacing).
	"""
	ha, row_m, tree_m = _f(ha), _f(row_m), _f(tree_m)
	mature, young, infills, dead = (int(_f(x)) for x in (mature, young, infills, dead))
	productive = mature + young
	total_live = productive + infills
	capacity = total_live + dead
	expected_per_ha = 10000.0 / (row_m * tree_m) if row_m and tree_m else 0.0
	potential = ha * expected_per_ha
	missing = max(potential - total_live, 0.0) if expected_per_ha else 0.0
	return {
		"productive": productive,
		"total_live": total_live,
		"capacity": capacity,
		"expected_per_ha": round(expected_per_ha, 2),
		"potential": round(potential, 2),
		"missing": round(missing),
		"spacing_shortfall": round(potential - total_live - dead, 2) if expected_per_ha else 0.0,
		"actual_per_ha": round(total_live / ha, 2) if ha else 0.0,
	}


def tree_berries(t):
	"""Berries on one tree: primaries x secondaries per primary x clusters per secondary x berries per cluster."""
	return int(_f(t.get("primaries")) * _f(t.get("secondaries")) * _f(t.get("clusters")) * _f(t.get("berries_per_cluster")))


def berry_estimate(trees, trees_per_ha, total_live, berries_per_kg):
	"""40 trees in 10 groups of 4: average each group, then average the groups.

	Groups with no counted tree are left out of the overall average rather
	than pulling it down to zero.
	"""
	groups = {}
	for t in trees:
		g = int(_f(t.get("group")))
		b = tree_berries(t)
		if b:
			groups.setdefault(g, []).append(b)
	group_avgs = {g: sum(v) / len(v) for g, v in sorted(groups.items())}
	avg = sum(group_avgs.values()) / len(group_avgs) if group_avgs else 0.0
	per_ha = avg * _f(trees_per_ha)
	block = avg * _f(total_live)
	bpk = _f(berries_per_kg)
	return {
		"group_avgs": {g: round(v, 1) for g, v in group_avgs.items()},
		"avg_per_tree": round(avg, 1),
		"berries_per_ha": round(per_ha),
		"berries_block": round(block),
		"kg_block": round(block / bpk, 2) if bpk else 0.0,
		"kg_per_ha": round(per_ha / bpk, 2) if bpk else 0.0,
	}


def stage_at(age_days, lengths=None):
	"""Which stage a flowering is in, age_days after it opened."""
	lengths = lengths or DEFAULT_LENGTHS
	if age_days < 0:
		return "Pre-flower"
	for s in GROWTH:
		if age_days < _f(lengths.get(s, DEFAULT_LENGTHS[s])):
			return s
	return "Harvested"


def _start_day(stage, lengths):
	if stage in ("Pre-flower", "Flowering"):
		return 0
	if stage == "Harvested":
		return _f(lengths.get("Ripening", DEFAULT_LENGTHS["Ripening"]))
	prev = GROWTH[GROWTH.index(stage) - 1]
	return _f(lengths.get(prev, DEFAULT_LENGTHS[prev]))


def _as_date(d):
	if isinstance(d, date):
		return d
	return date.fromisoformat(str(d)[:10])


def stage_mix(flowerings, on, lengths=None, check=None, check_date=None):
	"""% of the block in each of STAGES on date `on`.

	flowerings: [(date, pct_of_block)]. Each flowering's share ages through
	the stages; the share of the block that has not flowered is Pre-flower
	(flowerings are not scaled up). A field check on or before `on` replaces
	the projection: its shares start at the start of their stage on the
	check date and age from there; its Pre-flower share still picks up any
	flowering after the check.
	"""
	lengths = lengths or DEFAULT_LENGTHS
	on = _as_date(on)
	mix = dict.fromkeys(STAGES, 0.0)

	if check and check_date and _as_date(check_date) <= on:
		cd = _as_date(check_date)
		days = (on - cd).days
		for stage, pct in check.items():
			pct = _f(pct)
			if not pct or stage not in mix:
				continue
			if stage == "Pre-flower":
				continue
			if stage == "Harvested":
				mix["Harvested"] += pct
				continue
			mix[stage_at(_start_day(stage, lengths) + days, lengths)] += pct
		pre = _f(check.get("Pre-flower"))
		later = [(d, p) for d, p in flowerings if cd < _as_date(d) <= on]
		flowered = min(sum(_f(p) for _, p in later), 100.0) * pre / 100.0 if pre else 0.0
		for d, p in later:
			share = _f(p) * pre / 100.0
			mix[stage_at((on - _as_date(d)).days, lengths)] += share
		mix["Pre-flower"] += max(pre - flowered, 0.0)
	else:
		total = 0.0
		for d, p in flowerings:
			d = _as_date(d)
			if d > on:
				continue
			p = min(_f(p), 100.0 - total)
			if p <= 0:
				break
			total += p
			mix[stage_at((on - d).days, lengths)] += p
		mix["Pre-flower"] += 100.0 - total

	return {k: round(v, 1) for k, v in mix.items()}


def week_starts(from_date, to_date):
	d = _as_date(from_date)
	d -= timedelta(days=d.weekday())
	end = _as_date(to_date)
	out = []
	while d <= end:
		out.append(d)
		d += timedelta(days=7)
	return out
