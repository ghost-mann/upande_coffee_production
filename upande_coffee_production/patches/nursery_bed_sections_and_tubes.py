"""Nursery Bed: section became a link to Coffee Section and length moved from metres to tubes.

Old free-text sections ("Germination shade") and metre lengths cannot be mapped, so they
are kept in the bed's notes and the section is cleared for someone to pick A to E.
"""

import frappe
from frappe.utils import flt


def execute():
	has_len = frappe.db.has_column("Nursery Bed", "length_m")
	cols = "name, section, notes" + (", length_m, width_m" if has_len else "")
	for b in frappe.db.sql(f"select {cols} from `tabNursery Bed`", as_dict=True):
		keep = []
		bad_section = b.section and not frappe.db.exists("Coffee Section", b.section)
		if bad_section:
			keep.append(f"Area (before sections): {b.section}")
		if has_len and flt(b.length_m):
			keep.append(f"Size (before tubes): {flt(b.length_m):g} m × {flt(b.width_m):g} m")
		if not keep:
			continue
		notes = "\n".join(keep + ([b.notes] if b.notes else []))
		values = {"notes": notes}
		if bad_section:
			values["section"] = None
		frappe.db.set_value("Nursery Bed", b.name, values, update_modified=False)
