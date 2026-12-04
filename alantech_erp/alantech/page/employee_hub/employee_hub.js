const EHUB_COLORS = {
	'Attendance': '#10b981', 'Leave': '#f59e0b', 'Shift': '#0ea5e9', 'Payroll': '#6366f1',
	'Benefit': '#14b8a6', 'Expense': '#f43f5e', 'Lifecycle': '#8b5cf6', 'Training': '#06b6d4',
	'Employee Exit': '#475569', 'Other': '#94a3b8',
};
const EHUB_PALETTE = ['#10b981', '#f59e0b', '#0ea5e9', '#6366f1', '#14b8a6', '#f43f5e', '#8b5cf6', '#06b6d4', '#475569', '#d97706'];
function ehub_color(domain) {
	if (domain === 'All') return '#0f172a';
	if (EHUB_COLORS[domain]) return EHUB_COLORS[domain];
	let h = 0;
	for (const ch of domain) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
	return EHUB_PALETTE[h % EHUB_PALETTE.length];
}
const EHUB_QUICK = [
	['Mark Attendance', 'Attendance', '#10b981'],
	['Leave Application', 'Leave Application', '#f59e0b'],
	['Salary Slip', 'Salary Slip', '#6366f1'],
	['Expense Claim', 'Expense Claim', '#f43f5e'],
	['Checkin Log', 'Employee Checkin', '#14b8a6'],
];
// match this list to the old form's "Create Assignments" menu
const EHUB_ASSIGN = ['Salary Structure Assignment', 'Shift Assignment', 'Leave Allocation', 'Leave Policy Assignment'];

frappe.pages['employee-hub'].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: 'Employee', single_column: true });
	wrapper.ehub = {
		page, data: null, emp: null, domain: 'All', q: '', only: false,
		$hub: $('<div class="ehub-hub"></div>').appendTo(page.main),
	};
	$(document).off('keydown.ehub').on('keydown.ehub', (ev) => {
		if (ev.key !== '/' || /input|textarea|select/i.test(ev.target.tagName) || ev.target.isContentEditable) return;
		const $s = wrapper.ehub.$hub.find('.ehub-search input');
		if ($s.is(':visible')) { ev.preventDefault(); $s.trigger('focus'); }
	});
	$(document).off('click.ehub').on('click.ehub', () => wrapper.ehub.$hub.find('.ehub-dd-menu').hide());
};

frappe.pages['employee-hub'].on_page_show = function (wrapper) {
	const e = wrapper.ehub, emp = frappe.get_route()[1];
	if (!emp) return;
	if (e.emp !== emp) { e.domain = 'All'; e.q = ''; e.only = false; }
	e.emp = emp;
	frappe.call({
		method: 'alantech_erp.api.employee_hub.get_employee_hub',
		args: { employee: emp },
	}).then(r => { e.data = r.message; ehub_render(wrapper); ehub_chrome(wrapper); });
};

function ehub_render(wrapper) {
	const e = wrapper.ehub, d = e.data, emp = d.employee, esc = frappe.utils.escape_html;
	const items = d.domains.flatMap(g => g.items);
	const linked = items.filter(i => i.count).length;
	const initials = (emp.employee_name || '?').split(' ').filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();
	const meta = [emp.designation, emp.department, emp.branch].filter(Boolean).map(x => `<span>${esc(x)}</span>`).join('')
		+ (emp.reports_to ? `<span>Reports to: <b>${esc(emp.reports_to_name || emp.reports_to)}</b></span>` : '');
	e.$hub.empty();

	// header card
	const $head = $(`
    <div class="ehub-card ehub-head">
      <div class="ehub-top">
        <div class="ehub-avatar">${esc(initials)}</div>
        <div class="ehub-id">
          <div class="ehub-name">${esc(emp.employee_name)}
            <span class="ehub-status ${emp.status === 'Active' ? '' : 'off'}">${esc(emp.status)}</span>
            <span class="ehub-code">${esc(emp.name)}</span></div>
          <div class="ehub-meta">${meta}</div>
        </div>
        <div class="ehub-actions">
          <button class="ehub-btn ehub-edit">Edit Profile</button>
          <div class="ehub-dd">
            <button class="ehub-btn ehub-dark ehub-dd-btn">+ Create Assignments &#9662;</button>
            <div class="ehub-dd-menu"></div>
          </div>
        </div>
      </div>
      <div class="ehub-quick-row">
        <div class="ehub-quick"><span class="ehub-label">1-CLICK QUICK CREATE:</span></div>
        <div class="ehub-stats">Linked Doctypes: <b>${linked}</b> / ${items.length}
          &nbsp; Total Records: <b>${d.total}</b></div>
      </div>
    </div>`).appendTo(e.$hub);

	$head.find('.ehub-edit').on('click', () => frappe.set_route('Form', 'Employee', e.emp));
	$head.find('.ehub-dd-btn').on('click', function (ev) { ev.stopPropagation(); $head.find('.ehub-dd-menu').toggle(); });
	EHUB_ASSIGN.forEach(dt => $(`<button>${esc(dt)}</button>`).appendTo($head.find('.ehub-dd-menu'))
		.on('click', () => frappe.new_doc(dt, { employee: e.emp })));
	EHUB_QUICK.forEach(([label, dt, c]) => $(`<button class="ehub-q" style="--c:${c}">+ ${esc(label)}</button>`)
		.appendTo($head.find('.ehub-quick')).on('click', () => frappe.new_doc(dt, { employee: e.emp })));

	// search, toggle, domain chips
	const $bar = $(`
    <div class="ehub-card ehub-bar">
      <div class="ehub-bar-top">
        <div class="ehub-search"><input class="form-control"
          placeholder="Search all ${items.length} doctypes (e.g. Attendance, Salary, Leave, Appraisal)..."><kbd>/</kbd></div>
        <div class="ehub-seg">
          <button data-only="0" class="${e.only ? '' : 'on'}">All Doctypes (${items.length})</button>
          <button data-only="1" class="${e.only ? 'on' : ''}">With Records Only</button>
        </div>
      </div>
      <div class="ehub-chips"></div>
    </div>`).appendTo(e.$hub);
	$bar.find('input').val(e.q).on('input', function () { e.q = this.value.trim().toLowerCase(); ehub_cards(wrapper); });
	$bar.find('.ehub-seg button').on('click', function () {
		e.only = $(this).data('only') === 1;
		$bar.find('.ehub-seg button').removeClass('on'); $(this).addClass('on');
		ehub_cards(wrapper);
	});
	[{ domain: 'All', label: `All Domains (${d.domains.length})`, count: 0 },
	...d.domains.map(g => ({ domain: g.domain, label: g.domain, count: g.count }))].forEach(t => {
		const c = ehub_color(t.domain);
		$(`<button class="ehub-chip ${e.domain === t.domain ? 'on' : ''} ${t.domain === 'All' ? 'all' : ''}"
        style="--c:${c || '#0f172a'}">${esc(t.label)}${t.count ? ` <span>${t.count}</span>` : ''}</button>`)
			.appendTo($bar.find('.ehub-chips'))
			.on('click', function () {
				e.domain = t.domain;
				$bar.find('.ehub-chip').removeClass('on'); $(this).addClass('on');
				ehub_cards(wrapper);
			});
	});

	e.$cards = $('<div class="ehub-cards"></div>').appendTo(e.$hub);
	ehub_cards(wrapper);
}

function ehub_cards(wrapper) {
	const e = wrapper.ehub, esc = frappe.utils.escape_html;
	e.$cards.empty();
	e.data.domains.filter(g => e.domain === 'All' || g.domain === e.domain).forEach(g => {
		const items = g.items.filter(i => i.doctype.toLowerCase().includes(e.q) && (!e.only || i.count));
		if (!items.length) return;
		const $c = $(`
      <div class="ehub-card ehub-dom" style="--c:${ehub_color(g.domain)}">
        <div class="ehub-dom-h">
          <span class="ehub-tile">${esc(g.domain[0])}</span>
          <div class="ehub-dom-t"><b>${esc(g.domain)}</b><small>${g.items.length} doctypes</small></div>
          <span class="ehub-rec ${g.count ? 'on' : ''}">${g.count} rec</span>
        </div></div>`).appendTo(e.$cards);
		const $rows = $('<div class="ehub-rows"></div>').appendTo($c);
		items.forEach(i => {
			const $r = $(`<div class="ehub-row ${i.count ? 'has' : ''}">
        <span class="ehub-dt">${esc(i.doctype)}</span>
        <span class="ehub-cnt">${i.count}</span>
        <button class="ehub-add" title="New ${esc(i.doctype)}">+</button></div>`).appendTo($rows);
			$r.on('click', () => frappe.set_route('List', i.doctype,
				i.names ? { name: ['in', i.names.join(',')] } : { [i.field]: e.emp }));
			$r.find('.ehub-add').on('click', (ev) => {
				ev.stopPropagation();
				frappe.new_doc(i.doctype, i.child ? {} : { [i.field]: e.emp });
			});
		});
	});
	if (!e.$cards.children().length) e.$cards.html('<div class="text-muted p-4">No doctypes match.</div>');
}

function ehub_chrome(wrapper) {
	const e = wrapper.ehub, emp = e.data.employee;
	window.__ehub_head = {
		title: 'Employee',
		status: emp.status,
		tone: emp.status === 'Active' ? 'green' : 'red',
		crumbs: [
			{ label: 'Home', href: '/desk' },
			{ label: 'HR Setup', href: '/desk/hr-setup' },
			{ label: 'Employee', href: '/desk/employee/view/List' },
			{ label: emp.employee_name },
		],
	};
	e.page.set_title('Employee');
}