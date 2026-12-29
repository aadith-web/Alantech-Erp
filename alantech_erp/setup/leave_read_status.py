# Copyright (c) 2026, JincyTricta and contributors
# For license information, please see license.txt
"""Leave Application list: applications an Admin / HR user has not opened yet are shown in blue.

Read state is per user: one "Leave Application Read" row for each user who opened an application.
Frappe's own Track Seen is not used: every save clears it for all other users, so an approval would
make an application unread again. The application itself is never written to.

    mark_read()   the form was opened (public/js/leave_application_read.js)
    get_unread()  which of the rows on the list are unread for the signed-in user

Applications made before this feature was installed count as read (READ_SINCE, set once by
patches/v16/leave_read_since.py), so the old ones do not all turn blue.
"""

import frappe

DOCTYPE = "Leave Application"
READ = "Leave Application Read"
READ_SINCE = "alt_leave_read_since"
# the same list is in public/js/leave_application_read.js
READER_ROLES = {"System Manager", "HR Manager", "HR User", "HR Executive"}


def is_reader(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(READER_ROLES & set(frappe.get_roles(user)))


@frappe.whitelist(methods=["POST"])
def mark_read(name: str):
	if not is_reader():
		return
	frappe.has_permission(DOCTYPE, "read", doc=name, throw=True)
	user = frappe.session.user
	if frappe.db.exists(READ, {"leave_application": name, "user": user}):
		return
	now = frappe.utils.now()
	# ignore_duplicates: the same application opened in two tabs at once
	frappe.db.bulk_insert(
		READ,
		["name", "owner", "modified_by", "creation", "modified", "leave_application", "user", "read_on"],
		[(frappe.generate_hash(length=10), user, user, now, now, name, user, now)],
		ignore_duplicates=True,
	)


@frappe.whitelist(methods=["POST"])
def get_unread(names: str | list) -> list[str]:
	"""Those of `names` the current user may read and has not opened."""
	names = frappe.parse_json(names)
	if not names or not is_reader():
		return []
	filters = [["name", "in", names]]
	since = frappe.db.get_default(READ_SINCE)
	if since:
		filters.append(["creation", ">", since])
	new = frappe.get_list(DOCTYPE, filters=filters, pluck="name", limit_page_length=0)
	if not new:
		return []
	read = set(
		frappe.get_all(
			READ,
			filters={"user": frappe.session.user, "leave_application": ["in", new]},
			pluck="leave_application",
		)
	)
	return [name for name in new if name not in read]


def on_application_trash(doc, method=None):
	# also because a deleted application's ID can be given to a new one
	frappe.db.delete(READ, {"leave_application": doc.name})


def on_user_trash(doc, method=None):
	frappe.db.delete(READ, {"user": doc.name})


def set_read_since():
	if not frappe.db.get_default(READ_SINCE):
		frappe.db.set_default(READ_SINCE, frappe.utils.now())
