"""Guest enquiry API for the Alantech website.

No user login. Every call must send a client credential pair:

    X-API-Key:    public client key
    X-API-Secret: client secret

The pairs are configured server-side in the site config:

    "enquiry_api_clients": [{"key": "<≥32 chars>", "secret": "<≥32 chars>"}, ...]

Several pairs can be listed for rotation. Keys and secrets are compared as SHA-256
digests with hmac.compare_digest, and every configured pair is checked, so timing does
not reveal which one matched. If no valid pair is configured, every call is refused.

Endpoints:
    GET  /api/method/alantech_erp.api.lead_enquiry.get_countries
    GET  /api/method/alantech_erp.api.lead_enquiry.get_industries
    POST /api/method/alantech_erp.api.lead_enquiry.create_lead_enquiry

Honeypot: a non-empty `website_confirm` field gets a fake success and nothing is stored.
"""

import hashlib
import hmac
import math

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import validate_email_address, validate_phone_number

from alantech_erp.api.lead_enquiry_forms import FORMS, FORM_TYPE_TO_KEY, Field

HONEYPOT_FIELD = "website_confirm"
MIN_KEY_LENGTH = 32
MIN_SECRET_LENGTH = 32
TEXT_MAX = 500
TEXTAREA_MAX = 2000

KEY_TO_FORM_TYPE = {key: label for label, key in FORM_TYPE_TO_KEY.items()}


def _digest(value: str) -> bytes:
	return hashlib.sha256(value.encode()).digest()


def _verify_credentials() -> None:
	clients = frappe.conf.get("enquiry_api_clients") or []
	valid = [
		c
		for c in clients
		if isinstance(c, dict)
		and isinstance(c.get("key"), str)
		and isinstance(c.get("secret"), str)
		and len(c["key"]) >= MIN_KEY_LENGTH
		and len(c["secret"]) >= MIN_SECRET_LENGTH
	]
	if not valid:
		frappe.throw(_("Enquiry API is not configured."), frappe.AuthenticationError)

	supplied_key = _digest(frappe.get_request_header("X-API-Key") or "")
	supplied_secret = _digest(frappe.get_request_header("X-API-Secret") or "")

	matched = False
	for client in valid:
		# No early exit: every configured pair is compared.
		key_ok = hmac.compare_digest(_digest(client["key"]), supplied_key)
		secret_ok = hmac.compare_digest(_digest(client["secret"]), supplied_secret)
		matched = matched or (key_ok and secret_ok)

	if not matched:
		frappe.throw(_("Invalid API key or secret."), frappe.AuthenticationError)


def _clean_value(field: Field, raw):
	if raw is None or (isinstance(raw, str) and not raw.strip()):
		return None

	if field.kind == "number":
		try:
			value = float(str(raw).strip())
		except ValueError:
			frappe.throw(_("{0} must be a number.").format(field.label), frappe.ValidationError)
		if not math.isfinite(value):
			frappe.throw(_("{0} must be a number.").format(field.label), frappe.ValidationError)
		return value

	if field.kind == "yesno":
		text = str(raw).strip().lower()
		if text in ("yes", "y", "true", "1"):
			return "Yes"
		if text in ("no", "n", "false", "0"):
			return "No"
		frappe.throw(_("{0} must be Yes or No.").format(field.label), frappe.ValidationError)

	if field.kind == "choice":
		text = str(raw).strip().lower()
		for choice in field.choices:
			if choice.lower() == text:
				return choice
		frappe.throw(
			_("{0} must be one of: {1}.").format(field.label, ", ".join(field.choices)),
			frappe.ValidationError,
		)

	text = str(raw).strip()
	limit = TEXTAREA_MAX if field.kind == "textarea" else TEXT_MAX
	if len(text) > limit:
		frappe.throw(_("{0} is too long.").format(field.label), frappe.ValidationError)
	return text


def _form_values(spec, data: dict) -> dict:
	"""Map the form's answers to Lead Enquiry field names: "<form key>_<field key>"."""
	values = {}
	for field in spec.fields:
		value = _clean_value(field, data.get(field.key))
		if value is not None:
			values[f"{spec.key}_{field.key}"] = value
	return values


def _require_contact(data: dict) -> dict:
	required = {
		"company_name": _("Company Name"),
		"first_name": _("First Name"),
		"last_name": _("Last Name"),
		"email": _("Email"),
		"contact_number": _("Contact Number"),
		"country": _("Country"),
	}
	clean = {}
	for key, label in required.items():
		value = str(data.get(key) or "").strip()
		if not value:
			frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
		clean[key] = value

	if not validate_email_address(clean["email"]):
		frappe.throw(_("Please enter a valid email address."), frappe.ValidationError)
	clean["email"] = clean["email"].lower()

	if not validate_phone_number(clean["contact_number"]):
		frappe.throw(_("Please enter a valid contact number."), frappe.ValidationError)

	if not frappe.db.exists("Country", clean["country"]):
		frappe.throw(_("Please choose a country from the country list."), frappe.ValidationError)

	optional = {}
	for key, limit in (
		("address", TEXTAREA_MAX),
		("city", TEXT_MAX),
		("state", TEXT_MAX),
		("industry", TEXT_MAX),
		("project_location", TEXT_MAX),
		("project_description", TEXTAREA_MAX),
	):
		value = str(data.get(key) or "").strip()
		if len(value) > limit:
			frappe.throw(_("{0} is too long.").format(key.replace("_", " ").title()), frappe.ValidationError)
		optional[key] = value

	if optional["industry"] and not frappe.db.exists("Industry Type", optional["industry"]):
		frappe.throw(_("Please choose an industry from the industry list."), frappe.ValidationError)
	return {**clean, **optional}


def _create_lead_enquiry(form: str | None = None, **data) -> dict:
	_verify_credentials()

	if data.get(HONEYPOT_FIELD):
		return {"status": "received"}

	spec = FORMS.get((form or "").strip().lower())
	if not spec:
		frappe.throw(_("Unknown enquiry form."), frappe.ValidationError)

	contact = _require_contact(data)
	values = _form_values(spec, data)

	doc = frappe.get_doc(
		{
			"doctype": "Lead Enquiry",
			"form_type": KEY_TO_FORM_TYPE[spec.key],
			"status": "New",
			**contact,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return {"status": "received"}


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=60)
def get_countries() -> list[dict]:
	"""GET: country list for the enquiry form's Country dropdown."""
	_verify_credentials()
	return frappe.get_all("Country", fields=["name", "code"], order_by="name asc")


@frappe.whitelist(allow_guest=True, methods=["GET"])
@rate_limit(limit=60, seconds=60)
def get_industries() -> list[dict]:
	"""GET: industry list (Industry Type master) for the enquiry form's Industry dropdown."""
	_verify_credentials()
	return frappe.get_all("Industry Type", fields=["name"], order_by="name asc")


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60)
def create_lead_enquiry(form=None, **kwargs) -> dict:
	"""POST: `form` is one of the FORMS keys (e.g. "daf", "mineral_dosing")."""
	return _create_lead_enquiry(form=form, **kwargs)
