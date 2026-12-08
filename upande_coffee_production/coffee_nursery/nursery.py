# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""Coffee nursery: shared rules for lots, consignments, reservations and the
/coffee-nursery dashboard.

A Nursery Lot is one batch sown on one or more beds, one row per bed and variety
(each row may name its seed consignment). Its
counts are worked out, never typed in, except the three the nursery staff
actually count: seeds bedded, germinated and potted. Everything that happens
afterwards (sick bed / quarantine, losses, dispatch) is recorded on daily checks
and seedling dispatches and rolled up here.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, cint, date_diff, flt, get_first_day, getdate, nowdate

SICK_BED = "Sick Bed / Quarantine"

STEPS = [
	"Seed Arrival",
	"Seed Preparation",
	"Seed Bedding",
	"Germination",
	"Potting",
	"Maintenance",
	"Hardening",
	"Ready",
]
# stage a lot is in once a step is done
STEP_STAGE = {
	"Seed Arrival": "Planned",
	"Seed Preparation": "Seed Preparation",
	"Seed Bedding": "Seed Bedding",
	"Germination": "Germination",
	"Potting": "Potting",
	"Maintenance": "Maintenance",
	"Hardening": "Hardening",
	"Ready": "Ready",
}
STAGES = [
	"Planned",
	"Seed Preparation",
	"Seed Bedding",
	"Germination",
	"Potting",
	"Maintenance",
	"Hardening",
	"Ready",
	"Closed",
]
PURPOSES = ["CSR", "Infilling", "External Sale"]
PURPOSE_FIELD = {"CSR": "csr_pct", "Infilling": "infilling_pct", "External Sale": "external_pct"}


def settings():
	return frappe.get_cached_doc("Coffee Nursery Settings")


def step_offsets(s=None):
	"""Days from the planned seed arrival to each step."""
	s = s or settings()
	out, day = {}, 0
	out["Seed Arrival"] = day
	day += cint(s.days_seed_prep)
	out["Seed Preparation"] = day
	day += cint(s.days_prep_to_bedding)
	out["Seed Bedding"] = day
	day += cint(s.days_to_germination)
	out["Germination"] = day
	day += cint(s.days_germination_to_potting)
	out["Potting"] = day
	out["Maintenance"] = day + 7
	day += cint(s.days_potting_to_hardening)
	out["Hardening"] = day
	day += cint(s.days_hardening_to_ready)
	out["Ready"] = day
	return out


# ------------------------------------------------------------------ lots


def lot_dispatched(lot_name, exclude=None):
	if not lot_name:
		return 0
	params = {"lot": lot_name, "exclude": exclude or ""}
	return cint(
		frappe.db.sql(
			"""select coalesce(sum(i.qty), 0) from `tabSeedling Dispatch Item` i
			join `tabSeedling Dispatch` d on d.name = i.parent
			where i.lot = %(lot)s and d.docstatus = 1 and d.name != %(exclude)s""",
			params,
		)[0][0]
	)


def lot_dispatched_by_row(lot_name):
	"""{lot_bed row name or '': qty} of submitted dispatches from a lot."""
	return {
		r[0] or "": cint(r[1])
		for r in frappe.db.sql(
			"""select i.lot_bed, sum(i.qty) from `tabSeedling Dispatch Item` i
			join `tabSeedling Dispatch` d on d.name = i.parent
			where i.lot = %s and d.docstatus = 1 group by i.lot_bed""",
			lot_name,
		)
	}


def lot_bed_rows(lot):
	return frappe.get_all(
		"Nursery Lot Bed",
		filters={"parent": lot, "parenttype": "Nursery Lot"},
		fields=["name", "bed", "potting_bed", "variety", "healthy", "in_sick_quarantine", "idx"],
		order_by="idx asc",
	)


@frappe.whitelist()
def lot_beds(lot):
	frappe.has_permission("Nursery Lot", "read", throw=True)
	return lot_bed_rows(lot)


def compute_lot(doc):
	s = settings()
	if doc.get("beds"):
		doc.consignment = doc.beds[0].consignment
	today = getdate(nowdate())

	# --- step plan
	have = {r.step: r for r in doc.steps}
	for step in STEPS:
		if step not in have:
			have[step] = doc.append("steps", {"step": step})
	doc.steps = sorted(doc.steps, key=lambda r: STEPS.index(r.step) if r.step in STEPS else 99)
	for i, r in enumerate(doc.steps, 1):
		r.idx = i

	expected = None
	if doc.consignment:
		expected, arrived = frappe.db.get_value(
			"Seed Consignment", doc.consignment, ["expected_arrival", "arrival_date"]
		) or (None, None)
		doc.seed_arrival_date = arrived
		if arrived and not have["Seed Arrival"].actual_date:
			have["Seed Arrival"].actual_date = arrived
	base = doc.planned_start or expected or getdate(doc.creation or today)
	doc.planned_start = base
	offsets = step_offsets(s)
	first_open = None
	for r in doc.steps:
		r.planned_date = add_days(base, offsets.get(r.step, 0))
		if r.actual_date:
			r.days_late = date_diff(r.actual_date, r.planned_date)
		elif first_open is None:
			first_open = r
			r.days_late = max(0, date_diff(today, r.planned_date))
		else:
			r.days_late = 0

	done = [r for r in doc.steps if r.actual_date]
	last_done = done[-1] if done else None
	doc.stage = STEP_STAGE[last_done.step] if last_done else "Planned"
	if doc.closed:
		doc.stage = "Closed"
	if first_open and not doc.closed:
		doc.next_step = f"{first_open.step} · {frappe.format(first_open.planned_date, 'Date')}"
		doc.days_behind = first_open.days_late or (last_done.days_late if last_done else 0)
	else:
		doc.next_step = ""
		doc.days_behind = 0
	doc.days_behind = max(0, cint(doc.days_behind))

	dates = {r.step: r.actual_date for r in doc.steps}
	doc.bedding_date = dates.get("Seed Bedding")
	doc.germination_date = dates.get("Germination")
	doc.potting_date = dates.get("Potting")
	doc.ready_date = dates.get("Ready")
	# the counts the staff take go into the step rows too
	for step, field in (("Seed Bedding", "seeds_sown"), ("Germination", "germinated"), ("Potting", "potted")):
		n = sum(cint(r.get(field)) for r in (doc.get("beds") or []))
		if n:
			have[step].qty = n

	# --- counts, per bed row: movements and dispatches name their row, else the first row
	rows = doc.get("beds") or []
	if not rows:
		frappe.throw(_("Add at least one bed and variety to the lot."))
	first = rows[0]
	key = {r.name: r for r in rows if r.name}
	def row_of(lot_bed):
		return key.get(lot_bed) or first
	tallies = {id(r): {"sick": 0, "losses": 0, "dispatched": 0} for r in rows}
	for m in doc.movements:
		q = cint(m.qty)
		t = tallies[id(row_of(m.lot_bed))]
		if m.movement in ("To Sick Bed / Quarantine", "To Sick Bed", "To Quarantine"):
			t["sick"] += q
		elif m.movement in ("Recovered / Released", "Sick Bed Recovered", "Quarantine Released"):
			t["sick"] -= q
		elif m.movement == "Loss":
			t["losses"] += q
			if m.from_area and m.from_area != "Bed":
				t["sick"] -= q
	if not doc.is_new():
		for lot_bed, qty in lot_dispatched_by_row(doc.name).items():
			tallies[id(row_of(lot_bed))]["dispatched"] += qty
	if any(t["sick"] < 0 for t in tallies.values()):
		frappe.throw(_("More plants are recorded leaving the sick bed / quarantine than were moved in."))

	for r in rows:
		label = f"{r.variety} on {r.bed}"
		sown = cint(r.seeds_sown)
		if cint(r.germinated) > sown:
			frappe.throw(_("{0}: germinated ({1}) is more than seeds bedded ({2}).").format(label, r.germinated, sown))
		if cint(r.potted) > (cint(r.germinated) or sown):
			frappe.throw(_("{0}: potted ({1}) is more than germinated.").format(label, r.potted))
		t = tallies[id(r)]
		base_count = cint(r.potted) or cint(r.germinated) or sown
		alive = base_count - t["losses"] - t["dispatched"]
		healthy = alive - t["sick"]
		if healthy < 0:
			frappe.throw(_("Lot {0}, {1}: losses, moves and dispatches ({2}) come to more than the {3} plants it holds.").format(
				doc.name or "", label, t["losses"] + t["dispatched"] + t["sick"], base_count))
		r.in_sick_quarantine, r.losses, r.dispatched, r.healthy = t["sick"], t["losses"], t["dispatched"], healthy

	def total(f):
		return sum(cint(r.get(f)) for r in rows)
	# the lot keeps its first row's bed, variety and consignment so older reports still read
	doc.bed, doc.potting_bed, doc.variety, doc.consignment = first.bed, first.potting_bed, first.variety, first.consignment
	doc.seeds_sown, doc.germinated, doc.potted = total("seeds_sown"), total("germinated"), total("potted")
	doc.in_sick_quarantine, doc.losses = total("in_sick_quarantine"), total("losses")
	doc.dispatched, doc.healthy = total("dispatched"), total("healthy")
	sown = cint(doc.seeds_sown)
	base_all = sum(cint(r.potted) or cint(r.germinated) or cint(r.seeds_sown) for r in rows)
	alive_all = doc.healthy + doc.in_sick_quarantine
	doc.germination_rate = flt(cint(doc.germinated) * 100.0 / sown, 1) if sown and doc.germinated else 0
	doc.success_rate = flt((alive_all + doc.dispatched) * 100.0 / sown, 1) if sown else 0
	doc.failure_rate = flt(((sown - base_all) + doc.losses) * 100.0 / sown, 1) if sown else 0
	varieties = list(dict.fromkeys(r.variety for r in rows if r.variety))
	beds = list(dict.fromkeys(r.bed for r in rows if r.bed))
	doc.title = f"{' + '.join(varieties)} · {', '.join(beds)}"


def refresh_lot(name):
	doc = frappe.get_doc("Nursery Lot", name)
	doc.flags.ignore_permissions = True
	doc.save()
	return doc


# ------------------------------------------------------------------ consignments


def compute_consignment(doc):
	rows = doc.get("varieties") or []
	if rows:
		# the variety lines are the order: kg x cost per kg per variety, totals on the consignment
		for r in rows:
			r.amount = flt(flt(r.kg_ordered) * flt(r.cost_per_kg), 2)
			r.est_seeds = cint(flt(r.kg_ordered) * cint(r.seeds_per_kg))
		doc.qty_kg = flt(sum(flt(r.kg_ordered) for r in rows), 3)
		doc.cost = flt(sum(flt(r.amount) for r in rows), 2)
		doc.est_seeds = sum(cint(r.est_seeds) for r in rows)
		kinds = {r.variety for r in rows if r.variety}
		doc.variety = kinds.pop() if len(kinds) == 1 else None
		doc.seeds_per_kg = cint(doc.est_seeds / doc.qty_kg) if doc.qty_kg else 0
	else:
		doc.est_seeds = cint(flt(doc.qty_kg) * cint(doc.seeds_per_kg))
	if doc.arrival_date and doc.status == "Ordered":
		doc.status = "Arrived"
	if doc.expected_arrival:
		end = doc.arrival_date or (nowdate() if doc.status == "Ordered" else None)
		doc.delay_days = max(0, date_diff(end, doc.expected_arrival)) if end else 0
	if not doc.is_new():
		doc.seeds_sown = cint(
			frappe.db.sql(
				"""select coalesce(sum(b.seeds_sown),0) from `tabNursery Lot Bed` b
				where b.consignment=%s and b.parenttype='Nursery Lot'""", doc.name
			)[0][0]
		)
	doc.seeds_remaining = max(0, cint(doc.est_seeds) - cint(doc.seeds_sown))


def refresh_consignment(name):
	if not name or not frappe.db.exists("Seed Consignment", name):
		return
	doc = frappe.get_doc("Seed Consignment", name)
	compute_consignment(doc)
	doc.db_update()


# ------------------------------------------------------------------ reservations


def target_qty(purpose, s=None):
	s = s or settings()
	return cint(cint(s.capacity) * flt(s.get(PURPOSE_FIELD[purpose])) / 100.0)


def reservation_dispatched(name):
	return cint(
		frappe.db.sql(
			"select coalesce(sum(total_qty),0) from `tabSeedling Dispatch` where reservation=%s and docstatus=1",
			name,
		)[0][0]
	)


def compute_reservation(doc):
	s = settings()
	if doc.purpose == "External Sale" and not doc.price_per_seedling:
		doc.price_per_seedling = s.external_price
	if doc.purpose != "External Sale":
		doc.price_per_seedling = doc.deposit = 0
	doc.amount = flt(doc.price_per_seedling) * cint(doc.qty)
	doc.balance_due = flt(doc.amount) - flt(doc.deposit)
	doc.dispatched_qty = 0 if doc.is_new() else reservation_dispatched(doc.name)
	doc.balance_qty = max(0, cint(doc.qty) - cint(doc.dispatched_qty))
	if doc.status != "Cancelled":
		if not doc.dispatched_qty:
			doc.status = "Reserved"
		elif doc.dispatched_qty < cint(doc.qty):
			doc.status = "Partly Dispatched"
		else:
			doc.status = "Fulfilled"
	# share of capacity this purpose is allowed
	others = cint(
		frappe.db.sql(
			"""select coalesce(sum(qty),0) from `tabSeedling Reservation`
			where purpose=%s and status!='Cancelled' and name!=%s""",
			(doc.purpose, doc.name or ""),
		)[0][0]
	)
	mine = 0 if doc.status == "Cancelled" else cint(doc.qty)
	target = target_qty(doc.purpose, s)
	doc.over_target = 1 if target and others + mine > target else 0
	if doc.over_target and mine:
		frappe.msgprint(
			_("{0} reservations now total {1:,} seedlings, above the {2:,} target ({3}% of capacity).").format(
				doc.purpose, others + mine, target, flt(s.get(PURPOSE_FIELD[doc.purpose]))
			),
			indicator="orange",
			alert=True,
		)


def refresh_reservation(name):
	if not name:
		return
	doc = frappe.get_doc("Seedling Reservation", name)
	compute_reservation(doc)
	doc.db_update()


# ------------------------------------------------------------------ form helpers


def _open_lots(bed=None):
	"""One entry per bed row of every open lot: name is the lot, lot_bed the row."""
	lots = frappe.db.sql(
		"""select l.name, b.name as lot_bed, b.bed, b.potting_bed, b.variety, l.stage,
			b.healthy, b.in_sick_quarantine
		from `tabNursery Lot` l join `tabNursery Lot Bed` b on b.parent = l.name and b.parenttype = 'Nursery Lot'
		where l.closed = 0 order by l.creation asc, b.idx asc""",
		as_dict=True,
	)
	if bed:
		lots = [l for l in lots if bed in (l.bed, l.potting_bed)]
	return lots


def _where(lot):
	"""Seedlings stand on the potting bed once potted."""
	if lot.potting_bed and lot.stage in ("Potting", "Maintenance", "Hardening", "Ready"):
		return lot.potting_bed
	return lot.bed


def bed_stage(age, s=None):
	"""The stage a bed planted `age` days ago has reached on the settings'
	timings, counting from seed bedding (the planting date)."""
	off = step_offsets(s)
	base = off["Seed Bedding"]
	stage = "Seed Bedding"
	for step in STEPS[STEPS.index("Seed Bedding"):]:
		if age >= off[step] - base:
			stage = STEP_STAGE[step]
	return stage


def bed_stock(s=None, today=None, open_lots=None):
	"""Plants counted straight from the beds (2026-12-08): an active bed with a
	variety and a planting date that no open lot stands on holds one plant per
	tube, at the stage its age gives. The nursery records its stock bed by bed,
	so without this every figure read 0 until somebody started lots."""
	s = s or settings()
	today = getdate(today or nowdate())
	if open_lots is None:
		open_lots = _open_lots()
	used = set()
	for l in open_lots:
		used.add(l.bed)
		if l.potting_bed:
			used.add(l.potting_bed)
	out = []
	for b in frappe.get_all(
		"Nursery Bed",
		filters={"is_active": 1, "bed_type": ["!=", SICK_BED]},
		fields=["name", "variety", "planting_date", "capacity", "length_tubes", "tubes_across"],
	):
		plants = cint(b.capacity) or cint(b.length_tubes) * cint(b.tubes_across)
		if b.name in used or not b.variety or not b.planting_date or plants <= 0:
			continue
		age = date_diff(today, b.planting_date)
		if age < 0:
			continue
		out.append(frappe._dict(bed=b.name, variety=b.variety, planting_date=str(b.planting_date),
		                        age=age, plants=plants, stage=bed_stage(age, s)))
	return out


@frappe.whitelist()
def daily_check_rows(section=None):
	"""One row per open lot bed row on each active bed (plus each sick bed /
	quarantine area), with today's water need filled in."""
	frappe.has_permission("Nursery Daily Check", "create", throw=True)
	s = settings()
	per_1000 = flt(s.water_l_per_1000)
	bed_filters = {"is_active": 1}
	if section:
		bed_filters["section"] = section
	beds = frappe.get_all(
		"Nursery Bed", filters=bed_filters, fields=["name", "bed_type"], order_by="bed_code asc"
	)
	lots = _open_lots()
	by_bed = {}
	for l in lots:
		by_bed.setdefault(_where(l), []).append(l)
	sick_total = sum(cint(l.in_sick_quarantine) for l in lots)
	rows = []
	for b in beds:
		if b.bed_type == SICK_BED:
			n = sick_total
			rows.append({"bed": b.name, "water_required_l": flt(n * per_1000 / 1000.0, 1)})
			continue
		for l in by_bed.get(b.name, []):
			if l.stage in ("Planned", "Seed Preparation"):
				continue
			rows.append(
				{
					"bed": b.name,
					"lot": l.name,
					"lot_bed": l.lot_bed,
					"variety": l.variety,
					"water_required_l": flt(cint(l.healthy) * per_1000 / 1000.0, 1),
				}
			)
	return rows


@frappe.whitelist()
def review_rows():
	frappe.has_permission("Nursery Monthly Review", "create", throw=True)
	return [
		{"lot": l.name, "variety": l.variety, "stage": l.stage, "healthy_count": l.healthy}
		for l in _open_lots()
		if l.stage not in ("Planned",)
	]


@frappe.whitelist()
def lot_available(lot):
	frappe.has_permission("Nursery Lot", "read", throw=True)
	return cint(frappe.db.get_value("Nursery Lot", lot, "healthy"))


def pick_lot_bed(lot, variety=None, lot_bed=None):
	"""The bed row a dispatch takes from: the named one, else the row of that
	variety with the most healthy plants, else the first row."""
	rows = lot_bed_rows(lot)
	if not rows:
		return None
	if lot_bed:
		return next((r for r in rows if r.name == lot_bed), None)
	pool = [r for r in rows if not variety or r.variety == variety] or rows
	return max(pool, key=lambda r: cint(r.healthy))


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def lots_with_stock(doctype, txt, searchfield, start, page_len, filters):
	"""Link search for dispatch rows: open lots that still hold healthy plants."""
	variety = (filters or {}).get("variety")
	cond = "and b.variety = %(variety)s" if variety else ""
	return frappe.db.sql(
		f"""select l.name, l.title, concat(sum(b.healthy), ' healthy · ', l.stage)
		from `tabNursery Lot` l join `tabNursery Lot Bed` b on b.parent = l.name and b.parenttype = 'Nursery Lot'
		where l.closed = 0 and b.healthy > 0 {cond}
		and (l.name like %(txt)s or b.variety like %(txt)s or b.bed like %(txt)s)
		group by l.name, l.title, l.stage, l.creation
		order by field(l.stage, 'Ready', 'Hardening', 'Maintenance', 'Potting') desc, sum(b.healthy) desc
		limit %(start)s, %(page_len)s""",
		{"txt": f"%{txt}%", "variety": variety, "start": cint(start), "page_len": cint(page_len)},
	)


# ------------------------------------------------------------------ dashboard


def _rows(sql, params=None):
	return frappe.db.sql(sql, params or {}, as_dict=True)


@frappe.whitelist()
def dashboard(from_date=None, to_date=None, variety=None):
	if not frappe.has_permission("Nursery Lot", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	s = settings()
	to_date = getdate(to_date or nowdate())
	from_date = getdate(from_date or add_days(to_date, -89))
	p = {"from": from_date, "to": to_date, "variety": variety or ""}
	vcond = "and l.variety = %(variety)s" if variety else ""
	capacity = cint(s.capacity)

	# one entry per bed row of each lot: a lot holding two beds or varieties shows twice
	vcond = "and b.variety = %(variety)s" if variety else ""
	lots = _rows(
		f"""select l.name, b.name as lot_bed, b.bed, b.potting_bed, b.variety, l.stage, b.seeds_sown,
			b.germinated, b.potted, b.healthy, b.in_sick_quarantine, b.losses, b.dispatched,
			l.success_rate, l.failure_rate, l.germination_rate, l.days_behind, l.next_step, l.closed,
			b.consignment, l.bedding_date, l.potting_date, l.intended_use
		from `tabNursery Lot` l join `tabNursery Lot Bed` b on b.parent = l.name and b.parenttype = 'Nursery Lot'
		where 1=1 {vcond} order by l.creation, b.idx""",
		p,
	)
	for l in lots:
		# per-row rates, so a two-variety lot does not show one lot-wide figure twice
		sown_r = cint(l.seeds_sown)
		base_r = cint(l.potted) or cint(l.germinated) or sown_r
		alive_r = cint(l.healthy) + cint(l.in_sick_quarantine)
		l.germination_rate = flt(cint(l.germinated) * 100.0 / sown_r, 1) if sown_r and l.germinated else 0
		l.success_rate = flt((alive_r + cint(l.dispatched)) * 100.0 / sown_r, 1) if sown_r else 0
		l.failure_rate = flt(((sown_r - base_r) + cint(l.losses)) * 100.0 / sown_r, 1) if sown_r else 0
	steps = _rows(
		"""select parent, step, planned_date, actual_date, days_late, qty
		from `tabNursery Lot Step` where parenttype='Nursery Lot' order by parent, idx"""
	)
	by_lot = {}
	for r in steps:
		by_lot.setdefault(r.parent, []).append(r)
	open_lots = [l for l in lots if not l.closed]
	for l in lots:
		l.steps = by_lot.get(l.name, [])
		l.alive = cint(l.healthy) + cint(l.in_sick_quarantine)
		l.where = _where(l)

	bstock = [b for b in bed_stock(s) if not variety or b.variety == variety]
	bed_plants = sum(b.plants for b in bstock)
	alive = sum(l.alive for l in open_lots) + bed_plants
	healthy = sum(cint(l.healthy) for l in open_lots) + bed_plants
	ready = sum(cint(l.healthy) for l in open_lots if l.stage in ("Ready", "Hardening")) + sum(
		b.plants for b in bstock if b.stage in ("Ready", "Hardening"))
	sown_all = sum(cint(l.seeds_sown) for l in lots)
	dispatched_all = sum(cint(l.dispatched) for l in lots)

	kpis = {
		"capacity": capacity,
		"alive": alive,
		"healthy": healthy,
		"sick": sum(cint(l.in_sick_quarantine) for l in open_lots),
		"ready": ready,
		"seeds_bedded": sum(cint(l.seeds_sown) for l in open_lots),
		"open_lots": len({l.name for l in open_lots}),
		"bed_stock_beds": len(bstock),
		"bed_stock": bed_plants,
		"late_lots": len({l.name for l in open_lots if cint(l.days_behind) > 0}),
		"utilisation": flt(alive * 100.0 / capacity, 1) if capacity else 0,
		"dispatched": dispatched_all,
		"success": flt(sum(l.alive + cint(l.dispatched) for l in lots) * 100.0 / sown_all, 1) if sown_all else 0,
		"failure": flt(
			sum((cint(l.seeds_sown) - (cint(l.potted) or cint(l.germinated) or cint(l.seeds_sown))) + cint(l.losses) for l in lots)
			* 100.0
			/ sown_all,
			1,
		)
		if sown_all
		else 0,
	}

	stages = []
	for st in STAGES[:-1]:
		these = [l for l in open_lots if l.stage == st]
		bs = [b for b in bstock if b.stage == st]
		stages.append({"stage": st, "lots": len({l.name for l in these}),
		               "plants": sum(l.alive for l in these) + sum(b.plants for b in bs),
		               "beds": len(bs), "seeds": sum(cint(l.seeds_sown) for l in these)})

	varieties = {}
	for l in lots:
		v = varieties.setdefault(l.variety, {"variety": l.variety, "lots": 0, "sown": 0, "germinated": 0,
		                                    "alive": 0, "losses": 0, "dispatched": 0, "failed": 0})
		v["lots"] += 1
		v["sown"] += cint(l.seeds_sown)
		v["germinated"] += cint(l.germinated)
		v["alive"] += l.alive
		v["losses"] += cint(l.losses)
		v["dispatched"] += cint(l.dispatched)
		v["failed"] += (cint(l.seeds_sown) - (cint(l.potted) or cint(l.germinated) or cint(l.seeds_sown))) + cint(l.losses)
	for b in bstock:
		v = varieties.setdefault(b.variety, {"variety": b.variety, "lots": 0, "sown": 0, "germinated": 0,
		                                    "alive": 0, "losses": 0, "dispatched": 0, "failed": 0})
		v["alive"] += b.plants
		v["beds"] = v.get("beds", 0) + 1
	for v in varieties.values():
		v["success"] = flt((v["alive"] + v["dispatched"]) * 100.0 / v["sown"], 1) if v["sown"] else 0
		v["failure"] = flt(v["failed"] * 100.0 / v["sown"], 1) if v["sown"] else 0
		v["germination"] = flt(v["germinated"] * 100.0 / v["sown"], 1) if v["sown"] and v["germinated"] else 0

	beds = _rows(
		"""select b.name, b.bed_type, b.variety, b.planting_date, b.length_tubes, b.tubes_across,
			b.capacity, b.is_active, b.section, coalesce(cs.section_name, b.section) as section_name
		from `tabNursery Bed` b left join `tabCoffee Section` cs on cs.name = b.section
		order by coalesce(cs.section_name, b.section), b.bed_code"""
	)
	by_bed_stock = {b.bed: b for b in bstock}
	for b in beds:
		b.lots = [
			{"name": l.name, "variety": l.variety, "stage": l.stage, "healthy": l.healthy,
			 "sick": l.in_sick_quarantine}
			for l in open_lots
			if l.where == b.name
		]
		b.plants = sum(cint(x["healthy"]) + cint(x["sick"]) for x in b.lots)
		b.stock = by_bed_stock.get(b.name)
		if b.stock:
			b.plants = b.stock.plants
		if b.bed_type == SICK_BED:
			b.plants = kpis["sick"]
		b.occupancy = flt(b.plants * 100.0 / cint(b.capacity), 1) if cint(b.capacity) else None

	# allocation
	res = _rows(
		"""select name, purpose, status, customer, recipient, variety, qty, dispatched_qty, balance_qty,
			wanted_by, reserved_on, amount, deposit, balance_due
		from `tabSeedling Reservation` order by coalesce(wanted_by, reserved_on)"""
	)
	allocation = []
	for pu in PURPOSES:
		live = [r for r in res if r.purpose == pu and r.status != "Cancelled"]
		disp = cint(
			frappe.db.sql(
				"select coalesce(sum(total_qty),0) from `tabSeedling Dispatch` where purpose=%s and docstatus=1",
				pu,
			)[0][0]
		)
		allocation.append({
			"purpose": pu,
			"pct": flt(s.get(PURPOSE_FIELD[pu])),
			"target": target_qty(pu, s),
			"reserved": sum(cint(r.qty) for r in live),
			"open": sum(cint(r.balance_qty) for r in live),
			"dispatched": disp,
		})
	open_res = [r for r in res if r.status in ("Reserved", "Partly Dispatched")]
	ready_by_variety = {}
	for l in open_lots:
		if l.stage in ("Ready", "Hardening"):
			ready_by_variety[l.variety] = ready_by_variety.get(l.variety, 0) + cint(l.healthy)
	for b in bstock:
		if b.stage in ("Ready", "Hardening"):
			ready_by_variety[b.variety] = ready_by_variety.get(b.variety, 0) + b.plants

	consignments = _rows(
		"""select name, variety, supplier, status, qty_kg, est_seeds, order_date, expected_arrival,
			arrival_date, delay_days, delay_reason, germination_test_pct, cost, seeds_sown, seeds_remaining
		from `tabSeed Consignment` order by expected_arrival desc"""
	)

	daily = _rows(
		"""select d.check_date as date, count(*) as beds,
			sum(case when r.pests_found=1 or r.diseases_found=1 then 1 else 0 end) as pd,
			sum(r.water_required_l) as water_required, sum(r.water_applied_l) as water_applied,
			sum(case when r.weed_level in ('Moderate','Heavy') then 1 else 0 end) as weedy,
			sum(case when r.weeded=1 then 1 else 0 end) as weeded,
			sum(r.losses) as losses, sum(r.to_sick_quarantine) as to_sick
		from `tabNursery Daily Check` d join `tabNursery Daily Check Row` r on r.parent=d.name
		where d.docstatus=1 and d.check_date between %(from)s and %(to)s
		group by d.check_date order by d.check_date""",
		p,
	)
	pd_log = _rows(
		"""select d.check_date as date, r.bed, r.lot, r.variety, r.pest_disease, r.severity,
			r.plants_affected, r.action_taken, r.pests_found, r.diseases_found
		from `tabNursery Daily Check` d join `tabNursery Daily Check Row` r on r.parent=d.name
		where d.docstatus=1 and (r.pests_found=1 or r.diseases_found=1)
			and d.check_date between %(from)s and %(to)s
		order by d.check_date desc limit 20""",
		p,
	)
	last_check = frappe.db.sql(
		"select max(check_date) from `tabNursery Daily Check` where docstatus=1"
	)[0][0]

	monthly = _rows(
		"""select month, total_man_days as man_days, total_labour_cost as labour_cost,
			total_fertiliser_cost as fertiliser_cost, name
		from `tabNursery Monthly Review` where docstatus=1 order by month desc limit 12"""
	)
	monthly.reverse()
	latest_review = monthly[-1].name if monthly else None
	labour = _rows(
		"""select activity, sum(man_days) as man_days, sum(cost) as cost from `tabNursery Labour Row`
		where parent=%s group by activity order by sum(man_days) desc""",
		latest_review,
	) if latest_review else []
	fert = _rows(
		"""select product, input_type, sum(qty) as qty, max(uom) as uom, sum(cost) as cost
		from `tabNursery Fertiliser Row` where parent=%s group by product, input_type
		order by sum(cost) desc""",
		latest_review,
	) if latest_review else []
	development = _rows(
		"""select r.lot, r.variety, r.stage, r.leaf_pairs, r.height_cm, r.healthy_count, m.month
		from `tabNursery Development Row` r join `tabNursery Monthly Review` m on m.name=r.parent
		where m.docstatus=1 order by m.month, r.idx"""
	)

	spend_cat = _rows(
		"""select i.category, sum(i.amount) as amount, count(*) as n_lines
		from `tabNursery Purchase Item` i join `tabNursery Purchase` p on p.name=i.parent
		where p.purchase_date between %(from)s and %(to)s group by i.category order by sum(i.amount) desc""",
		p,
	)
	spend_month = _rows(
		"""select date_format(purchase_date, '%%Y-%%m') as month, sum(total) as amount
		from `tabNursery Purchase` where purchase_date >= %(since)s
		group by date_format(purchase_date, '%%Y-%%m') order by 1""",
		{"since": get_first_day(add_months(to_date, -11))},
	)
	purchases = _rows(
		"""select p.name, p.purchase_date, p.supplier, p.reference, p.total,
			group_concat(distinct i.category order by i.category separator ', ') as categories
		from `tabNursery Purchase` p left join `tabNursery Purchase Item` i on i.parent=p.name
		where p.purchase_date between %(from)s and %(to)s
		group by p.name order by p.purchase_date desc limit 30""",
		p,
	)
	dispatches = _rows(
		"""select name, dispatch_date, purpose, recipient, reservation, total_qty
		from `tabSeedling Dispatch` where docstatus=1 and dispatch_date between %(from)s and %(to)s
		order by dispatch_date desc limit 30""",
		p,
	)

	return {
		"season": s.season_label,
		"from_date": str(from_date),
		"to_date": str(to_date),
		"alert_pct": flt(s.sick_bed_alert_pct),
		"varieties_list": sorted({l.variety for l in lots} | {b.variety for b in bed_stock(s)}),
		"kpis": kpis,
		"stages": stages,
		"varieties": sorted(varieties.values(), key=lambda v: -v["sown"]),
		"beds": beds,
		"lots": lots,
		"allocation": allocation,
		"reservations": open_res,
		"ready_by_variety": ready_by_variety,
		"consignments": consignments,
		"daily": daily,
		"pd_log": pd_log,
		"last_check": str(last_check) if last_check else None,
		"monthly": monthly,
		"labour": labour,
		"fertiliser": fert,
		"development": development,
		"spend_by_category": spend_cat,
		"spend_by_month": spend_month,
		"purchases": purchases,
		"dispatches": dispatches,
	}


# ------------------------------------------------------------------ setup


SETTINGS_DEFAULTS = {
	"capacity": 300000,
	"csr_pct": 10,
	"infilling_pct": 40,
	"external_pct": 50,
	"days_seed_prep": 2,
	"days_prep_to_bedding": 3,
	"days_to_germination": 45,
	"days_germination_to_potting": 20,
	"days_potting_to_hardening": 150,
	"days_hardening_to_ready": 30,
	"water_l_per_1000": 60,
	"sick_bed_alert_pct": 5,
}


def ensure_settings():
	"""A Single's JSON defaults are never stored until someone saves it, and an
	unsaved Single reads 0 for every number - so write them once."""
	try:
		if cint(frappe.db.get_single_value("Coffee Nursery Settings", "capacity")):
			return
		for field, value in SETTINGS_DEFAULTS.items():
			if not frappe.db.get_single_value("Coffee Nursery Settings", field):
				frappe.db.set_single_value("Coffee Nursery Settings", field, value)
		frappe.clear_document_cache("Coffee Nursery Settings", "Coffee Nursery Settings")
	except Exception:
		frappe.log_error(title="Coffee nursery: could not set default settings")


# ------------------------------------------------------------------ workspace


@frappe.whitelist()
def workspace_summary():
	"""Small, fast figures for the Coffee Nursery workspace strip and alerts."""
	if not frappe.has_permission("Nursery Lot", "read"):
		return {}
	s = settings()
	today = getdate(nowdate())
	lots = frappe.db.sql(
		"""select coalesce(sum(healthy),0), coalesce(sum(in_sick_quarantine),0),
			coalesce(sum(case when stage in ('Ready','Hardening') then healthy else 0 end),0),
			coalesce(sum(case when days_behind > 0 then 1 else 0 end),0), count(*)
		from `tabNursery Lot` where closed = 0"""
	)[0]
	healthy, sick, ready, late, open_lots = (cint(x) for x in lots)
	bstock = bed_stock(s, today)
	healthy += sum(b.plants for b in bstock)
	ready += sum(b.plants for b in bstock if b.stage in ("Ready", "Hardening"))
	alive = healthy + sick
	last_check = frappe.db.sql("select max(check_date) from `tabNursery Daily Check` where docstatus=1")[0][0]
	overdue = frappe.db.sql(
		"""select count(*), coalesce(sum(balance_qty),0) from `tabSeedling Reservation`
		where status in ('Reserved','Partly Dispatched') and wanted_by < %s""",
		today,
	)[0]
	awaited = frappe.db.sql(
		"""select count(*) from `tabSeed Consignment` where status='Ordered' and expected_arrival < %s""", today
	)[0][0]
	counts = {}
	for dt in ("Nursery Lot", "Nursery Bed", "Seed Consignment", "Seedling Reservation", "Seedling Dispatch",
	           "Nursery Daily Check", "Nursery Monthly Review", "Nursery Purchase"):
		counts[dt] = frappe.db.count(dt)
	counts["open_reservations"] = frappe.db.count(
		"Seedling Reservation", {"status": ["in", ["Reserved", "Partly Dispatched"]]}
	)
	return {
		"capacity": cint(s.capacity),
		"alive": alive,
		"healthy": healthy,
		"ready": ready,
		"sick": sick,
		"open_lots": open_lots,
		"bed_stock_beds": len(bstock),
		"late_lots": cint(late),
		"utilisation": flt(alive * 100.0 / cint(s.capacity), 1) if cint(s.capacity) else 0,
		"last_check": str(last_check) if last_check else None,
		"days_since_check": date_diff(today, last_check) if last_check else None,
		"overdue_reservations": cint(overdue[0]),
		"overdue_seedlings": cint(overdue[1]),
		"late_consignments": cint(awaited),
		"counts": counts,
	}
