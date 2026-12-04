"""Census import: the farm's tree census workbook into Coffee Sections and Block Profiles.

Columns are found by their header text (the row holding "Sub-BLOCK"), so a
reordered sheet still reads. Rows end at the grand-total row ("GT"). A row
whose Ha is not a number or whose metre spacing does not parse is skipped
and logged; so is a block with no Warehouse or no section. Nothing is
guessed.
"""

import re

import frappe
from frappe.utils import cint, flt, now_datetime

from upande_coffee_production.coffee_field.calc import parse_spacing
from upande_coffee_production.coffee_field.doctype.coffee_section.coffee_section import compute_block_row
from upande_coffee_production.coffee_field.sections import section_of_block, section_title

HEADERS = {
	"group": "block",
	"block": "sub-block",
	"ha": "ha",
	"spacing_m": "spacing (m)",
	"sheet_per_ha": "per ha (calculated)",
	"mature": "mature",
	"young": "young",
	"infills": "infills",
	"dead": "dead",
	"sheet_potential": "block potential",
	"age": "age",
	"variety": "variety",
	"irrigation": "irrigation",
	"cycle": "conversion cycle",
}


def norm(v):
	return re.sub(r"\s+", " ", str(v or "")).strip().casefold()


def _num(v):
	if v is None or v == "":
		return 0.0
	if isinstance(v, (int, float)):
		return float(v)
	try:
		return float(str(v).strip())
	except ValueError:
		return None


def read_census(path, sheet=None):
	"""-> (rows, problems). rows: dicts keyed as HEADERS; problems: log lines."""
	import openpyxl

	wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
	name = sheet if sheet in wb.sheetnames else next((n for n in wb.sheetnames if norm(n) == norm(sheet)), None)
	if not name:
		name = next((n for n in wb.sheetnames if "census" in n.lower()), wb.sheetnames[0])
	ws = wb[name]
	cols, rows, problems = None, [], []
	for i, r in enumerate(ws.iter_rows(values_only=True), 1):
		if cols is None:
			labels = [norm(v) for v in r]
			if "sub-block" in labels:
				cols = {}
				for key, label in HEADERS.items():
					if label in labels:
						cols[key] = labels.index(label)
				missing = [HEADERS[k] for k in ("block", "ha", "spacing_m", "mature", "dead") if k not in cols]
				if missing:
					raise frappe.ValidationError(f"Census sheet '{name}' has no column for: {', '.join(missing)}")
			continue
		get = lambda k: r[cols[k]] if k in cols and cols[k] < len(r) else None  # noqa: E731
		block = get("block")
		if norm(block) == "gt" or norm(get("group")) == "gt":
			break
		if not norm(block):
			continue
		ha, spacing = _num(get("ha")), parse_spacing(get("spacing_m"))
		if not ha or not spacing:
			problems.append(f"Row {i} ({str(block).strip()}): skipped, Ha '{get('ha')}' or spacing '{get('spacing_m')}' does not read")
			continue
		counts = {k: _num(get(k)) for k in ("mature", "young", "infills", "dead")}
		if any(v is None for v in counts.values()):
			problems.append(f"Row {i} ({str(block).strip()}): skipped, a tree count is not a number")
			continue
		rows.append({
			"row": i, "group": str(get("group") or "").strip(), "block": str(block).strip(), "ha": ha,
			"row_m": spacing[0], "tree_m": spacing[1], **{k: int(v) for k, v in counts.items()},
			"sheet_per_ha": _num(get("sheet_per_ha")) or 0, "sheet_potential": _num(get("sheet_potential")) or 0,
			"year_planted": str(get("age") or "").strip(), "variety": str(get("variety") or "").strip(),
			"irrigated": 1 if norm(get("irrigation")) == "irrigated" else 0, "cycle_year": str(get("cycle") or "").strip(),
		})
	if cols is None:
		raise frappe.ValidationError(f"Census sheet '{name}' has no header row with 'Sub-BLOCK'.")
	return rows, problems


def warehouse_index():
	idx = {}
	for w in frappe.get_all("Warehouse", filters={"is_group": 0}, fields=["name", "warehouse_name"]):
		idx.setdefault(norm(w.warehouse_name), w.name)
		idx.setdefault(norm(w.name), w.name)
	return idx


def variety_index():
	idx = {norm(v): v for v in frappe.get_all("Coffee Variety Protocol", pluck="name")}
	for a in frappe.get_all("Coffee Variety Alias", filters={"parenttype": "Coffee Field Settings"}, fields=["alias", "variety"]):
		idx[norm(a.alias)] = a.variety
	return idx


def apply_census(rows, census_date):
	"""Write census rows into their sections and block profiles. -> (imported, log lines)."""
	wh, var = warehouse_index(), variety_index()
	log, by_section, imported = [], {}, 0
	for r in rows:
		block = wh.get(norm(r["block"]))
		if not block:
			log.append(f"Row {r['row']} ({r['block']}): no Warehouse with this name; skipped")
			continue
		section = section_of_block(block)
		if not section:
			log.append(f"Row {r['row']} ({r['block']}): {block} is in no Coffee Section (its cost center's parent is not a section); skipped")
			continue
		variety = var.get(norm(r["variety"]))
		if r["variety"] and not variety:
			log.append(f"Row {r['row']} ({r['block']}): variety '{r['variety']}' not known; add it to the census variety names in Coffee Field Settings")
		by_section.setdefault(section, []).append((block, variety, r))
	for section, items in by_section.items():
		doc = frappe.get_doc("Coffee Section", section)
		current = {row.block: row for row in doc.blocks}
		for block, variety, r in items:
			row = current.get(block) or doc.append("blocks", {"block": block})
			row.update({
				"variety": variety or row.variety, "ha": r["ha"], "row_spacing_m": r["row_m"], "tree_spacing_m": r["tree_m"],
				"mature": r["mature"], "young": r["young"], "infills": r["infills"], "dead": r["dead"],
				"year_planted": r["year_planted"], "irrigated": r["irrigated"], "cycle_year": r["cycle_year"],
				"sheet_per_ha": r["sheet_per_ha"], "sheet_potential": r["sheet_potential"], "census_date": census_date,
			})
			current[block] = row
			imported += 1
		doc.save()
		for row in doc.blocks:
			if row.census_date and str(row.census_date) == str(census_date):
				update_block_profile(row, log)
				if row.sheet_mismatch:
					log.append(f"{row.block}: the sheet's potential ({flt(row.sheet_potential):,.0f}) differs from spacing x ha ({flt(row.potential):,.0f})")
	return imported, log


def update_block_profile(row, log):
	"""Keep Teddy's Block Profile in step. His effective trees = tree_count - gap_count,
	so planted positions (live + dead) and dead go in, and effective trees come out as live."""
	name = frappe.db.get_value("Coffee Block Profile", {"block": row.block}, "name")
	prof = frappe.get_doc("Coffee Block Profile", name) if name else frappe.new_doc("Coffee Block Profile")
	if not name:
		prof.block = row.block
		if not row.variety:
			log.append(f"{row.block}: no Block Profile and no variety; profile not created")
			return
	prof.area_ha = row.ha
	prof.tree_count = cint(row.capacity)
	prof.gap_count = cint(row.dead)
	if row.variety:
		prof.variety_protocol = row.variety
	prof.flags.ignore_permissions = True
	prof.save()


def import_census(doc):
	path = frappe.get_doc("File", {"file_url": doc.census_file}).get_full_path()
	try:
		rows, problems = read_census(path, doc.sheet)
		imported, log = apply_census(rows, doc.census_date)
	except frappe.ValidationError as e:
		doc.db_set({"status": "Failed", "log": str(e)})
		raise
	lines = problems + log
	doc.db_set({
		"status": "Imported", "blocks_imported": imported, "rows_skipped": len(rows) - imported + len(problems),
		"log": f"{now_datetime():%Y-%m-%d %H:%M}: {imported} blocks imported\n" + "\n".join(lines),
	})
	return {"imported": imported, "log": lines}
