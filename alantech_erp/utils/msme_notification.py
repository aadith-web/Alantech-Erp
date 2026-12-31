import frappe
from html import escape
from hashlib import sha256
from frappe.utils import cint, today, add_days


def get_notification_days():
    # 0 (no reminder) while the site has not been migrated yet: this runs on every desk page
    if not frappe.get_meta("Accounts Settings").has_field("alt_msme_notification_days"):
        return 0

    return cint(
        frappe.db.get_single_value(
            "Accounts Settings",
            "alt_msme_notification_days"
        )
    )


def check_msme_invoices():

    # Fetch MSME notification days from Accounts Settings
    notification_days = get_notification_days()

    if notification_days <= 0:
        return

    current_date = today()
    reminder_days = notification_days - 1

    target_posting_date = add_days(
        current_date, -reminder_days
    )


    # Fetch MSME Customers
    customers = frappe.get_all(
        "Customer",
        filters={
            "alt_udyam_id": ["is", "set"]
        },
        pluck="name"
    )


    # Fetch Sales Invoices
    sales_invoices = []

    if customers:
        sales_invoices = frappe.get_all(
            "Sales Invoice",
            filters={
                "docstatus": 1,
                "posting_date": target_posting_date,
                "outstanding_amount": [">", 0],
                "is_return": 0,
                "customer": ["in", customers]
            },
            fields=[
                "name",
                "customer",
                "customer_name",
                "posting_date",
                "grand_total",
                "outstanding_amount",
                "currency"
            ]
        )


    # Fetch MSME Suppliers
    suppliers = frappe.get_all(
        "Supplier",
        filters={
            "alt_udyam_id": ["is", "set"]
        },
        pluck="name"
    )


    # Fetch Purchase Invoices
    purchase_invoices = []

    if suppliers:
        purchase_invoices = frappe.get_all(
            "Purchase Invoice",
            filters={
                "docstatus": 1,
                "posting_date": target_posting_date,
                "outstanding_amount": [">", 0],
                "is_return": 0,
                "supplier": ["in", suppliers]
            },
            fields=[
                "name",
                "supplier",
                "supplier_name",
                "posting_date",
                "grand_total",
                "outstanding_amount",
                "currency"
            ]
        )


    if not sales_invoices and not purchase_invoices:
        return

    # Fetch Accounts Team users
    users = get_accountant_users()

    if not users:
        return

    # Fetch Email Template
    template_name = "MSME Payment Reminder"

    if not frappe.db.exists("Email Template", template_name):
        frappe.throw(
            f"Email Template '{template_name}' does not exist."
        )

    email_template = frappe.get_doc(
        "Email Template",
        template_name
    )

    # Validate Email Template content
    if not email_template.use_html:
        frappe.throw(
            "Enable Use HTML in MSME Payment Reminder Email Template."
        )

    if not (email_template.response_html or "").strip():
        frappe.throw(
            "MSME Email Template HTML content is empty."
        )

    # Sales Invoice notifications
    for invoice in sales_invoices:

        subject, message = prepare_notification_message(
            invoice,
            "Sales Invoice",
            notification_days,
            email_template
        )



        send_email_notification(
            users,
            subject,
            message,
            "Sales Invoice",
            invoice.name,
            current_date
        )

    # Purchase Invoice notifications
    for invoice in purchase_invoices:

        subject, message = prepare_notification_message(
            invoice,
            "Purchase Invoice",
            notification_days,
            email_template
        )



        send_email_notification(
            users,
            subject,
            message,
            "Purchase Invoice",
            invoice.name,
            current_date
        )


def get_accountant_users():

    # Accounts Team roles
    accounts_roles = [
        "Accountant",
        "Accounts User",
        "Accounts Manager"
    ]

    # Fetch users having any of the above roles
    accountant_users = frappe.get_all(
        "Has Role",
        filters={
            "role": ["in", accounts_roles],
            "parenttype": "User"
        },
        pluck="parent"
    )

    if not accountant_users:
        return []

    # Remove duplicate users
    accountant_users = sorted(set(accountant_users))

    # Fetch enabled System Users
    users = frappe.get_all(
        "User",
        filters={
            "name": ["in", accountant_users],
            "enabled": 1,
            "user_type": "System User"
        },
        fields=[
            "name",
            "email",
            "full_name"
        ]
    )

    return users


def prepare_notification_message(
    invoice,
    invoice_type,
    notification_days,
    email_template
):

    # Calculate payment deadline
    payment_deadline = add_days(
        invoice.posting_date,
        notification_days
    )

    # Identify Customer or Supplier
    if invoice_type == "Sales Invoice":
        party_label = "Customer"
        party_name = invoice.customer_name
    else:
        party_label = "Supplier"
        party_name = invoice.supplier_name

    # Prepare template context
    context = {
        "invoice_type": invoice_type,
        "invoice_name": invoice.name,
        "party_label": party_label,
        "party_name": party_name,
        "posting_date": invoice.posting_date,
        "payment_deadline": payment_deadline,
        "currency": invoice.currency,
        "grand_total": f"{invoice.grand_total:,.2f}",
        "outstanding_amount": f"{invoice.outstanding_amount:,.2f}",
        "remaining_days": 1
    }

    # Render email subject
    subject = frappe.render_template(
        email_template.subject,
        context
    )

    # Escape dynamic values for HTML
    html_context = {
        key: escape(str(value))
        for key, value in context.items()
    }

    # Render email message
    message = frappe.render_template(
        email_template.response_html,
        html_context
    )

    return subject, message


def send_email_notification(
    users,
    subject,
    message,
    invoice_type,
    invoice_name,
    reminder_date
):

    # Fetch unique email recipients
    recipients = sorted({
        user.email.strip().lower()
        for user in users
        if user.email and user.email.strip()
    })

    if not recipients:
        return

    for recipient in recipients:

        # Generate unique reminder key
        reminder_key = (
            f"MSME|{invoice_type}|{invoice_name}|"
            f"{reminder_date}|{recipient}"
        )

        unique_id = sha256(
            reminder_key.encode()
        ).hexdigest()

        message_id = (
            f"msme-{unique_id}@{frappe.local.site}"
        )

        # Prevent duplicate email queue creation
        existing_email = frappe.db.exists(
            "Email Queue",
            {
                "reference_doctype": invoice_type,
                "reference_name": invoice_name,
                "message": [
                    "like",
                    f"%{message_id}%"
                ]
            }
        )

        if existing_email:
            continue

        # Queue email for individual recipient
        frappe.sendmail(
            recipients=[recipient],
            subject=subject,
            message=message,
            reference_doctype=invoice_type,
            reference_name=invoice_name,
            message_id=message_id,
            delayed=True
        )


@frappe.whitelist()
def get_pending_msme_alerts():

    # Check Accounts Team roles
    accounts_roles = {
        "Accountant",
        "Accounts User",
        "Accounts Manager"
    }

    user_roles = set(frappe.get_roles(frappe.session.user))

    if not accounts_roles.intersection(user_roles):
        return []

    # Fetch notification days
    notification_days = get_notification_days()

    if notification_days <= 0:
        return []

    # Calculate reminder date
    target_posting_date = add_days(
        today(),
        -(notification_days - 1)
    )

    alerts = []

    # Customer and Supplier configuration
    configurations = [
        (
            "Customer",
            "alt_udyam_id",
            "Sales Invoice",
            "customer",
            "customer_name"
        ),
        (
            "Supplier",
            "alt_udyam_id",
            "Purchase Invoice",
            "supplier",
            "supplier_name"
        )
    ]

    for (
        party_type,
        udyam_field,
        invoice_type,
        party_field,
        party_name_field
    ) in configurations:

        # Check invoice read permission
        if not frappe.has_permission(invoice_type, "read"):
            continue

        parties = frappe.get_all(
            party_type,
            filters={
                udyam_field: ["is", "set"]
            },
            pluck="name"
        )

        if not parties:
            continue

        # Fetch permitted pending invoices
        invoices = frappe.get_list(
            invoice_type,
            filters={
                "docstatus": 1,
                "posting_date": target_posting_date,
                "outstanding_amount": [">", 0],
                "is_return": 0,
                party_field: ["in", parties]
            },
            fields=[
                "name",
                party_name_field,
                "posting_date",
                "outstanding_amount",
                "currency"
            ],
            limit_page_length=0
        )

        for invoice in invoices:

            alerts.append({
                "invoice_type": invoice_type,
                "invoice_name": invoice.name,
                "party_type": party_type,
                "party_name": invoice.get(party_name_field),
                "posting_date": invoice.posting_date,
                "payment_deadline": add_days(
                    invoice.posting_date,
                    notification_days
                ),
                "outstanding_amount": invoice.outstanding_amount,
                "currency": invoice.currency,
                "remaining_days": 1
            })

    return alerts