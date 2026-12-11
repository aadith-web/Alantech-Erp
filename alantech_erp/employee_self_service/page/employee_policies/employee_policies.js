// Employee Self Service > HR Policies: the Company Policies that apply to the signed-in user, as a
// reader: category pills, the policy list on the left, the open policy on the right (key points,
// collapsible sections, PDF, the category's action). Section HTML is sanitised on the server. Data: alantech_erp.employee_self_service.api
// .get_my_policies. HR manages policies from HR & Payroll > Company Policy.
frappe.pages["employee-policies"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Company Policies"), single_column: true });
	wrapper.alt_policies = new AltCompanyPolicies(page);
};

frappe.pages["employee-policies"].on_page_show = function (wrapper) {
	wrapper.alt_policies && wrapper.alt_policies.load();
};

const ALT_CP_ICONS = {
	leave: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M10 14l4 4M14 14l-4 4"/>',
	loan: '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M6 12h.01M18 12h.01"/>',
	expense: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8M12 17.5v-11"/>',
	attendance: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
	safety: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
	default: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4M10 9H8M16 13H8M16 17H8"/>',
	download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/>',
	arrow: '<path d="M5 12h14M12 5l7 7-7 7"/>',
};
// tile colours, by category keyword, then in turn for the others
const ALT_CP_TONES = ["blue", "green", "orange", "purple", "teal", "pink"];

function alt_cp_svg(name, size = 20) {
	return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ALT_CP_ICONS[name] || ALT_CP_ICONS.default}</svg>`;
}

class AltCompanyPolicies {
	constructor(page) {
		this.page = page;
		this.category = "All";
		this.selected = null;
		this.policies = [];
		this.$root = $(`<div class="acp">
			<p class="acp-sub">${__("The rules and benefits that apply to you at Alantech.")}</p>
			<div class="acp-pills" role="tablist"></div>
			<div class="acp-body"></div>
		</div>`).appendTo(page.main);
		this.$root.on("click", ".acp-pill", (e) => {
			this.category = $(e.currentTarget).attr("data-category");
			this.selected = null;
			this.render();
		});
		this.$root.on("click", ".acp-item", (e) => {
			this.selected = $(e.currentTarget).attr("data-name");
			this.render();
		});
		this.$root.on("click", ".acp-action", (e) => {
			const doctype = $(e.currentTarget).attr("data-doctype");
			frappe.new_doc(doctype);
		});
	}

	load() {
		frappe
			.xcall("alantech_erp.employee_self_service.api.get_my_policies")
			.then((r) => {
				this.employee = r.employee;
				this.policies = r.policies || [];
				this.render();
			});
	}

	kind(policy) {
		const c = (policy.category || "").toLowerCase();
		return ["leave", "loan", "expense", "attendance", "safety"].find((k) => c.includes(k)) || "default";
	}

	tone(policy) {
		const fixed = { leave: "blue", loan: "green", expense: "orange", attendance: "purple", safety: "teal" };
		const kind = this.kind(policy);
		if (fixed[kind]) return fixed[kind];
		const cats = [...new Set(this.policies.map((p) => p.category))];
		return ALT_CP_TONES[cats.indexOf(policy.category) % ALT_CP_TONES.length];
	}

	render() {
		const esc = frappe.utils.escape_html;
		const cats = [...new Set(this.policies.map((p) => p.category).filter(Boolean))].sort();
		if (!cats.includes(this.category)) this.category = "All";
		this.$root.find(".acp-pills").html(
			cats.length
				? ["All", ...cats]
						.map(
							(c) => `<button type="button" role="tab" class="acp-pill ${c === this.category ? "is-on" : ""}"
								data-category="${esc(c)}" aria-selected="${c === this.category}">${esc(__(c))}</button>`
						)
						.join("")
				: ""
		);

		const shown = this.policies.filter((p) => this.category === "All" || p.category === this.category);
		const $body = this.$root.find(".acp-body");
		if (!shown.length) {
			$body.html(`<div class="acp-card acp-empty">
				${alt_cp_svg("default", 28)}
				<div class="acp-empty-title">${__("No policies yet")}</div>
				<div class="acp-empty-text">${
					this.employee
						? __("Policies HR publishes for you will appear here.")
						: __("Your user is not linked to an active Employee, so no policies apply.")
				}</div>
			</div>`);
			return;
		}
		if (!shown.some((p) => p.name === this.selected)) this.selected = shown[0].name;
		const list = shown
			.map(
				(p) => `<button type="button" class="acp-item ${p.name === this.selected ? "is-on" : ""}" data-name="${esc(p.name)}">
					<span class="acp-tile acp-tone-${this.tone(p)}">${alt_cp_svg(this.kind(p), 18)}</span>
					<span class="acp-item-text">
						<span class="acp-item-title">${esc(p.title)}</span>
						<span class="acp-item-cat">${esc(p.category)}</span>
					</span>
					${p.badge ? `<span class="acp-badge">${esc(__(p.badge))}</span>` : ""}
				</button>`
			)
			.join("");
		$body.html(`<div class="acp-card acp-list">${list}</div><div class="acp-card acp-detail"></div>`);
		this.render_detail(shown.find((p) => p.name === this.selected));
	}

	render_detail(p) {
		const esc = frappe.utils.escape_html;
		const date = (d) => (d ? frappe.datetime.str_to_user(d) : "");
		const meta = [
			p.category,
			p.version && __("Version {0}", [String(p.version).replace(/\.0$/, "")]),
			p.effective_date && __("Effective {0}", [date(p.effective_date)]),
			p.last_updated && __("Last updated {0}", [date(p.last_updated)]),
			p.owner && __("Owner: {0}", [p.owner]),
		]
			.filter(Boolean)
			.map(esc)
			.join(" · ");
		const pdf = p.file
			? p.file
			: `/api/method/frappe.utils.print_format.download_pdf?doctype=${encodeURIComponent("Company Policy")}&name=${encodeURIComponent(p.name)}`;
		const points = p.key_points.length
			? `<div class="acp-points"><div class="acp-points-title">${__("Key Points")}</div>
				<ul>${p.key_points.map((k) => `<li>${esc(k)}</li>`).join("")}</ul></div>`
			: "";
		const sections = p.sections
			.map(
				(s) => `<details class="acp-section"><summary>${esc(s.heading)}</summary>
					<div class="acp-section-body">${s.content || ""}</div></details>`
			)
			.join("");
		const action = p.action
			? `<button type="button" class="acp-action" data-doctype="${esc(p.action.doctype)}">${esc(__(p.action.label))} ${alt_cp_svg("arrow", 14)}</button>`
			: "";
		this.$root.find(".acp-detail").html(`
			<div class="acp-head">
				<span class="acp-tile acp-tile-lg acp-tone-${this.tone(p)}">${alt_cp_svg(this.kind(p), 24)}</span>
				<div class="acp-head-text">
					<h2 class="acp-title">${esc(p.title)}</h2>
					<div class="acp-meta">${meta}</div>
				</div>
				<a class="acp-pdf" href="${pdf}" target="_blank" rel="noopener">${alt_cp_svg("download", 16)} ${__("PDF")}</a>
			</div>
			${p.summary ? `<p class="acp-summary">${esc(p.summary)}</p>` : ""}
			${points}
			${sections ? `<div class="acp-sections">${sections}</div>` : ""}
			${action}`);
	}
}
