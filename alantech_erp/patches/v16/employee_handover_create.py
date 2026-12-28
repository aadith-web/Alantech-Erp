"""Employees can add their own Employee Asset Handover as a draft; HR submits it (user request 2026-12-28).
The Employee role had read only. New sites get the same from after_migrate (setup/asset_handover.py)."""

from alantech_erp.setup.asset_handover import allow_employee_handovers


def execute():
	allow_employee_handovers(update=True)
