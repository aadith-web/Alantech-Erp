"""Employee profile > Documents: show the Document Type Master "Mandatory at Joining" documents.

The Details tab checklist reads alantech's own Document records (alantech/doctype/document),
through get_mandatory_documents. HRMS's profile page reads its Employee Document rows and its
Employee Document Type list instead, so those required documents never reached the profile
("No documents yet"). This wraps HRMS's get_profile and adds the same rows to
profile["private"]["documents"]. HRMS's document actions (upload, ask, review, remove) answer
with HRMS's own private data, so they are wrapped too: the list the page refreshes from keeps
the mandatory rows. HRMS itself is not changed.

Every call that answers with the profile's private data goes through finish_private, so the page
always gets the same lists: the mandatory documents, the grouped assets the employee holds
(ClickUp 14yr2e58t39, setup/employee_profile_assets.py) and the asset requests without the returns
already received (ClickUp 14yr2e58th7, setup/asset_request_return.py). The asset request and bank
change actions are wrapped for that too.

hooks.py override_whitelisted_methods points these methods here.
"""

import frappe
from hrms.hr.page.employee_profile.employee_profile import get_profile as hrms_get_profile
from hrms.hr.page.employee_profile.employee_profile import get_user_employee
from hrms.hr.page.employee_profile.employee_profile import save_details as hrms_save_details
from hrms.hr.page.employee_profile.employee_profile import remove_document as hrms_remove_document
from hrms.hr.page.employee_profile.employee_profile import request_asset as hrms_request_asset
from hrms.hr.page.employee_profile.employee_profile import (
	request_bank_details_change as hrms_request_bank_details_change,
)
from hrms.hr.page.employee_profile.employee_profile import request_document as hrms_request_document
from hrms.hr.page.employee_profile.employee_profile import review_document as hrms_review_document
from hrms.hr.page.employee_profile.employee_profile import upload_document as hrms_upload_document
from hrms.hr.page.employee_profile.employee_profile import withdraw_request as hrms_withdraw_request

from alantech_erp.alantech.doctype.document.document import get_files, mandatory_document_status

MISSING = "Missing"


def add_mandatory_documents(private: dict, employee: str) -> dict:
	"""Adds the mandatory-at-joining rows to HRMS's private data of `employee`"""
	rows = mandatory_document_status(employee)
	files = get_files([row["document"] for row in rows if row["document"]]) if rows else {}

	documents = private.get("documents") or []
	position = {document.get("document_type"): index for index, document in enumerate(documents)}

	for row in rows:
		attachments = files.get(row["document"]) or []
		item = {
			"document_type": row["document_type"],
			"status": row["status"],
			"attachment": attachments[0]["file"] if attachments else None,
			"document_number": None,
			"expiry_date": None,
			"verified_on": None,
			"due_date": None,
			"remarks": None,
			"has_number": 0,
			"has_expiry": 0,
		}
		index = position.get(row["document_type"])
		if index is None:
			position[row["document_type"]] = len(documents)
			documents.append(item)
		elif documents[index].get("status") == MISSING:
			# an HRMS "Missing" line for the same type gives way to the real status
			documents[index] = item

	private["documents"] = documents
	return private


LOCATION_FIELD = "custom_employee_location"


def with_office(profile: dict) -> dict:
	"""Profile card's Office (Employment tab and the card header): "<Branch> - <Location>",
	or the branch alone when the employee has no Location."""
	card = profile.get("card") if profile else None
	if not card or not card.get("id") or not card.get("branch"):
		return profile
	location = frappe.db.get_value("Employee", card["id"], LOCATION_FIELD)
	if location and location != card["branch"]:
		card["branch"] = f"{card['branch']} - {location}"
	return profile


@frappe.whitelist(methods=["POST"])
def save_details(values: dict | str, employee: str | None = None) -> dict:
	"""HRMS save_details; the card it gives back shows the Office the same way (with_office)."""
	return with_office(hrms_save_details(values=values, employee=employee))


@frappe.whitelist()
def get_profile(employee: str | None = None) -> dict:
	profile = with_office(hrms_get_profile(employee=employee))
	private = profile.get("private")
	if not private:
		# only those who may read the record see the documents, as in HRMS
		return profile

	employee = employee or get_user_employee()
	if not employee:
		return profile

	profile["private"] = finish_private(private, employee)
	return profile


def finish_private(private: dict, employee: str | None) -> dict:
	"""HRMS's private data of `employee` with alantech's additions (see the module docstring)."""
	from alantech_erp.setup.asset_request_return import drop_received_returns
	from alantech_erp.setup.employee_profile_assets import add_grouped_assets

	employee = employee or get_user_employee()
	if not employee or not private:
		return private
	private = add_mandatory_documents(private, employee)
	private = add_grouped_assets(private, employee)
	return drop_received_returns(private)


# the document actions' name for it
_with_mandatory = finish_private


@frappe.whitelist(methods=["POST"])
def request_asset(values: dict | str, name: str | None = None) -> dict:
	return finish_private(hrms_request_asset(values=values, name=name), None)


@frappe.whitelist(methods=["POST"])
def withdraw_request(doctype: str, name: str) -> dict:
	return finish_private(hrms_withdraw_request(doctype=doctype, name=name), None)


@frappe.whitelist(methods=["POST"])
def request_bank_details_change(values: dict | str, name: str | None = None) -> dict:
	return finish_private(hrms_request_bank_details_change(values=values, name=name), None)


@frappe.whitelist(methods=["POST"])
def request_document(employee: str, document_type: str, due_date: str | None = None) -> dict:
	"""Ask for a document. The mandatory types come from Document Type Master, but HRMS's request
	needs an Employee Document Type with that name, so one is created from the master first
	(otherwise "Employee Document Type ... not found")."""
	if not frappe.db.exists("Employee Document Type", document_type) and frappe.db.exists(
		"Document Type Master", document_type
	):
		frappe.get_doc({"doctype": "Employee Document Type", "document_type": document_type}).insert(
			ignore_permissions=True
		)
	private = hrms_request_document(employee=employee, document_type=document_type, due_date=due_date)
	return _with_mandatory(private, employee)


@frappe.whitelist(methods=["POST"])
def upload_document(
	document_type: str,
	file_url: str,
	document_number: str | None = None,
	expiry_date: str | None = None,
	employee: str | None = None,
) -> dict:
	private = hrms_upload_document(
		document_type=document_type,
		file_url=file_url,
		document_number=document_number,
		expiry_date=expiry_date,
		employee=employee,
	)
	return _with_mandatory(private, employee)


@frappe.whitelist(methods=["POST"])
def review_document(employee: str, document_type: str, status: str, remarks: str | None = None) -> dict:
	private = hrms_review_document(
		employee=employee, document_type=document_type, status=status, remarks=remarks
	)
	return _with_mandatory(private, employee)


@frappe.whitelist(methods=["POST"])
def remove_document(document_type: str, employee: str | None = None) -> dict:
	private = hrms_remove_document(document_type=document_type, employee=employee)
	return _with_mandatory(private, employee)
