import unittest
from unittest import mock

import frappe

from alantech_erp.api import lead_enquiry as api
from alantech_erp.api.lead_enquiry_forms import FORMS, FORM_TYPE_TO_KEY

KEY = "k" * 40
SECRET = "s" * 40
OTHER_KEY = "o" * 40
OTHER_SECRET = "p" * 40

CLIENTS = [{"key": KEY, "secret": SECRET}, {"key": OTHER_KEY, "secret": OTHER_SECRET}]

BASE = {
	"company_name": "Acme Water",
	"first_name": "Asha",
	"last_name": "Rao",
	"email": "Asha.Rao@Example.com",
	"contact_number": "+971 50 000 0000",
	"country": "United Arab Emirates",
}


class TestLeadEnquiry(unittest.TestCase):
	def setUp(self):
		frappe.connect()
		frappe.set_user("Administrator")
		self._conf = mock.patch.dict(frappe.conf, {"enquiry_api_clients": CLIENTS})
		self._conf.start()
		self.credentials(KEY, SECRET)

	def tearDown(self):
		self._header.stop()
		self._conf.stop()
		frappe.db.rollback()

	def credentials(self, key, secret):
		headers = {"X-API-Key": key, "X-API-Secret": secret}
		patcher = getattr(self, "_header", None)
		if patcher:
			patcher.stop()
		self._header = mock.patch.object(frappe, "get_request_header", side_effect=lambda name, default=None: headers.get(name, default))
		self._header.start()

	def create(self, form="daf", **overrides):
		return api._create_lead_enquiry(form=form, **{**BASE, **overrides})

	def stored(self, email):
		return frappe.get_all("Lead Enquiry", filters={"email": email.lower()}, fields=["*"])

	# ---------------- auth ----------------
	def test_no_clients_configured_refuses_everything(self):
		with mock.patch.dict(frappe.conf, {"enquiry_api_clients": []}):
			with self.assertRaises(frappe.AuthenticationError):
				self.create(email="noconf@example.com")

	def test_key_without_secret_rejected(self):
		self.credentials(KEY, "")
		with self.assertRaises(frappe.AuthenticationError):
			self.create(email="nosecret@example.com")

	def test_wrong_secret_rejected(self):
		self.credentials(KEY, "x" * 40)
		with self.assertRaises(frappe.AuthenticationError):
			self.create(email="wrongsecret@example.com")

	def test_secret_from_another_client_rejected(self):
		self.credentials(KEY, OTHER_SECRET)
		with self.assertRaises(frappe.AuthenticationError):
			self.create(email="mixed@example.com")

	def test_short_pairs_are_ignored(self):
		with mock.patch.dict(frappe.conf, {"enquiry_api_clients": [{"key": "short", "secret": "short"}]}):
			self.credentials("short", "short")
			with self.assertRaises(frappe.AuthenticationError):
				self.create(email="short@example.com")

	def test_second_client_accepted_for_rotation(self):
		self.credentials(OTHER_KEY, OTHER_SECRET)
		self.assertEqual(self.create(email="rotate@example.com")["status"], "received")

	def test_countries_requires_credentials(self):
		self.credentials(KEY, "")
		with self.assertRaises(frappe.AuthenticationError):
			api.get_countries()

	# ---------------- create ----------------
	def test_stores_fields_per_form(self):
		self.create(
			form="daf",
			email="daf@example.com",
			flow_rate_m3_hr="12.5",
			tss_mg_l=300,
			source_of_wastewater="Textile dyeing",
			address="Plot 4",
			project_location="Dubai",
		)
		row = self.stored("daf@example.com")[0]
		self.assertEqual(row.form_type, "DAF")
		self.assertEqual(row.status, "New")
		self.assertEqual(row.email, "daf@example.com")
		self.assertEqual(row.project_location, "Dubai")
		self.assertEqual(row.daf_flow_rate_m3_hr, 12.5)
		self.assertEqual(row.daf_source_of_wastewater, "Textile dyeing")
		self.assertEqual(row.daf_tss_mg_l, 300)

	def test_each_form_maps_to_its_form_type(self):
		for label, key in FORM_TYPE_TO_KEY.items():
			email = f"{key}@example.com"
			self.create(form=key, email=email)
			self.assertEqual(self.stored(email)[0].form_type, label)

	def test_grundfos_choice_is_case_insensitive(self):
		self.create(form="grundfos", email="pump@example.com", type_of_pump="vertical", head_mwc="40")
		self.assertEqual(self.stored("pump@example.com")[0].grundfos_type_of_pump, "Vertical")

	def test_yesno_is_normalised(self):
		self.create(form="mineral_dosing", email="dose@example.com", agitation_required="y")
		self.assertEqual(self.stored("dose@example.com")[0].mineral_dosing_agitation_required, "Yes")

	def test_anaerobic_fields_stored_one_per_question(self):
		self.create(form="anaerobic", email="ana@example.com", flow_rate_m3_day=100, cod_total_mg_l=2500)
		row = self.stored("ana@example.com")[0]
		self.assertEqual(row.anaerobic_flow_rate_m3_day, 100)
		self.assertEqual(row.anaerobic_cod_total_mg_l, 2500)
		self.assertEqual(len(FORMS["anaerobic"].fields), 23)

	def test_grundfos_has_no_project_location(self):
		self.assertFalse(FORMS["grundfos"].project_location)

	# ---------------- validation ----------------
	def test_unknown_form_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(form="nope", email="unknown@example.com")

	def test_missing_contact_field_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(email="nocompany@example.com", company_name="")

	def test_country_must_be_in_country_list(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(email="nocountry@example.com", country="Atlantis")

	def test_industry_must_be_in_industry_list(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(email="noindustry@example.com", industry="Underwater Basket Weaving")

	def test_industry_from_list_accepted(self):
		self.create(email="industry@example.com", industry="Manufacturing")
		self.assertEqual(self.stored("industry@example.com")[0].industry, "Manufacturing")

	def test_invalid_email_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(email="not-an-email")

	def test_invalid_phone_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(email="phone@example.com", contact_number="abc")

	def test_non_number_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(form="daf", email="num@example.com", flow_rate_m3_hr="lots")

	def test_non_finite_number_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(form="daf", email="inf@example.com", flow_rate_m3_hr="inf")

	def test_bad_choice_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(form="grundfos", email="choice@example.com", type_of_pump="Diagonal")

	def test_too_long_text_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.create(form="daf", email="long@example.com", source_of_wastewater="x" * 501)

	# ---------------- honeypot ----------------
	def test_honeypot_returns_success_but_stores_nothing(self):
		result = self.create(email="bot@example.com", website_confirm="http://spam.example")
		self.assertEqual(result["status"], "received")
		self.assertEqual(self.stored("bot@example.com"), [])

	# ---------------- industries ----------------
	def test_industries_requires_credentials(self):
		self.credentials(KEY, "")
		with self.assertRaises(frappe.AuthenticationError):
			api.get_industries()

	def test_industries_list(self):
		names = [i["name"] for i in api.get_industries()]
		self.assertIn("Manufacturing", names)

	# ---------------- countries ----------------
	def test_countries_list(self):
		countries = api.get_countries()
		self.assertTrue(countries)
		names = [c["name"] for c in countries]
		self.assertIn("United Arab Emirates", names)
		self.assertIn("code", countries[0])


if __name__ == "__main__":
	unittest.main()
