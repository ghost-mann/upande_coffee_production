import frappe

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/coffee-field"
		raise frappe.Redirect
	if not frappe.has_permission("Coffee Block Profile", "read"):
		frappe.throw("You need access to Coffee Block Profile to open the field production dashboard.", frappe.PermissionError)
	context.no_cache = 1
	context.csrf_token = frappe.sessions.get_csrf_token()
	if getattr(frappe.local, "response_headers", None) is not None:
		frappe.local.response_headers["Cache-Control"] = "no-store, must-revalidate"
