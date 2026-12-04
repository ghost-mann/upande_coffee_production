"""Coffee sections from the cost center tree.

Each group cost center under the settings' parent is a section; its child
cost centers that share a name with a Warehouse are its blocks (on Kaitet,
"Endebess SECTION B - KL" > "A1 - KL", and Warehouse "A1 - KL").
"""

import re

import frappe
from frappe import _


def settings():
	return frappe.get_cached_doc("Coffee Field Settings")


def section_title(cost_center):
	m = re.search(r"section\s+(\w+)", cost_center or "", re.I)
	if m:
		return f"Section {m.group(1).upper()}"
	return re.sub(r"\s+-\s+\w+$", "", cost_center or "").strip()


def block_cost_centers(section_cc):
	kids = frappe.get_all("Cost Center", filters={"parent_cost_center": section_cc, "is_group": 0}, pluck="name")
	return [k for k in kids if frappe.db.exists("Warehouse", k)]


def section_of_block(block):
	"""The Coffee Section a block belongs to: through its own cost center's parent."""
	parent = frappe.db.get_value("Cost Center", block, "parent_cost_center")
	if parent and frappe.db.exists("Coffee Section", parent):
		return parent
	row = frappe.db.get_value("Coffee Section Block", {"block": block, "parenttype": "Coffee Section"}, "parent")
	return row


@frappe.whitelist()
def load_sections():
	frappe.only_for(("System Manager", "Coffee Harvest Manager"))
	s = settings()
	parent = s.sections_parent_cost_center
	if not parent:
		frappe.throw(_("Set 'Sections are under' in Coffee Field Settings first."))
	made = rows = 0
	for cc in frappe.get_all("Cost Center", filters={"parent_cost_center": parent, "is_group": 1}, pluck="name"):
		blocks = block_cost_centers(cc)
		if not blocks:
			continue
		if frappe.db.exists("Coffee Section", cc):
			doc = frappe.get_doc("Coffee Section", cc)
		else:
			doc = frappe.new_doc("Coffee Section")
			doc.update({"cost_center": cc, "section_name": section_title(cc), "farm": s.rain_farm})
			made += 1
		have = {r.block for r in doc.blocks}
		taken = set(frappe.get_all("Coffee Section Block", filters={"parenttype": "Coffee Section", "parent": ["!=", cc]}, pluck="block"))
		for b in blocks:
			if b in have or b in taken:
				continue
			prof = frappe.db.get_value("Coffee Block Profile", {"block": b}, ["area_ha", "variety_protocol"], as_dict=True) or {}
			doc.append("blocks", {"block": b, "ha": prof.get("area_ha"), "variety": prof.get("variety_protocol")})
			rows += 1
		doc.save()
	return {"sections": made, "blocks": rows}
