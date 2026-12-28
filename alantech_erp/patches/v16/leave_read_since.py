"""Leave Applications that exist when read tracking is installed count as read (setup/leave_read_status.py)."""

from alantech_erp.setup.leave_read_status import set_read_since


def execute():
	set_read_since()
