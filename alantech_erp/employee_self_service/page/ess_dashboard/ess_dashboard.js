// Employee Self Service > Home: the employee's own dashboard.
//   header      title, My Profile, Apply Leave
//   KPI cards   attendance this month (present / working days), leave balance, absent days,
//               documents expiring (next 10 days), pending leave requests
//   left        Leave Balance (per leave type), Documents Expiring, Announcements
//   middle      Attendance Summary (donut, month picker), Pending Leave Applications, My Calendar
//   right       Quick Actions (incl. Check In / Check Out), Upcoming Holidays
// Data: alantech_erp.employee_self_service.dashboard.get_dashboard / get_month_view (own records only).
frappe.pages["ess-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Employee Self-Service"), single_column: true });
	wrapper.alt_ess = new AltEssDashboard(page);
};

frappe.pages["ess-dashboard"].on_page_show = function (wrapper) {
	wrapper.alt_ess && wrapper.alt_ess.load();
};

const ALT_ESS_API = "alantech_erp.employee_self_service.dashboard.";

const ALT_ESS_ICONS = {
	user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
	plus: '<path d="M12 5v14M5 12h14"/>',
	calcheck: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18M9 16l2 2 4-4"/>',
	calendar: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
	absent: '<path d="M18 6 6 18M6 6l12 12"/>',
	file: '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4M16 13H8M16 17H8"/>',
	hourglass: '<path d="M5 22h14M5 2h14M17 22v-4.17a2 2 0 0 0-.59-1.42L12 12l-4.41 4.41A2 2 0 0 0 7 17.83V22M7 2v4.17a2 2 0 0 0 .59 1.42L12 12l4.41-4.41A2 2 0 0 0 17 6.17V2"/>',
	umbrella: '<path d="M22 12a10.06 10.06 1 0 0-20 0Z"/><path d="M12 12v8a2 2 0 0 0 4 0M12 2v1"/>',
	chart: '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/>',
	bolt: '<path d="M4 14a1 1 0 0 1-.78-1.63l9.9-10.2a.5.5 0 0 1 .86.46l-1.92 6.02A1 1 0 0 0 13 10h7a1 1 0 0 1 .78 1.63l-9.9 10.2a.5.5 0 0 1-.86-.46l1.92-6.02A1 1 0 0 0 11 14z"/>',
	megaphone: '<path d="m3 11 18-5v12L3 14v-3z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/>',
	receipt: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M8 7h8M8 11h8M8 15h5"/>',
	upload: '<path d="M4 14.9A7 7 0 1 1 15.7 8h1.8a4.5 4.5 0 0 1 2.5 8.2M12 12v9M16 16l-4-4-4 4"/>',
	payslip: '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="2"/><path d="M6 12h.01M18 12h.01"/>',
	clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
	info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
	chevron: '<path d="m9 18 6-6-6-6"/>',
	left: '<path d="m15 18-6-6 6-6"/>',
	arrow: '<path d="M5 12h14M12 5l7 7-7 7"/>',
};

function alt_ess_svg(name, size = 20) {
	return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ALT_ESS_ICONS[name] || ""}</svg>`;
}

const alt_ess_esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
const alt_ess_date = (d) => (d ? moment(d).format("DD MMM YYYY") : "");
const alt_ess_num = (n) => {
	const v = flt(n, 1);
	return Number.isInteger(v) ? String(v) : v.toFixed(1);
};

class AltEssDashboard {
	constructor(page) {
		this.page = page;
		this.month = moment().format("YYYY-MM");
		$(page.wrapper).find(".page-head").addClass("hide");
		this.$root = $('<div class="aess"></div>').appendTo(page.main);
		this.bind();
	}

	bind() {
		const go = (fn) => (e) => {
			e.preventDefault();
			fn($(e.currentTarget));
		};
		this.$root.on("click", "[data-new]", go(($el) => frappe.new_doc($el.attr("data-new"))));
		this.$root.on("click", "[data-list]", go(($el) => {
			const filters = $el.attr("data-filters");
			frappe.set_route("List", $el.attr("data-list"), filters ? JSON.parse(filters) : undefined);
		}));
		this.$root.on("click", "[data-form]", go(($el) => frappe.set_route("Form", $el.attr("data-form"), $el.attr("data-name"))));
		this.$root.on("click", "[data-page]", go(($el) => frappe.set_route($el.attr("data-page"))));
		this.$root.on("click", "[data-act=punch]", go(() => this.punch()));
		this.$root.on("click", "[data-act=calendar]", go(() => this.$root.find(".aess-cal")[0]?.scrollIntoView({ behavior: "smooth" })));
		this.$root.on("change", ".aess-month", (e) => this.loadMonth(e.target.value));
		this.$root.on("click", "[data-month-step]", go(($el) => {
			this.loadMonth(moment(this.month + "-01").add(cint($el.attr("data-month-step")), "month").format("YYYY-MM"));
		}));
	}

	load() {
		if (!this.data) this.renderSkeleton(); // first visit only: later visits keep the page while it refreshes
		frappe.xcall(ALT_ESS_API + "get_dashboard").then((data) => {
			this.data = data || {};
			if (!this.data.employee) return this.renderEmpty();
			this.month = this.data.month_view.month;
			this.render();
			this.loadPunch();
		}).catch(() => {
			// no endless skeleton: say so instead (a page already drawn stays as it is)
			if (this.$root.find(".at-dskel").length) {
				this.$root.html(`<div class="aess-card aess-empty">${__("The dashboard could not be loaded. Refresh the page to try again.")}</div>`);
			}
		});
	}

	loadMonth(month) {
		frappe.xcall(ALT_ESS_API + "get_month_view", { month }).then((view) => {
			if (!view || !view.employee) return;
			this.month = view.month;
			this.data.month_view = view;
			this.$root.find(".aess-summary").replaceWith(this.summaryCard());
			this.$root.find(".aess-cal").replaceWith(this.calendarCard());
		});
	}

	// Skeleton loader while the first data loads: the page's own cards with grey placeholder
	// shapes inside (.at-skel / .at-dskel, alantech_branding styles/common/alantech_skeleton.css)
	renderSkeleton() {
		const bar = (cls, w) => `<span class="at-skel ${cls}" style="width:${w}"></span>`;
		const kpi = `<div class="aess-card aess-kpi at-dskel__kpi">
				<span class="at-skel at-dskel__icon"></span>
				<div class="at-dskel__kpi-body">${bar("at-skel--sm", "70%")}${bar("at-skel--title", "40%")}${bar("at-skel--sm", "55%")}</div>
			</div>`;
		const row = `<div class="at-dskel__row">
				<span class="at-skel at-skel--circle" style="width:28px;height:28px"></span>
				<span class="at-skel at-skel--text" style="flex-grow:2"></span><span class="at-skel at-skel--text"></span>
			</div>`;
		const panel = (body) => `<div class="aess-card aess-panel at-dskel__card">
				<div class="at-dskel__head"><span class="at-dskel__title">
					<span class="at-skel at-skel--circle" style="width:20px;height:20px"></span>${bar("at-skel--title", "50%")}
				</span>${bar("at-skel--pill", "84px")}</div>${body}
			</div>`;
		const rows = (n) => `<div class="at-dskel__rows">${row.repeat(n)}</div>`;
		const calendar = `<div class="at-dskel__calendar">${'<span class="at-skel at-skel--block"></span>'.repeat(35)}</div>`;
		const tiles = `<div class="at-dskel__tiles">${'<span class="at-skel at-skel--block"></span>'.repeat(4)}</div>`;
		this.$root.html(`
			<div class="at-dskel" role="status" aria-busy="true">
				<span class="at-skel-sr">${__("Loading dashboard…")}</span>
				<div class="aess-head" aria-hidden="true"><div style="flex:1">
					${bar("at-skel--sm", "160px")}<div style="height:10px"></div>
					${bar("at-skel--pill", "280px")}<div style="height:10px"></div>${bar("at-skel--text", "360px")}
				</div></div>
				<div class="aess-kpis" aria-hidden="true">${kpi.repeat(5)}</div>
				<div class="aess-grid" aria-hidden="true">
					<div class="aess-col">${panel(rows(3))}${panel(rows(4))}${panel(calendar)}</div>
					<div class="aess-col">${panel(tiles)}${panel(rows(4))}${panel(rows(3))}</div>
				</div>
			</div>`);
	}

	renderEmpty() {
		this.$root.html(`<div class="aess-head"><div><h1>${__("Employee Self-Service")}</h1></div></div>
			<div class="aess-card aess-empty">${__("No active Employee is linked to your user. Ask HR to link your user to your Employee record.")}</div>`);
	}

	render() {
		const d = this.data;
		this.$root.html(`
			<div class="aess-head">
				<div>
					<div class="aess-crumb"><a href="/desk">${__("Home")}</a><span>/</span>${__("Employee Self-Service")}</div>
					<h1>${__("Employee Self-Service")}</h1>
					<p>${__("Manage your attendance, leaves, documents and other HR services")}</p>
				</div>
				<div class="aess-head-actions">
					<button class="aess-btn" data-page="my-profile">${alt_ess_svg("user", 16)}${__("My Profile")}</button>
					<button class="aess-btn is-primary" data-new="Leave Application">${alt_ess_svg("plus", 16)}${__("Apply Leave")}</button>
				</div>
			</div>
			${this.kpis(d)}
			<div class="aess-grid">
				<div class="aess-col">${this.summaryCard()}${this.pendingCard(d)}${this.calendarCard()}${this.docsCard(d)}</div>
				<div class="aess-col">${this.actionsCard()}${this.leaveCard(d)}${this.holidaysCard(d)}${this.newsCard(d)}</div>
			</div>`);
	}

	/* ------------------------------------------------------------------ KPI row */
	kpis(d) {
		const a = d.attendance;
		const kpi = (tone, icon, label, value, sub, extra = "") => `
			<div class="aess-card aess-kpi">
				<span class="aess-ico is-${tone}">${alt_ess_svg(icon, 22)}</span>
				<div class="aess-kpi-body">
					<div class="aess-kpi-label">${label}</div>
					<div class="aess-kpi-value">${value}</div>
					<div class="aess-kpi-sub">${sub}</div>${extra}
				</div>
			</div>`;
		const parts = d.leave_balance.map((r) => `${alt_ess_esc(r.abbr)}: ${alt_ess_num(r.balance)}`).join(" | ");
		const pending = d.pending_leaves.length;
		return `<div class="aess-kpis">
			${kpi("blue", "user", __("Attendance (This Month)"), __("{0} / {1} Days", [alt_ess_num(a.present), a.working]),
				__("{0}% Present", [a.pct]), `<div class="aess-bar"><span style="width:${Math.min(a.pct, 100)}%"></span></div>`)}
			${kpi("green", "calcheck", __("Leave Balance"), __("{0} Days", [alt_ess_num(d.leave_total)]), parts ? `(${parts})` : __("No leave allocated"))}
			${kpi("red", "absent", __("Absent Days"), a.absent === 1 ? __("1 Day") : __("{0} Days", [a.absent]), __("(This Month)"))}
			${kpi("purple", "file", __("Documents Expiring"), d.documents_expiring.length === 1 ? __("1 Item") : __("{0} Items", [d.documents_expiring.length]), __("(Next 10 Days)"))}
			${kpi("sky", "hourglass", __("Pending Leave Requests"), pending === 1 ? __("1 Request") : __("{0} Requests", [pending]), __("(Awaiting Approval)"))}
		</div>`;
	}

	card(cls, icon, title, link, body) {
		return `<div class="aess-card aess-panel ${cls}">
			<div class="aess-panel-head"><h3>${alt_ess_svg(icon, 20)}${title}</h3>${link || ""}</div>
			${body}
		</div>`;
	}

	viewAll(label, attrs) {
		return `<a href="#" class="aess-link" ${attrs}>${label} ${alt_ess_svg("arrow", 14)}</a>`;
	}

	empty(text) {
		return `<div class="aess-none">${text}</div>`;
	}

	/* ------------------------------------------------------------------ left */
	leaveCard(d) {
		const rows = d.leave_balance
			.map((r) => {
				const pct = r.total ? Math.max(0, Math.min(100, (r.balance * 100) / r.total)) : 0;
				return `<div class="aess-leave">
					<div class="aess-leave-top"><span>${alt_ess_esc(r.leave_type)} (${alt_ess_esc(r.abbr)})</span>
						<b>${alt_ess_num(r.balance)} <small>/ ${alt_ess_num(r.total)} ${__("Days")}</small></b></div>
					<div class="aess-bar is-blue"><span style="width:${pct}%"></span></div>
				</div>`;
			})
			.join("");
		return this.card("", "umbrella", __("Leave Balance"), this.viewAll(__("View Details"), 'data-list="Leave Application"'),
			rows || this.empty(__("No leave allocated for this period.")));
	}

	docsCard(d) {
		const rows = d.documents_expiring
			.map((r) => `<tr data-form="Document" data-name="${alt_ess_esc(r.name)}" class="is-link">
				<td><span class="aess-cell-ico">${alt_ess_svg("calendar", 16)}</span>${alt_ess_esc(r.document_type || r.name)}</td>
				<td>${alt_ess_date(r.expiry_date)}</td>
				<td><span class="aess-pill ${r.days_left <= 7 ? "is-red" : "is-amber"}">${r.days_left === 1 ? __("1 Day") : __("{0} Days", [r.days_left])}</span></td>
			</tr>`)
			.join("");
		return this.card("", "file", `${__("Documents Expiring")} <small>${__("(Next 10 Days)")}</small>`,
			this.viewAll(__("View All"), 'data-list="Document"'),
			`<table class="aess-table"><thead><tr><th>${__("Document")}</th><th>${__("Expiry Date")}</th><th>${__("Days Left")}</th></tr></thead>
			<tbody>${rows || `<tr><td colspan="3">${this.empty(__("No documents expiring in the next 10 days."))}</td></tr>`}</tbody></table>`);
	}

	newsCard(d) {
		const rows = d.announcements
			.map((n, i) => `<a href="#" class="aess-news" data-form="Note" data-name="${alt_ess_esc(n.name)}">
				<span class="aess-ico is-${i % 2 ? "purple" : "blue"} is-sm">${alt_ess_svg(i % 2 ? "calendar" : "info", 18)}</span>
				<span class="aess-news-body">
					<span class="aess-news-top"><b>${alt_ess_esc(n.title)}</b><small>${alt_ess_date(n.date)}</small></span>
					<span class="aess-news-text">${alt_ess_esc(n.excerpt)}</span>
				</span>
				${n.is_new ? `<span class="aess-new">${__("New")}</span>` : ""}
			</a>`)
			.join("");
		return this.card("", "megaphone", __("Announcements"), this.viewAll(__("View All"), 'data-list="Note"'),
			rows || this.empty(__("No announcements yet.")));
	}

	/* ------------------------------------------------------------------ middle */
	monthOptions() {
		const out = [];
		for (let i = 0; i < 12; i++) {
			const m = moment().startOf("month").subtract(i, "month");
			const v = m.format("YYYY-MM");
			out.push(`<option value="${v}" ${v === this.month ? "selected" : ""}>${m.format("MMM YYYY")}</option>`);
		}
		if (!out.some((o) => o.includes(`"${this.month}"`))) {
			out.unshift(`<option value="${this.month}" selected>${moment(this.month + "-01").format("MMM YYYY")}</option>`);
		}
		return out.join("");
	}

	summaryCard() {
		const s = this.data.month_view.summary;
		const parts = [
			["green", __("Present"), s.present],
			["red", __("Absent"), s.absent],
			["grey", __("On Leave"), s.on_leave],
			["blue", __("Half Day"), s.half_day],
		];
		const total = s.total || 0;
		const C = 2 * Math.PI * 42;
		let offset = 0;
		const arcs = total
			? parts
					.filter((p) => p[2])
					.map(([tone, , n]) => {
						const len = (n / total) * C;
						const arc = `<circle class="is-${tone}" r="42" cx="60" cy="60" stroke-dasharray="${len} ${C - len}" stroke-dashoffset="${-offset}"/>`;
						offset += len;
						return arc;
					})
					.join("")
			: "";
		const legend = parts
			.map(([tone, label, n]) => `<li><i class="is-${tone}"></i><span>${label}</span><b>${n === 1 ? __("1 Day") : __("{0} Days", [n])}</b>
				<small>(${total ? Math.round((n * 100) / total) : 0}%)</small></li>`)
			.join("");
		return `<div class="aess-card aess-panel aess-summary">
			<div class="aess-panel-head"><h3>${alt_ess_svg("chart", 20)}${__("Attendance Summary")}</h3>
				<select class="aess-month">${this.monthOptions()}</select></div>
			<div class="aess-donut-wrap">
				<svg class="aess-donut" viewBox="0 0 120 120"><circle class="is-track" r="42" cx="60" cy="60"/>${arcs}</svg>
				<div class="aess-donut-mid"><b>${total}</b><span>${__("Days")}</span></div>
				<ul class="aess-legend">${legend}</ul>
			</div>
		</div>`;
	}

	pendingCard(d) {
		const rows = d.pending_leaves
			.map((r) => `<tr data-form="Leave Application" data-name="${alt_ess_esc(r.name)}" class="is-link">
				<td>${alt_ess_esc(r.leave_type)}</td><td>${alt_ess_date(r.from_date)}</td><td>${alt_ess_date(r.to_date)}</td>
				<td>${alt_ess_num(r.total_leave_days)}</td><td><span class="aess-pill is-amber">${__("Pending")}</span></td>
			</tr>`)
			.join("");
		return this.card("", "calendar", __("Pending Leave Applications"),
			this.viewAll(__("View All"), `data-list="Leave Application" data-filters='${JSON.stringify({ status: "Open" })}'`),
			`<table class="aess-table"><thead><tr><th>${__("Leave Type")}</th><th>${__("From")}</th><th>${__("To")}</th><th>${__("No. of Days")}</th><th>${__("Status")}</th></tr></thead>
			<tbody>${rows || `<tr><td colspan="5">${this.empty(__("No leave applications awaiting approval."))}</td></tr>`}</tbody></table>`);
	}

	calendarCard() {
		const view = this.data.month_view;
		const first = moment(view.month + "-01");
		const today = moment().format("YYYY-MM-DD");
		const cells = [];
		for (let i = 0; i < first.day(); i++) cells.push("<span></span>");
		for (let day = 1; day <= first.daysInMonth(); day++) {
			const key = first.clone().date(day).format("YYYY-MM-DD");
			const kinds = view.days[key] || [];
			const cls = [key === today ? "is-today" : "", ...kinds.map((k) => "is-" + k)].join(" ");
			cells.push(`<span class="${cls}" title="${alt_ess_esc(kinds.map((k) => __(frappe.utils.to_title_case(k.replace("_", " ")))).join(", "))}">${day}</span>`);
		}
		const names = moment.weekdaysShort().map((w) => `<b>${w}</b>`).join("");
		const events = view.events
			.map((e) => `<div class="aess-event is-${e.kind}">
				<div class="aess-event-date">${moment(e.date).format("DD MMM")}${e.kind === "today" ? ` (${__("Today")})` : ""}${
					e.to_date && e.to_date !== e.date ? ` – ${moment(e.to_date).format("DD MMM")}` : ""
				}</div>
				<div class="aess-event-title"><i></i>${alt_ess_esc(e.title)}</div>
			</div>`)
			.join("");
		return `<div class="aess-card aess-panel aess-cal">
			<div class="aess-panel-head"><h3>${alt_ess_svg("calendar", 20)}${__("My Calendar")}</h3>
				<div class="aess-cal-nav">
					<button class="aess-icon-btn" data-month-step="-1" aria-label="${__("Previous month")}">${alt_ess_svg("left", 16)}</button>
					<b>${first.format("MMM YYYY")}</b>
					<button class="aess-icon-btn" data-month-step="1" aria-label="${__("Next month")}">${alt_ess_svg("chevron", 16)}</button>
				</div>
			</div>
			<div class="aess-cal-body">
				<div class="aess-cal-grid">${names}${cells.join("")}</div>
				<div class="aess-events">${events || this.empty(__("Nothing planned this month."))}</div>
			</div>
		</div>`;
	}

	/* ------------------------------------------------------------------ right */
	actionsCard() {
		const row = (icon, label, attrs) => `<a href="#" class="aess-action" ${attrs}>
			<span class="aess-action-ico">${alt_ess_svg(icon, 18)}</span><span>${label}</span>${alt_ess_svg("chevron", 16)}</a>`;
		return this.card("aess-actions", "bolt", __("Quick Actions"), "", `<div class="aess-action-list">
			${row("calendar", __("Apply Leave"), 'data-new="Leave Application"')}
			${row("receipt", __("Submit Expense Claim"), 'data-new="Expense Claim"')}
			${row("user", __("Update My Profile"), 'data-page="my-profile"')}
			${row("upload", __("Upload Document"), 'data-new="Document"')}
			${row("payslip", __("View Payslip"), 'data-list="Salary Slip"')}
			${row("clock", `<span class="aess-punch-label">${__("Mark Attendance (Office)")}</span>`, 'data-act="punch"')}
		</div>`);
	}

	holidaysCard(d) {
		const rows = d.holidays
			.map((h) => `<tr><td>${alt_ess_date(h.date)} <small>(${moment(h.date).format("ddd")})</small></td><td>${alt_ess_esc(h.description)}</td></tr>`)
			.join("");
		return this.card("", "calendar", __("Upcoming Holidays"), this.viewAll(__("View Calendar"), 'data-act="calendar"'),
			`<table class="aess-table"><thead><tr><th>${__("Date")}</th><th>${__("Holiday")}</th></tr></thead>
			<tbody>${rows || `<tr><td colspan="2">${this.empty(__("No upcoming holidays on your holiday list."))}</td></tr>`}</tbody></table>`);
	}

	/* ------------------------------------------------------------------ check in / out */
	loadPunch() {
		frappe.xcall("alantech_erp.api.checkin_reminder.get_current_employee").then((emp) => {
			this.punchInfo = emp;
			if (!emp) return;
			this.$root.find(".aess-punch-label").text(emp.log_type === "OUT" ? __("Check Out (Office)") : __("Check In (Office)"));
		});
	}

	punch() {
		const emp = this.punchInfo;
		if (!emp) return frappe.msgprint(__("No active Employee is linked to your user."));
		const label = emp.log_type === "OUT" ? __("Check Out") : __("Check In");
		const now = frappe.datetime.now_datetime();
		frappe.confirm(__("{0} now ({1})?", [label, frappe.datetime.str_to_user(now)]), () =>
			frappe
				.xcall("frappe.client.insert", {
					doc: { doctype: "Employee Checkin", employee: emp.employee, log_type: emp.log_type, time: now },
				})
				.then(() => {
					frappe.show_alert({ message: emp.log_type === "OUT" ? __("Checked out") : __("Checked in"), indicator: "green" });
					this.load();
				})
		);
	}
}
