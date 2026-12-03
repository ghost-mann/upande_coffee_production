# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

"""The Coffee Production tile on the v16 desk.

Frappe's own icon generation can abort part-way ("'NoneType' object has no
attribute 'startswith'" from another app's icon), so the tile is made here.
Frappe also draws each user's desk from their saved Desktop Layout and adds
nothing to it for apps installed later, so the tile has to be put there too.

The nursery and the Coffee Production tile first lived in upande_coffee; a
tile that app made is taken over here rather than duplicated.
"""

import json

import frappe

APP = "upande_coffee_production"
OLD_APP = "upande_coffee"  # where these tiles were first made
LABEL = "Coffee Production"
LOGO = "/assets/upande_coffee_production/images/upande-coffee-production-logo.svg"
TILES = [
	# the nursery, crop nutrition, scouting and field production all open from here
	(LABEL, "/app/coffee-production", LOGO),
]
# tiles this app once shipped and has since folded into another one
RETIRED = ["Coffee Nursery"]
# Frappe makes a "Link" desk icon for every Workspace Sidebar; these areas open
# from the Coffee Production page instead, so their own icons stay hidden
SUB_AREAS = ["Coffee Nursery", "Field Production"]


def ensure_desktop_icon():
	for label in RETIRED:
		try:
			_retire(label)
		except Exception:
			frappe.log_error(title=f"Coffee: could not remove the old {label} desk tile")
	try:
		_hide_sub_areas()
	except Exception:
		frappe.log_error(title="Coffee Production: could not hide the sub-area desk icons")
	for label, link, logo in TILES:
		try:
			icon = _icon(label, link, logo)
			_add_to_saved_layouts(icon)
		except Exception:
			frappe.log_error(title=f"Coffee: could not set up the {label} desk tile")
	# Frappe caches each user's desk tiles, and saving a non-standard tile only
	# clears its owner's cache: everyone else would not see the tile until the
	# site cache was cleared. Clear them all.
	frappe.cache.delete_key("desktop_icons")
	frappe.cache.delete_key("bootinfo")


def _hide_sub_areas():
	# the sidebar header draws the icon's logo, so they carry the Coffee
	# Production badge rather than a bare initial
	for name in frappe.get_all(
		"Desktop Icon", filters={"icon_type": "Link", "link_to": ("in", SUB_AREAS)}, pluck="name"
	):
		frappe.db.set_value("Desktop Icon", name, {"hidden": 1, "logo_url": LOGO}, update_modified=False)


def _retire(label):
	"""Drop a tile this app made, and take it out of every saved layout. A
	site's own tile with the same label is left alone."""
	name = frappe.db.get_value("Desktop Icon", {"label": label, "app": ("in", (APP, OLD_APP))})
	if name:
		frappe.delete_doc("Desktop Icon", name, ignore_permissions=True, force=True)
	if not frappe.db.exists("DocType", "Desktop Layout"):
		return
	for row in frappe.get_all("Desktop Layout", fields=["name", "layout"]):
		try:
			layout = json.loads(row.layout or "[]")
		except ValueError:
			continue
		if not isinstance(layout, list) or not _drop(layout, label):
			continue
		frappe.db.set_value("Desktop Layout", row.name, "layout", json.dumps(layout), update_modified=False)
		frappe.cache.hdel("desktop_icons", row.name)
		frappe.cache.hdel("bootinfo", row.name)


def _drop(entries, label):
	"""Remove this app's entries with the label, at any depth; True if any went."""
	gone = False
	for e in list(entries or []):
		if not isinstance(e, dict):
			continue
		if e.get("label") == label and e.get("app") in (APP, OLD_APP):
			entries.remove(e)
			gone = True
		elif _drop(e.get("child_icons"), label):
			gone = True
	return gone


def _icon(label=LABEL, link="/app/coffee-production", logo=LOGO):
	name = frappe.db.get_value("Desktop Icon", {"label": label})
	if name:
		icon = frappe.get_doc("Desktop Icon", name)
		# a tile this app (or upande_coffee before it) made keeps the current
		# logo; a site's own tile stays as it is
		if icon.app in (APP, OLD_APP) and (icon.logo_url != logo or icon.app != APP):
			icon.db_set({"logo_url": logo, "app": APP}, update_modified=False)
		return icon
	icon = frappe.get_doc(
		{
			"doctype": "Desktop Icon",
			"label": label,
			"icon_type": "App",
			"link_type": "External",
			"link": link,
			"app": APP,
			"logo_url": logo,
			"bg_color": "gray",
			# not standard: a standard icon saved in developer mode is
			# exported back into the app as JSON
			"standard": 0,
			"hidden": 0,
		}
	)
	icon.insert(ignore_permissions=True)
	return icon


def _add_to_saved_layouts(icon):
	"""Append the tile to every saved layout that lacks it. Where it is
	already there only this app's logo is refreshed: the user may have moved
	or hidden it, and a site's own tile is not ours to change."""
	if not frappe.db.exists("DocType", "Desktop Layout"):
		return
	entry = {
		key: icon.get(key)
		for key in ("label", "icon_type", "link_type", "link", "link_to", "logo_url", "app",
			"standard", "icon", "bg_color")
	}
	entry.update(name=icon.name, idx=0, restrict_removal=0, icon_image=None, parent_icon=None,
		hidden=0, child_icons=[])
	for row in frappe.get_all("Desktop Layout", fields=["name", "layout"]):
		try:
			layout = json.loads(row.layout or "[]")
		except ValueError:
			continue
		if not isinstance(layout, list):
			continue
		mine = _find(layout, icon.label)
		if mine is None:
			layout.append(entry)
		elif mine.get("app") in (APP, OLD_APP) and (mine.get("logo_url") != entry["logo_url"] or mine.get("app") != APP):
			mine["logo_url"] = entry["logo_url"]  # the user's placement and hidden flag stay
			mine["app"] = APP
		else:
			continue
		frappe.db.set_value("Desktop Layout", row.name, "layout", json.dumps(layout), update_modified=False)
		frappe.cache.hdel("desktop_icons", row.name)
		frappe.cache.hdel("bootinfo", row.name)


def _find(entries, label=LABEL):
	for e in entries or []:
		if not isinstance(e, dict):
			continue
		if e.get("label") == label:
			return e
		found = _find(e.get("child_icons"), label)
		if found is not None:
			return found
	return None
