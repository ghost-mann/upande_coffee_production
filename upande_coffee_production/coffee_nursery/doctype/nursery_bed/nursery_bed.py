# Copyright (c) 2026, Upande and contributors
# For license information, please see license.txt

from frappe.model.document import Document
from frappe.utils import cint


def clean_code(code):
	return (code or "").strip().upper()


class NurseryBed(Document):
	def before_insert(self):
		# naming runs before validate, so clean the code first
		self.bed_code = clean_code(self.bed_code)

	def before_rename(self, old, new, merge=False):
		return clean_code(new)

	def after_rename(self, old, new, merge=False):
		self.db_set("bed_code", new, update_modified=False)

	def validate(self):
		self.bed_code = clean_code(self.bed_code)
		if cint(self.length_tubes) and cint(self.tubes_across):
			self.capacity = cint(self.length_tubes) * cint(self.tubes_across)
