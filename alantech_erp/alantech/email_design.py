"""AlanTech email layout: the one design every alantech_erp email uses (brand blue #258db6).

`frame` wraps any HTML in the header and footer. `card` adds an intro line and a table of label/value
rows. `wrap` frames a message unless it is framed already, so a message from a template or from `card`
is not wrapped twice.
"""

MARKER = 'data-alantech-email="1"'


def frame(inner_html):
	return (
		f'<table role="presentation" {MARKER} width="100%" cellpadding="0" cellspacing="0" '
		'style="background:#f4f6f8;padding:24px 0;font-family:Arial,Helvetica,sans-serif">'
		'<tr><td align="center">'
		'<table role="presentation" width="560" cellpadding="0" cellspacing="0" '
		'style="background:#ffffff;border-radius:8px;overflow:hidden;max-width:560px">'
		'<tr><td style="background:#258db6;padding:18px 24px;color:#ffffff;font-size:18px;font-weight:bold">AlanTech</td></tr>'
		'<tr><td style="padding:24px;color:#101828;font-size:15px;line-height:22px">'
		f"{inner_html}"
		'</td></tr>'
		'<tr><td style="padding:14px 24px;background:#f4f6f8;color:#6b6b6b;font-size:12px">'
		'This is an automatic message from AlanTech ERP.</td></tr>'
		'</table></td></tr></table>'
	)


def card(intro, rows, after=""):
	body = "".join(
		f'<tr><td style="padding:8px 0;color:#6b6b6b;width:40%">{label}</td>'
		f'<td style="padding:8px 0">{value}</td></tr>'
		for label, value in rows
	)
	inner = (
		f'<p style="margin:0 0 16px">{intro}</p>'
		'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
		f'style="font-size:14px;color:#101828">{body}</table>'
		f"{after}"
	)
	return frame(inner)


def is_framed(message):
	return MARKER in (message or "")


def wrap(message):
	return message if is_framed(message) else frame(message)
