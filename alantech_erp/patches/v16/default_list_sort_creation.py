"""Clear saved list sorts so the newest-first default (Created On, descending) applies to all users.

A sort a user picked by clicking a column header is stored in __UserSettings (sort_by /
sort_order). Only those two keys are removed; other saved list settings (filters, columns,
page size) are kept.
"""

import json

import frappe


def execute():
	rows = frappe.db.sql("select `user`, `doctype`, `data` from `__UserSettings`", as_dict=True)
	for row in rows:
		try:
			settings = json.loads(row.data or "{}")
		except ValueError:
			continue
		if not isinstance(settings, dict) or ("sort_by" not in settings and "sort_order" not in settings):
			continue

		settings.pop("sort_by", None)
		settings.pop("sort_order", None)
		frappe.db.sql(
			"update `__UserSettings` set `data`=%s where `user`=%s and `doctype`=%s",
			(json.dumps(settings), row.user, row.doctype),
		)
		frappe.cache.hdel("_user_settings", f"{row.doctype}::{row.user}")
