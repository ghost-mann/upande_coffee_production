"""Sick bed and quarantine become one area; a nursery lot holds bed rows.

Old values are mapped to the merged ones, daily-check rows add their two old
move columns into one, and every lot without bed rows gets one row from its
old bed / variety / consignment / counts. Old columns are still in the
database after migrate, so they are read straight from it.
"""

import frappe
from frappe.utils import cint

SICK = "Sick Bed / Quarantine"


def _has(dt, col):
	return frappe.db.has_column(dt, col)


def execute():
	frappe.db.sql("update `tabNursery Bed` set bed_type=%s where bed_type in ('Sick Bed','Quarantine')", SICK)
	frappe.db.sql("""update `tabNursery Lot Movement` set movement='To Sick Bed / Quarantine'
		where movement in ('To Sick Bed','To Quarantine')""")
	frappe.db.sql("""update `tabNursery Lot Movement` set movement='Recovered / Released'
		where movement in ('Sick Bed Recovered','Quarantine Released')""")
	frappe.db.sql("update `tabNursery Lot Movement` set from_area=%s where from_area in ('Sick Bed','Quarantine')", SICK)

	if _has("Nursery Daily Check Row", "to_sick_bed"):
		extra = "+ coalesce(to_quarantine,0)" if _has("Nursery Daily Check Row", "to_quarantine") else ""
		frappe.db.sql(f"""update `tabNursery Daily Check Row`
			set to_sick_quarantine = coalesce(to_sick_bed,0) {extra}
			where coalesce(to_sick_quarantine,0) = 0""")

	have_rows = set(frappe.get_all("Nursery Lot Bed", filters={"parenttype": "Nursery Lot"}, pluck="parent"))
	for lot in frappe.get_all("Nursery Lot", fields=["name", "bed", "potting_bed", "variety", "consignment",
	                                                    "seeds_sown", "germinated", "potted"]):
		if lot.name in have_rows or not lot.bed or not lot.variety:
			continue
		doc = frappe.get_doc("Nursery Lot", lot.name)
		doc.append("beds", {"bed": lot.bed, "potting_bed": lot.potting_bed, "variety": lot.variety,
		                    "consignment": lot.consignment, "seeds_sown": cint(lot.seeds_sown),
		                    "germinated": cint(lot.germinated), "potted": cint(lot.potted)})
		doc.flags.ignore_permissions = True
		doc.flags.ignore_links = True
		try:
			doc.save()
		except Exception:
			# keep the row even if today's counts no longer add up; the lot shows it on next save
			frappe.db.rollback()
			doc = frappe.get_doc("Nursery Lot", lot.name)
			row = doc.append("beds", {"bed": lot.bed, "potting_bed": lot.potting_bed, "variety": lot.variety,
			                          "consignment": lot.consignment, "seeds_sown": cint(lot.seeds_sown),
			                          "germinated": cint(lot.germinated), "potted": cint(lot.potted)})
			row.db_insert()
			frappe.log_error(title=f"Nursery lot {lot.name}: bed row added, counts not recomputed")
		frappe.db.commit()
