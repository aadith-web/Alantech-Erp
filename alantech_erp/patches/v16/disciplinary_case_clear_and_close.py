"""Disciplinary Case: "Clear and Close" for a Cleared decision instead of Apply Action (ClickUp
14yr2e58rwx). Replaces the workflow's states and transitions with the ones in disciplinary_case.py."""

from alantech_erp.alantech.doctype.disciplinary_case import disciplinary_case as dc


def execute():
	dc.sync_workflow()
