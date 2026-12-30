// Customer overview: adds the billing-currency amount (Customer > Billing Currency) inside the
// Net Sales, Receivable and Overdue cards, as the first line of each card's caption, converted at
// the exchange rate for the as-of date and marked "≈". The company-currency figures above stay as
// they are. Shown only when the billing currency differs from the company currency (see
// alantech_erp/sales/customer_billing_overview.py).
(function () {
	function patch() {
		const P = erpnext.CustomerOverview && erpnext.CustomerOverview.prototype;
		if (!P) return false;
		if (P.__alt_billing) return true;
		P.__alt_billing = true;

		const load = P.load;
		P.load = function (opts) {
			load.call(this, opts);
			this.fetch_billing();
		};

		P.fetch_billing = function () {
			if (!this.state?.company || !this.party) return; // not loaded yet: load() calls this again
			const token = (this.billing_seq = (this.billing_seq || 0) + 1);
			frappe
				.xcall("alantech_erp.sales.customer_billing_overview.get_billing_overview", {
					customer: this.party,
					company: this.state.company,
					period: this.state.period,
				})
				.then((data) => {
					if (token !== this.billing_seq) return;
					this.billing = data || null;
					this.render_position();
				})
				.catch(() => {
					if (token !== this.billing_seq) return;
					this.billing = null;
				});
		};

		const position_cards = P.position_cards;
		P.position_cards = function () {
			const cards = position_cards.call(this);
			const b = this.billing;
			if (!b || !b.available) return cards;
			const amounts = {
				[__("Net Sales")]: b.net_sales,
				[__("Receivable")]: b.receivable,
				[__("Overdue")]: b.overdue,
			};
			return cards.map((card) => {
				if (!card || !(card.label in amounts)) return card;
				const line = "≈ " + format_currency(flt(amounts[card.label]), b.currency, 0);
				return { ...card, caption: card.caption ? `${line} · ${card.caption}` : line };
			});
		};
		return true;
	}

	// erpnext's overview class may load after this file, so retry until it exists (about 20 s max)
	let tries = 0;
	const timer = setInterval(() => {
		if (patch() || ++tries > 100) clearInterval(timer);
	}, 200);

	frappe.ui.form.on("Customer", {
		refresh(frm) {
			patch();
			const overview = frm.customer_overview;
			if (overview && overview.billing_seq === undefined) overview.fetch_billing();
		},
	});
})();
