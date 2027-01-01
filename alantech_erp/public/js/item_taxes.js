// Tax per item on the sales and purchase forms (sales/item_taxes.py, setup/item_tax_form.py).
//  - Tax of a row: every enabled Item Tax Template of the company; VAT 5% not for a Local customer (India)
//  - the tax lines are asked from the server when an item's tax, the party, an address or the place of supply changes,
//    so the total is right before the document is saved
//  - under Tax in the total panel: one line per tax (CGST 9%, SGST 9%...), or why there is none, and the link that
//    opens the Tax Details section (the tax table, for a freight line or a check)
(() => {
	const SALES = ["Quotation", "Sales Order", "Delivery Note", "Sales Invoice"];
	const PURCHASE = ["Supplier Quotation", "Purchase Order", "Purchase Receipt", "Purchase Invoice"];
	const VAT = "VAT 5%";
	const PARTY = [
		"company", "customer", "party_name", "quotation_to", "supplier", "customer_address", "company_address", "supplier_address",
		"billing_address", "shipping_address", "shipping_address_name", "dispatch_address_name", "place_of_supply", "gst_category",
		"company_gstin", "billing_address_gstin", "supplier_gstin", "is_export_with_gst", "is_reverse_charge", "tax_category",
	];
	// "VAT 5% - AT" is shown as "VAT 5%": there is one company
	frappe.form.link_formatters["Item Tax Template"] = (value) => String(value || "").replace(/ - [^-]+$/, "");
	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
	const editable = (frm) => !frm.doc.docstatus && !(frm.doc.is_return && frm.doc.return_against) && !frm.doc.is_pos;

	// what the lines depend on
	const state = (frm) =>
		JSON.stringify([
			PARTY.map((f) => frm.doc[f] || ""),
			[...new Set((frm.doc.items || []).map((row) => row.item_tax_template || ""))].sort(),
			(frm.doc.taxes || []).map((row) => row.account_head || ""),
		]);

	const update = frappe.utils.debounce(async (frm) => {
		if (window.cur_frm !== frm || !editable(frm) || !frm.doc.company || !(frm.doc.items || []).some((row) => row.item_code)) return;
		// India Compliance fills its own lines after the party; its answer comes first
		if (frm.updating_party_details) return update(frm);
		const asked = state(frm);
		if (frm.__alt_tax_state === asked) return;
		const name = frm.doc.name;
		let answer;
		try {
			answer = await frappe.xcall("alantech_erp.sales.item_taxes.get_tax_lines", { doc: frm.doc });
		} catch (e) {
			return; // the lines are made on save too
		}
		if (frm.doc.name !== name || state(frm) !== asked) return update(frm);
		const heads = (rows) => JSON.stringify((rows || []).map((row) => row.account_head));
		if (heads(answer.taxes) !== heads(frm.doc.taxes)) {
			const old = new Map((frm.doc.taxes || []).map((row) => [row.name, row]));
			const rows = answer.taxes.map((row) => (row.name && old.get(row.name)) || row);
			frm.doc.taxes = [];
			rows.forEach((row) => {
				if (row.doctype) {
					row.idx = frm.doc.taxes.length + 1;
					frm.doc.taxes.push(row);
					return;
				}
				const { name: _name, ...values } = row;
				Object.assign(frappe.model.add_child(frm.doc, "taxes"), values);
			});
			if (frm.fields_dict.taxes_and_charges) frm.doc.taxes_and_charges = answer.taxes_and_charges || "";
			frm.refresh_field("taxes");
			await frm.cscript.refresh_item_tax_rates?.();
			frm.dirty();
		}
		frm.__alt_tax_note = answer.note;
		frm.__alt_tax_state = state(frm);
		draw(frm);
	}, 250);

	/* ---------------------------------------------------------------- total panel */

	const RATE = (frm, account) => {
		const rates = new Set();
		(frm.doc.items || []).forEach((row) => {
			try {
				const rate = JSON.parse(row.item_tax_rate || "{}")[account];
				if (rate !== undefined && rate !== "N/A" && flt(rate)) rates.add(flt(rate));
			} catch (e) {
				// no rate shown
			}
		});
		return [...rates].sort((a, b) => a - b).map((r) => `${r}%`).join(" / ");
	};

	// Total Qty and Line Items: the first lines of the panel. Called by the items table too (a new empty row changes only
	// the count); true: they are in the panel, so not under the table (drawer_table_cards.js, grid_row_views.js)
	function draw_count(frm) {
		const form = [...SALES, ...PURCHASE].includes(frm?.doctype) && frm.fields_dict.total_taxes_and_charges?.$wrapper?.[0]?.parentElement;
		if (!form) return false;
		let box = form.querySelector(":scope > .alt-sum-count");
		if (!box) {
			box = document.createElement("div");
			box.className = "alt-sum-count";
			form.prepend(box);
		}
		const rows = frm.doc.items || [];
		const qty = flt(rows.reduce((sum, row) => sum + flt(row.qty), 0), 3);
		const decimals = (String(qty).split(".")[1] || "").length; // 2.5 is not shown as 3
		const html = `<div><span>${__("Total Qty")}</span><b>${format_number(qty, null, decimals)}</b></div><div><span>${__("Line Items")}</span><b>${rows.length}</b></div>`;
		if (box.__html !== html) box.innerHTML = box.__html = html;
		return true;
	}
	frappe.ui.form.alt_item_count = (grid) => grid.df?.fieldname === "items" && draw_count(grid.frm);

	function draw(frm) {
		draw_count(frm);
		const control = frm.fields_dict.total_taxes_and_charges?.$wrapper?.[0];
		if (!control) return;
		frm.layout.wrapper[0].classList.toggle("alt-tax-closed", !frm.__alt_tax_open);
		let box = control.parentElement.querySelector(":scope > .alt-sum-taxes");
		if (!box) {
			box = document.createElement("div");
			box.className = "alt-sum-taxes";
			// Tax Details and the tax breakups: closed until asked for
			box.addEventListener("click", (e) => {
				if (!e.target.closest(".alt-sum-more")) return;
				frm.__alt_tax_open = !frm.__alt_tax_open;
				draw(frm);
				if (frm.__alt_tax_open) frm.fields_dict.taxes?.$wrapper[0].scrollIntoView({ block: "center", behavior: "smooth" });
			});
			control.after(box);
		}
		const lines = (frm.doc.taxes || [])
			.filter((row) => flt(row.tax_amount) || flt(row.tax_amount_after_discount_amount))
			.map((row) => {
				const rate = row.charge_type === "Actual" ? "" : RATE(frm, row.account_head) || (flt(row.rate) ? `${flt(row.rate)}%` : "");
				const text = String(row.description || row.account_head || "").replace(/<[^>]*>/g, "").replace(/\s+@.*$/, "");
				return `<div><span>${esc(__(text))}${rate && !text.includes("%") ? ` <i>${rate}</i>` : ""}</span><b>${format_currency(row.tax_amount_after_discount_amount || row.tax_amount, frm.doc.currency)}</b></div>`;
			});
		const note = editable(frm) && !lines.length && frm.__alt_tax_note ? `<p>${esc(frm.__alt_tax_note)}</p>` : "";
		const open = !!frm.__alt_tax_open;
		const html = lines.join("") + note +
			`<button type="button" class="alt-sum-more">${open ? __("Hide tax details") : __("Tax details")}</button>`;
		if (box.__html !== html) box.innerHTML = box.__html = html;
		draw_company_currency(frm, control.parentElement);
	}

	// another currency than the company's: the same total in the company's currency, at the end of the panel
	// (ERPNext's own base_ fields, a long list with long names, are hidden in alantech_desk.css)
	function draw_company_currency(frm, form) {
		const doc = frm.doc;
		const own = doc.company && window.erpnext?.get_currency?.(doc.company);
		let box = form.querySelector(":scope > .alt-sum-base");
		if (!own || !doc.currency || doc.currency === own) return box?.remove();
		if (!box) {
			box = document.createElement("div");
			box.className = "alt-sum-base";
			form.append(box);
		}
		const row = (label, value, main) =>
			`<div${main ? ' class="main"' : ""}><span>${esc(label)}</span><b>${format_currency(value, own)}</b></div>`;
		const optional = (label, value) => (flt(value) ? row(label, value) : "");
		const rounded = !cint(doc.disable_rounded_total) && flt(doc.base_rounded_total);
		const html =
			`<header><span>${esc(__("In {0}", [own]))}</span><em>1 ${esc(doc.currency)} = ${format_currency(doc.conversion_rate, own, 4).replace(/(\.\d\d\d*?)0+$/, "$1")}</em></header>` +
			row(__("Sub Total"), doc.base_total) +
			optional(__("Discount"), -flt(doc.base_discount_amount)) +
			optional(__("Tax"), doc.base_total_taxes_and_charges) +
			(rounded ? optional(__("Adjustment"), doc.base_rounding_adjustment) : "") +
			row(__("Grand Total"), rounded || doc.base_grand_total, true);
		if (box.__html !== html) box.innerHTML = box.__html = html;
	}

	/* ---------------------------------------------------------------- Tax of a row */

	const load_customer = async (frm) => {
		const customer = frm.doc.customer || (frm.doc.quotation_to === "Customer" ? frm.doc.party_name : null) || "";
		if (frm.__alt_tax_customer === customer) return;
		frm.__alt_tax_customer = customer;
		frm.__alt_local = false;
		if (!customer) return;
		const { message } = await frappe.db.get_value("Customer", customer, "alt_tax_type");
		if (frm.__alt_tax_customer === customer) frm.__alt_local = message?.alt_tax_type === "Local";
	};

	const set_query = (frm) =>
		frm.set_query("item_tax_template", "items", () => {
			const filters = [["company", "=", frm.doc.company || ""], ["disabled", "=", 0]];
			if (SALES.includes(frm.doctype) && frm.__alt_local && frm.doc.gst_category !== "Overseas") filters.push(["title", "!=", VAT]);
			return { filters };
		});

	for (const doctype of [...SALES, ...PURCHASE]) {
		const events = {
			refresh(frm) {
				set_query(frm); // after ERPNext's own
				if (SALES.includes(doctype)) load_customer(frm);
				frm.__alt_tax_state = frm.is_new() ? null : state(frm); // a saved document has its lines
				if (frm.is_new() || !(frm.doc.taxes || []).length) frm.__alt_tax_state = null;
				draw(frm);
				update(frm);
			},
			total_taxes_and_charges: draw,
			currency: draw,
			conversion_rate: draw,
			taxes_remove: update,
			items_remove: update,
		};
		PARTY.forEach((field) => (events[field] = (frm) => {
			if (["customer", "party_name"].includes(field)) load_customer(frm);
			update(frm);
		}));
		frappe.ui.form.on(doctype, events);
		frappe.ui.form.on(`${doctype} Item`, {
			item_tax_template: (frm) => update(frm),
			item_code: (frm) => update(frm),
		});
	}

	// Prices for a document without items: ERPNext asks two or three times while a form opens, only to get the price
	// list's currency and rate. The same question is answered from the first one; with an item it always asks.
	$(document).on("app_ready", () => {
		const proto = window.erpnext?.TransactionController?.prototype;
		if (!proto?.apply_price_list || proto.__alt_price_list) return;
		proto.__alt_price_list = true;
		const FIELDS = ["price_list_currency", "plc_conversion_rate"];
		const answers = new Map();
		const apply = proto.apply_price_list;
		proto.apply_price_list = function (item, ...rest) {
			const { frm } = this;
			const doc = frm.doc;
			if (item || !doc.items || doc.items.some((row) => row.item_code)) return apply.call(this, item, ...rest);
			const key = JSON.stringify([doc.doctype, doc.company, doc.selling_price_list || doc.buying_price_list, doc.currency,
				doc.conversion_rate, doc.transaction_date || doc.posting_date]);
			const known = answers.get(key);
			if (known) {
				FIELDS.forEach((f, i) => doc[f] !== known[i] && frm.set_value(f, known[i]));
				return;
			}
			const call = apply.call(this, item, ...rest);
			call?.then?.((r) => {
				const parent = r?.message?.parent;
				if (parent && FIELDS.every((f) => parent[f])) answers.set(key, FIELDS.map((f) => parent[f]));
			});
			return call;
		};
	});

	// every calculation: the lines follow
	$(document).on("app_ready", () => {
		const proto = window.erpnext?.taxes_and_totals?.prototype;
		if (!proto || proto.__alt_lines) return;
		proto.__alt_lines = true;
		const calculate = proto.calculate_taxes_and_totals;
		proto.calculate_taxes_and_totals = async function (...args) {
			const out = await calculate.apply(this, args);
			if (this.frm?.fields_dict?.total_taxes_and_charges) draw(this.frm);
			return out;
		};
	});
})();
