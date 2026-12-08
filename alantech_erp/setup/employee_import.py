"""Import templates without Series; Employee files from the old pre-filled template still import.

ClickUp: https://app.clickup.com/t/14yr2e57mja (pre-filled Series), superseded by "hide Series on
create, edit and import" (setup/naming_series.py): IDs come from the default series automatically.

- Download Template (any DocType): the Series (naming_series) column is dropped from the requested
  columns, also when asked for through the API. Hooked as override_whitelisted_methods of Frappe's
  data_import.download_template.
- Import: Employee files made from the earlier template, whose rows were pre-filled with HR-EMP-:
  rows in which Series (with the default value) is the only filled cell are rows the user did not
  use; they are dropped before the import instead of failing as employees without a name. Hooked as
  override_doctype_class of Data Import.
- A blank Series cell or no Series column: Employee.autoname uses HR-EMP-.
Employee Number is ticked in the template too (setup/employee_fields.py) and gets the next E###
when left blank (employee_validation.set_employee_number).
"""

from typing import Any

import frappe
from frappe.core.doctype.data_import.data_import import DataImport
from frappe.core.doctype.data_import.data_import import download_template as frappe_download_template
from frappe.core.doctype.data_import.value_mapping import INVALID_VALUES
from frappe.model.naming import get_default_naming_series

DOCTYPE = "Employee"
SERIES_FIELD = "naming_series"


@frappe.whitelist()
def download_template(
	doctype: str,
	export_fields: str | dict[str, list[str]] | None = None,
	export_records: str | None = None,
	export_filters: str | dict[str, Any] | list[list[Any]] | None = None,
	file_type: str = "CSV",
):
	"""Frappe's download_template without the Series column (generated automatically)."""
	fields = frappe.parse_json(export_fields) if export_fields else None
	if isinstance(fields, dict):
		fields = {table: [f for f in columns if f != SERIES_FIELD] for table, columns in fields.items()}
	return frappe_download_template(doctype, fields if fields is not None else export_fields, export_records,
		export_filters, file_type)


class AlantechDataImport(DataImport):
	def get_importer(self):
		importer = super().get_importer()
		if self.reference_doctype == DOCTYPE:
			drop_prefilled_rows(importer.import_file)
		return importer


def drop_prefilled_rows(import_file):
	"""Remove rows whose only filled cell is Series with the default value, then re-parse."""
	series = get_default_naming_series(DOCTYPE)
	header = getattr(import_file, "header", None)
	if not series or not header:
		return
	series_columns = [
		col.index
		for col in import_file.columns
		if col.df and col.df.fieldname == SERIES_FIELD and col.df.parent == DOCTYPE
	]
	if len(series_columns) != 1:
		return
	idx = series_columns[0]

	def is_prefilled(row):
		if idx >= len(row) or str(row[idx]).strip() != series:
			return False
		return all(v in INVALID_VALUES for i, v in enumerate(row) if i != idx)

	start = header.index + 1
	data_rows = import_file.raw_data[start:]
	kept = [row for row in data_rows if not is_prefilled(row)]
	if len(kept) == len(data_rows):
		return
	import_file.raw_data = import_file.raw_data[:start] + kept
	import_file.__dict__.pop("_tree_preview_cache", None)
	import_file.parse_data_from_template()
