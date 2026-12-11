"""Field definitions for the 10 website enquiry forms (source: "Website forms.xlsx").

Each form stores its answers in the Lead Enquiry "specifications" JSON as a list of
{"label": ..., "value": ...} rows. The common contact fields (company, name, email,
phone, address, city, state, country, industry, project location, description) are
stored on the Lead Enquiry itself and are not repeated here.

Kinds:
  number  - finite float
  yesno   - stored as "Yes" / "No"
  choice  - must match one of `choices` (case-insensitive)
  text    - up to 500 chars
  textarea - up to 2000 chars
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
	key: str
	label: str
	kind: str = "number"
	choices: tuple = ()


@dataclass(frozen=True)
class FormSpec:
	key: str
	title: str
	fields: tuple
	project_location: bool = True
	note: str = ""


def N(key, label):
	return Field(key, label, "number")


def T(key, label):
	return Field(key, label, "text")


def Y(key, label):
	return Field(key, label, "yesno")


def C(key, label, *choices):
	return Field(key, label, "choice", tuple(choices))


def ranged(prefix, label):
	"""Average / Minimum / Maximum triple for the Anaerobic and Flow tables."""
	return (
		N(f"{prefix}_average", f"{label} - Average"),
		N(f"{prefix}_minimum", f"{label} - Minimum"),
		N(f"{prefix}_maximum", f"{label} - Maximum"),
	)


def paired(prefix, label):
	"""Influent / Effluent pair for the STP and ETP table."""
	return (
		N(f"{prefix}_influent", f"{label} - Influent"),
		N(f"{prefix}_effluent", f"{label} - Effluent"),
	)


# One field per question, as on the live Anaerobic System form (Zoho).
_ANAEROBIC_FIELDS = (
	N("flow_rate_m3_day", "Flow Rate (m³/day)"),
	N("flow_rate_m3_hr", "Flow Rate (m³/hr)"),
	N("cod_total_mg_l", "COD Total (mg/L)"),
	N("bod_total_mg_l", "BOD Total (mg/L)"),
	N("tss_mg_l", "TSS (mg/L)"),
	N("temperature_c", "Temperature (°C)"),
	N("ph", "pH"),
	N("conductivity_us_cm", "Conductivity (µS/cm)"),
	N("orp_redox_mv", "ORP / Redox (mV)"),
	N("alkalinity_meq_l", "Alkalinity (mEq/L)"),
	N("n_total_mg_l", "N-Total (mg/L)"),
	N("n_kjeldahl_mg_l", "N-Kjeldahl (mg/L)"),
	N("nh4_n_mg_l", "NH4-N (mg/L)"),
	N("no3_n_mg_l", "NO3-N (mg/L)"),
	N("p_total_mg_l", "P-Total (mg/L)"),
	N("po4_p_mg_l", "PO4-P (mg/L)"),
	N("so4_mg_l", "SO4 (mg/L)"),
	N("calcium_mg_l", "Calcium (mg/L)"),
	N("magnesium_mg_l", "Magnesium (mg/L)"),
	N("potassium_mg_l", "Potassium (mg/L)"),
	N("sodium_mg_l", "Sodium (mg/L)"),
	N("chloride_mg_l", "Chloride (mg/L)"),
	N("fat_oil_grease_mg_l", "Fat/Oil/Grease (mg/L)"),
)

_RO_ANALYSIS = (
	("temperature_c", "Temperature - Deg C"),
	("turbidity_ntu", "Turbidity - NTU"),
	("sdi", "SDI"),
	("conductivity_us_cm", "Conductivity (µS/cm)"),
	("tds_mg_l", "TDS (mg/l)"),
	("toc_mg_l", "Total Organic Carbon - TOC (mg/l)"),
	("tss_mg_l", "Total Suspended Solids - TSS (mg/l)"),
	("ph", "pH"),
	("total_hardness_mg_l_caco3", "Total Hardness (mg/l as CaCO3)"),
	("total_alkalinity_mg_l_caco3", "Total Alkalinity (mg/l as CaCO3)"),
	("iron_mg_l", "Iron (mg/l)"),
	("calcium_mg_l", "Calcium (mg/l)"),
	("carbonates_mg_l", "Carbonates (mg/l)"),
	("magnesium_mg_l", "Magnesium (mg/l)"),
	("bicarbonates_mg_l", "Bicarbonates (mg/l)"),
	("sodium_mg_l", "Sodium (mg/l)"),
	("sulfates_mg_l", "Sulfates (mg/l)"),
	("potassium_mg_l", "Potassium (mg/l)"),
	("chlorides_mg_l", "Chlorides (mg/l)"),
	("ammonia_mg_l", "Ammonia (mg/l)"),
	("nitrates_mg_l", "Nitrates (mg/l)"),
	("strontium_mg_l", "Strontium (mg/l)"),
	("phosphates_mg_l", "Phosphates (mg/l)"),
	("barium_mg_l", "Barium (mg/l)"),
	("boron_mg_l", "Boron (mg/l)"),
	("co2_mg_l", "Carbon dioxide - CO2 (mg/l)"),
	("bromine_mg_l", "Bromine (mg/l)"),
	("fluorine_mg_l", "Fluorine (mg/l)"),
	("silica_sio2_mg_l", "Silica Oxide (SiO2) (mg/l)"),
	("free_residual_chlorine_mg_l", "Free Residual Chlorine (mg/l)"),
)

_STP_PARAMETERS = (
	("flow_m3_day", "Flow - m3/day"),
	("temperature_c", "Temperature - Deg C"),
	("ph", "pH"),
	("bod_mg_l", "BOD - mg/L"),
	("tss_mg_l", "TSS - mg/L"),
	("tkn_mg_l", "TKN (Ammonia + Organic Nitrogen) - mg/L"),
	("tn_mg_l", "TN - Total Nitrogen - mg/L"),
	("tp_mg_l", "TP - Total Phosphorus - mg/L"),
	("fog_mg_l", "FOG - Fat, Oil & Grease - mg/L"),
	("tph_mg_l", "TPH - Total Petroleum Hydrocarbons - mg/L"),
)

_STP_FIELDS = (
	*(f for prefix, label in _STP_PARAMETERS for f in paired(prefix, label)),
	N("power_volts", "Power Requirement - Volts"),
	C("power_phase", "Power Requirement - Phase", "Single", "Three"),
	N("power_hz", "Power Requirement - Hz"),
)

FORMS: dict[str, FormSpec] = {
	"daf": FormSpec(
		key="daf",
		title="Dissolved Air Flotation (DAF)",
		fields=(
			T("source_of_wastewater", "Source of Wastewater"),
			N("flow_rate_m3_hr", "Flow rate (m3/hr)"),
			N("tss_mg_l", "TSS - Total Suspended Solids (mg/L)"),
			N("tds_mg_l", "TDS - Total Dissolved Solids (mg/L)"),
			N("cod_mg_l", "COD - Chemical Oxygen Demand (mg/L)"),
			N("bod_mg_l", "BOD - Biochemical Oxygen Demand (mg/L)"),
			N("ammonia_nitrogen_mg_l", "Ammonia Nitrogen (mg/L)"),
			N("phosphates_mg_l", "Phosphates (mg/L)"),
			N("fog_mg_l", "FOG / Oil & Grease (mg/L)"),
			T("ph_range", "pH (range)"),
		),
	),
	"anaerobic": FormSpec(
		key="anaerobic",
		title="Anaerobic Treatment System",
		fields=_ANAEROBIC_FIELDS,
	),
	"ro": FormSpec(
		key="ro",
		title="Reverse Osmosis (RO)",
		fields=(
			N("permeate_volume_per_day_m3", "Treated water - Volume per Day (m3)"),
			N("permeate_volume_per_hour_m3", "Treated water - Volume per Hour (m3)"),
			N("operating_hours", "Hours of Operation of the Unit"),
			N("peak_demand_m3", "Maximum Demand in Peak Hours (m3)"),
			T("feed_water_source", "Feed Water Source"),
			N("average_water_temperature_c", "Average Water Temperature"),
			N("feed_water_pressure", "Feed Water Pressure"),
			Y("free_chlorine_present", "Presence of Free Chlorine?"),
			N("free_chlorine_ppm", "Free Chlorine (PPM)"),
			N("space_length_m", "Maximum Space Available - Length (m)"),
			N("space_width_m", "Maximum Space Available - Width (m)"),
			T("energy_source", "Energy Source"),
			N("voltage_v", "Voltage (V)"),
			N("frequency_hz", "Frequency (Hz)"),
			N("number_of_phases", "Number of Phases"),
			*(N(key, label) for key, label in _RO_ANALYSIS),
			T("measuring_unit", "Measuring Unit (mg/l, ppm, CaCO3, etc.)"),
			N("feed_pipe_diameter_mm", "Feed Water Pipe Diameter (mm)"),
			N("total_storage_volume_m3", "Total Storage Volume (m3)"),
			Y("product_water_storage", "Product Water Storage?"),
		),
		note="Form link pending: the sales team is correcting this form.",
	),
	"prefilter": FormSpec(
		key="prefilter",
		title="Pre-Filtration",
		fields=(
			T("particle_size_distribution_mm", "Particle Size Distribution (mm)"),
			T("iron_manganese_mg_l", "Iron and Manganese Levels (mg/l)"),
			N("turbidity_ntu", "Turbidity (NTU)"),
			N("tss_mg_l", "Total Suspended Solids (mg/l)"),
			T("source_of_water", "Source of Water"),
			N("target_micron_rating", "Target Micron Rating (micron)"),
			N("allowable_pressure_drop_bar", "Allowable Pressure Drop (Bar)"),
			T("flux_rate_surface_area_m2", "Flux Rate and Surface Area (m2)"),
		),
	),
	"ultrafiltration": FormSpec(
		key="ultrafiltration",
		title="Ultrafiltration",
		fields=(
			N("tss_mg_l", "Total Suspended Solids (TSS)"),
			N("turbidity_ntu", "Turbidity"),
			N("toc_mg_l", "Total Organic Carbon (TOC)"),
			T("water_temperature_range", "Water Temperature Range"),
			T("ph_and_chemical_composition", "pH and Chemical Composition"),
			N("target_flow_rate", "Target Flow Rate"),
			N("recovery_rate_percent", "Recovery Rate (%)"),
			C("automation_level", "Automation Level", "Manual", "Semi-automatic", "Fully automatic"),
		),
	),
	"stp": FormSpec(
		key="stp",
		title="STP (Sewage Treatment Plant)",
		fields=_STP_FIELDS,
	),
	"etp": FormSpec(
		key="etp",
		title="ETP (Effluent Treatment Plant)",
		fields=_STP_FIELDS,
	),
	"grundfos": FormSpec(
		key="grundfos",
		title="Grundfos Pump",
		fields=(
			T("model", "Model"),
			T("part_number", "Part Number"),
			C("type_of_pump", "Type of Pump", "Horizontal", "Vertical", "Submersible"),
			N("flow_rate_m3_hr", "Flow Rate (m3/hour)"),
			N("head_mwc", "Head (MWC)"),
			T("applications", "Applications"),
		),
		project_location=False,
		note="For industrial purposes only.",
	),
	"bottling": FormSpec(
		key="bottling",
		title="Bottling Machineries",
		fields=(
			N("production_speed_bph", "Production Speed (BPH)"),
			T("product_to_be_filled", "Product to be Filled"),
			T("machine_type", "Machine Type"),
			N("production_capacity_bph", "Production Capacity (BPH)"),
			T("container_material", "Container Material"),
			T("cap_type_and_material", "Cap Type & Material"),
			T("labeling_type", "Labeling Type"),
		),
	),
	"mineral_dosing": FormSpec(
		key="mineral_dosing",
		title="Mineral Dosing",
		fields=(
			N("inlet_water_tds_mg_l", "Inlet Water TDS (mg/l)"),
			N("number_of_minerals", "Number of Minerals (Nos)"),
			N("final_tds_mg_l", "Final TDS Required (mg/l)"),
			N("final_ph", "Final pH Required"),
			Y("preparation_tank_required", "Is Preparation Tank Required?"),
			Y("flow_measurement_required", "Is Flow Measurement Required?"),
			C("minerals_tank_material", "Minerals Tank Material", "SS", "PP"),
			N("water_flow_rate_m3_hr", "Water Flow Rate (m3/hour)"),
			Y("level_monitoring_required", "Level Monitoring Required?"),
			Y("agitation_required", "Agitation Required?"),
		),
	),
}

# Form Type dropdown value (Lead Enquiry.form_type) -> FORMS key.
FORM_TYPE_TO_KEY = {
	"DAF": "daf",
	"Anaerobic System": "anaerobic",
	"RO": "ro",
	"Pre-filter": "prefilter",
	"Ultrafiltration": "ultrafiltration",
	"STP": "stp",
	"ETP": "etp",
	"Grundfos": "grundfos",
	"Bottling Machineries": "bottling",
	"Mineral Dosing": "mineral_dosing",
}
