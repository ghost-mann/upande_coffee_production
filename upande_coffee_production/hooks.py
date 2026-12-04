app_name = "upande_coffee_production"
app_title = "Upande Coffee Production"
app_publisher = "Upande"
app_description = "Coffee production for Upande estates: nursery, crop nutrition planning, scouting and field production"
app_email = "dev@upande.com"
app_license = "mit"
# Blocks, varieties, seasons, harvest logs and the field production doctypes
# (Coffee Block Profile, Coffee Variety Protocol, Flowering Event, Picking Round
# and the rest) belong to upande_coffee; this app builds on them.
required_apps = ["erpnext", "upande_coffee"]

# The workspaces are one Custom HTML Block each (same design as Coffee).
fixtures = [
	{
		"doctype": "Custom HTML Block",
		"filters": [["name", "in", ["Coffee Production Navigation", "Nursery Navigation", "Field Production Navigation"]]],
	},
]

after_install = "upande_coffee_production.setup.after_install"
after_migrate = [
	"upande_coffee_production.desk.ensure_desktop_icon",
	"upande_coffee_production.coffee_nursery.nursery.ensure_settings",
	"upande_coffee_production.coffee_field.events.ensure_event_types",
]

scheduler_events = {
	"daily": ["upande_coffee_production.coffee_field.doctype.key_coffee_event.key_coffee_event.mark_overdue"],
}
