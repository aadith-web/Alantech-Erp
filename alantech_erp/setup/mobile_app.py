# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""after_migrate: the OAuth Client of the mobile app's access tokens (api/mobile_auth.py), and the Employee
Checkin fields filled by the app (api/mobile.py check_in / check_out)."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	from alantech_erp.api.mobile_auth import client

	client()  # made here when missing
	if not frappe.db.exists("DocType", "Employee Checkin"):
		return
	create_custom_fields(
		{
			"Employee Checkin": [
				{
					"fieldname": "alt_from_mobile_app",
					"label": "From Mobile App",
					"fieldtype": "Check",
					"insert_after": "device_id",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "alt_face_verified",
					"label": "Face Verified by App",
					"fieldtype": "Check",
					"insert_after": "alt_from_mobile_app",
					"depends_on": "alt_from_mobile_app",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "alt_checkin_photo",
					"label": "Check-in Photo",
					"fieldtype": "Attach Image",
					"insert_after": "alt_face_verified",
					"depends_on": "alt_checkin_photo",
					"read_only": 1,
					"no_copy": 1,
				},
			]
		},
		ignore_validate=True,
		update=True,
	)
