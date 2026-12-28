// Open Tasks and Open Events on the Activities tab (erpnext crm_activities):
//   - each item is a card: title (opens the details popup), date/time, assignee or category, Status row
//   - tasks also show a Priority row (ToDo priority)
//   - on a Lead: New Task and New Event sit in the heading of their own section, and the lists show once
//   - Status is Open, Due today or Overdue (from the date); Edit in the popup opens editable fields
// The core template is reused; only the open task and event cards change here. Saves go through
// frappe.client.save, so the user's permissions decide what can be edited.
(function () {
	if (!window.frappe || !frappe.render_template) return;

	const STYLE_ID = "alt-crm-task-details-style";
	const TASK_EDITABLE = ["description", "status", "priority", "date"];
	const EVENT_EDITABLE = ["subject", "event_category", "starts_on", "ends_on", "status", "description"];

	function add_style() {
		if (document.getElementById(STYLE_ID)) return;
		const style = document.createElement("style");
		style.id = STYLE_ID;
		style.textContent = `
			.alt-task-row { margin-top: 4px; }
			.alt-task-row .alt-task-label { display: inline-block; min-width: 70px; color: var(--text-muted); }
			.alt-task-status { display: inline-block; padding: 1px 8px; border-radius: 10px; font-size: 11px;
				font-weight: 600; background: var(--bg-blue); color: var(--blue-600, #2490ef); }
			.alt-task-status.due-today { background: var(--bg-orange); color: var(--orange-600, #f56b2a); }
			.alt-task-status.overdue { background: var(--bg-red); color: var(--red-600, #e24c4c); }
			.open-tasks .single-activity a, .open-events .single-activity a { cursor: pointer; }
			.alt-section-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
		`;
		document.head.appendChild(style);
	}

	// Status from the date; the open lists only hold items with status Open
	function item_status(date) {
		if (!date) return { label: __("Open"), cls: "" };
		const today = frappe.datetime.get_today();
		if (date < today) return { label: __("Overdue"), cls: "overdue" };
		if (date === today) return { label: __("Due today"), cls: "due-today" };
		return { label: __("Open"), cls: "" };
	}

	function plain_text(html) {
		return $("<div>").html(html || "").text().trim();
	}

	function event_when(e) {
		const s = e.starts_on;
		let txt = frappe.datetime.global_date_format(s) + " " + frappe.datetime.get_time(s);
		if (e.ends_on) {
			const same_day = e.ends_on.slice(0, 10) === s.slice(0, 10);
			txt += " - " + (same_day ? "" : frappe.datetime.global_date_format(e.ends_on) + " ") + frappe.datetime.get_time(e.ends_on);
		}
		return txt;
	}

	// Open task card: title, due date, assignee, then Status and Priority rows
	const TASK_CARDS = `{% for(var i=0, l=tasks.length; i<l; i++) { %}
		<div class="single-activity">
			<div class="flex justify-between mb-2">
				<div class="row label-area font-md ml-1">
					<span class="mr-2">
						<svg class="icon icon-sm">
							<use href="#icon-message-circle"></use>
						</svg>
					</span>
					<a href="/app/todo/{{ frappe.utils.escape_html(tasks[i].name) }}" title="{{ __('Open Task') }}">
						{{ tasks[i].alt_title }}
					</a>
				</div>
				<div class="checkbox">
					<input type="checkbox" class="completion-checkbox"
						name="{{ frappe.utils.escape_html(tasks[i].name) }}" title="{{ __('Mark As Closed') }}">
				</div>
			</div>
			<div class="ml-1">
				{% if(tasks[i].date) { %}
					<div class="text-muted">{%= frappe.datetime.global_date_format(tasks[i].date) %}</div>
				{% } %}
				{% if(tasks[i].allocated_to) { %}
					<div class="text-muted">{{ __("Allocated To:") }} {%= tasks[i].allocated_to %}</div>
				{% } %}
				<div class="alt-task-row">
					<span class="alt-task-label">{{ __("Status") }}</span>:
					<span class="alt-task-status {{ tasks[i].alt_cls }}">{{ tasks[i].alt_label }}</span>
				</div>
				<div class="alt-task-row">
					<span class="alt-task-label">{{ __("Priority") }}</span>: {{ tasks[i].priority || "" }}
				</div>
			</div>
		</div>
	{% } %}
	`;

	// Open event card: title, date and time, participants' category, then Status and Category rows
	const EVENT_CARDS = `{% for(var i=0, l=events.length; i<l; i++) { %}
		<div class="single-activity">
			<div class="flex justify-between mb-2">
				<div class="row label-area font-md ml-1">
					<span class="mr-2">
						<svg class="icon icon-sm">
							<use href="#icon-calendar"></use>
						</svg>
					</span>
					<a href="/app/event/{{ frappe.utils.escape_html(events[i].name) }}" title="{{ __('Open Event') }}">
						{{ events[i].alt_title }}
					</a>
				</div>
				<div class="checkbox">
					<input type="checkbox" class="completion-checkbox"
						name="{{ frappe.utils.escape_html(events[i].name) }}" title="{{ __('Mark As Closed') }}">
				</div>
			</div>
			<div class="ml-1">
				<div class="text-muted">{{ events[i].alt_when }}</div>
				<div class="alt-task-row">
					<span class="alt-task-label">{{ __("Status") }}</span>:
					<span class="alt-task-status {{ events[i].alt_cls }}">{{ events[i].alt_label }}</span>
				</div>
				<div class="alt-task-row">
					<span class="alt-task-label">{{ __("Category") }}</span>: {{ events[i].event_category || "" }}
				</div>
			</div>
		</div>
	{% } %}
	`;

	const original_render = frappe.render_template;
	let template_cache = null;
	let template_source = null;

	function activities_template() {
		const source = frappe.templates.crm_activities;
		if (source !== template_source) {
			template_source = source;
			// replace the open task and open event loops (up to their "none" branch) with the card markup
			template_cache = source
				.replace(/\{% if \(tasks\.length\) \{ %\}[\s\S]*?\{% \} else \{ %\}/, () => "{% if (tasks.length) { %}" + TASK_CARDS + "{% } else { %}")
				.replace(/\{% if \(events\.length\) \{ %\}[\s\S]*?\{% \} else \{ %\}/, () => "{% if (events.length) { %}" + EVENT_CARDS + "{% } else { %}");
		}
		return template_cache;
	}

	frappe.render_template = function (name, data) {
		if (name !== "crm_activities" || !frappe.templates.crm_activities) {
			return original_render.apply(this, arguments);
		}
		add_style();
		patch_composer();
		data = Object.assign({}, data || {});
		data.tasks = (data.tasks || []).map((t) => {
			const s = item_status(t.date);
			return Object.assign({}, t, { alt_title: plain_text(t.description), alt_label: s.label, alt_cls: s.cls });
		});
		data.events = (data.events || []).map((e) => {
			const s = item_status((e.starts_on || "").slice(0, 10));
			return Object.assign({}, e, {
				alt_title: plain_text(e.subject),
				alt_when: event_when(e),
				alt_label: s.label,
				alt_cls: s.cls,
			});
		});
		// own cache name: frappe caches compiled templates by name
		const html = frappe.render(activities_template(), data, "crm_activities_task_status");
		return rendering_lead ? buttons_in_sections(html) : html;
	};

	// New Task in the Open Tasks heading, New Event in the Open Events heading. The buttons keep their
	// classes: ERPNext binds the clicks by class after the markup is on the page.
	function buttons_in_sections(html) {
		const $root = $("<div>").html(html);
		[["tasks", "task"], ["events", "event"]].forEach(([section, button]) => {
			$root
				.find(`.open-${section} .open-section-head`)
				.first() // the next one is Completed Tasks / Past Events
				.addClass("alt-section-actions")
				.append($root.find(`.new-${button}-btn`).removeClass("mr-1"));
		});
		$root.find(".new-btn").remove();
		return $root.html();
	}

	// ERPNext empties the lists when the form refreshes but adds them when the server answers, so two
	// refreshes in a row (as after saving a new Lead) added them twice. On a Lead only the answer to the
	// last request is rendered, and only while that Lead is still the one on the form.
	let rendering_lead = false;
	let last_lead_request = null;

	function render_lead_once(callback, lead) {
		const request = (last_lead_request = {});
		return (r) => {
			if (request !== last_lead_request) return;
			if (window.cur_frm && cur_frm.doctype === "Lead" && cur_frm.docname !== lead) return;
			last_lead_request = null;
			rendering_lead = true;
			try {
				callback(r);
			} finally {
				rendering_lead = false;
			}
		};
	}

	// Priority is not in the activities list, so it is read from the ToDos before the list renders
	const original_call = frappe.call;
	frappe.call = function (opts) {
		if (opts && opts.method === "erpnext.crm.utils.get_open_activities" && opts.callback) {
			const { ref_doctype, ref_docname } = opts.args || {};
			const callback = ref_doctype === "Lead" ? render_lead_once(opts.callback, ref_docname) : opts.callback;
			opts = Object.assign({}, opts, {
				callback: (r) => {
					const msg = r && r.message;
					const names = msg ? [...(msg.tasks || []), ...(msg.tasks_history || [])].map((t) => t.name) : [];
					if (r.exc || !names.length) return callback(r);
					frappe.db
						.get_list("ToDo", { filters: { name: ["in", names] }, fields: ["name", "priority"], limit: 500 })
						.then((rows) => {
							const priority = {};
							rows.forEach((row) => (priority[row.name] = row.priority));
							msg.tasks = msg.tasks.map((t) => Object.assign({}, t, { priority: priority[t.name] }));
							msg.tasks_history = (msg.tasks_history || []).map((t) => Object.assign({}, t, { priority: priority[t.name] }));
							callback(r);
						})
						.catch(() => callback(r));
				},
			});
		}
		return original_call.apply(this, arguments);
	};

	// Generic details popup: fields are created editable with their values when editing (no toggling)
	// Full form in the sidebar the user is in (/desk/<sidebar>/<doctype>/<name>), like the Lead page URL
	function form_url(doctype_slug, name) {
		const parts = window.location.pathname.split("/");
		if (parts[1] === "desk" && parts[2]) {
			return `/desk/${parts[2]}/${doctype_slug}/${encodeURIComponent(name)}`;
		}
		return `/app/${doctype_slug}/${encodeURIComponent(name)}`;
	}

	function details_dialog(title, open_url, fields_for, editable, editing, on_save, on_edit, frm_refresh) {
		const d = new frappe.ui.Dialog({
			title: title,
			fields: fields_for(editing, editable),
			primary_action_label: editing ? __("Save") : __("Edit"),
			primary_action() {
				if (!editing) {
					d.hide();
					on_edit().show();
					return;
				}
				const values = d.get_values();
				if (!values) return;
				on_save(values).then(() => {
					frappe.show_alert({ message: __("Updated"), indicator: "green" });
					d.hide();
					if (frm_refresh) frm_refresh();
				});
			},
			secondary_action_label: __("Open Full Form"),
			secondary_action: () => window.open(open_url, "_blank"),
		});
		return d;
	}

	function task_fields(doc, editing, editable) {
		const ro = (f) => (editing && editable.includes(f) ? 0 : 1);
		return [
			{ fieldname: "description", label: __("Task"), fieldtype: "Text Editor", reqd: 1, default: doc.description, read_only: ro("description") },
			{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "Open\nClosed\nCancelled", default: doc.status, read_only: ro("status") },
			{ fieldname: "priority", label: __("Priority"), fieldtype: "Select", options: "Low\nMedium\nHigh", default: doc.priority, read_only: ro("priority") },
			{ fieldname: "date", label: __("Due Date"), fieldtype: "Date", default: doc.date, read_only: ro("date") },
			{ fieldname: "allocated_to", label: __("Allocated To"), fieldtype: "Link", options: "User", default: doc.allocated_to, read_only: 1,
				description: __("To change the assignee, use Assign on the form") },
			{ fieldname: "assigned_by", label: __("Assigned By"), fieldtype: "Data", default: doc.assigned_by, read_only: 1 },
			{ fieldname: "created", label: __("Created On"), fieldtype: "Datetime", default: doc.creation, read_only: 1 },
		];
	}

	function event_fields(doc, editing, editable) {
		const ro = (f) => (editing && editable.includes(f) ? 0 : 1);
		return [
			{ fieldname: "subject", label: __("Subject"), fieldtype: "Data", reqd: 1, default: doc.subject, read_only: ro("subject") },
			{ fieldname: "event_category", label: __("Category"), fieldtype: "Select", options: "Event\nMeeting\nCall\nSent/Received Email\nOther", default: doc.event_category, read_only: ro("event_category") },
			{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "Open\nCompleted\nClosed\nCancelled", default: doc.status, read_only: ro("status") },
			{ fieldname: "starts_on", label: __("Starts On"), fieldtype: "Datetime", default: doc.starts_on, read_only: ro("starts_on") },
			{ fieldname: "ends_on", label: __("Ends On"), fieldtype: "Datetime", default: doc.ends_on, read_only: ro("ends_on") },
			{ fieldname: "description", label: __("Description"), fieldtype: "Text Editor", default: doc.description, read_only: ro("description") },
		];
	}

	function save_doc(doctype, doc, values, keys) {
		const changes = {};
		keys.forEach((k) => (changes[k] = values[k]));
		return frappe.call({
			method: "frappe.client.save",
			args: { doc: Object.assign({}, doc, changes) },
			freeze: true,
		});
	}

	function open_task(name, frm_refresh) {
		frappe.db.get_doc("ToDo", name).then((doc) => {
			const build = (editing) =>
				details_dialog(
					__("Task {0}", [doc.name]),
					form_url("todo", doc.name),
					(ed, editable) => task_fields(doc, ed, editable),
					TASK_EDITABLE,
					editing,
					(values) => save_doc("ToDo", doc, values, TASK_EDITABLE),
					() => build(true),
					frm_refresh
				);
			const d = build(false);
			d.show();
		});
	}

	function open_event(name, frm_refresh) {
		frappe.db.get_doc("Event", name).then((doc) => {
			const build = (editing) =>
				details_dialog(
					__("Event {0}", [doc.name]),
					form_url("event", doc.name),
					(ed, editable) => event_fields(doc, ed, editable),
					EVENT_EDITABLE,
					editing,
					(values) => save_doc("Event", doc, values, EVENT_EDITABLE),
					() => build(true),
					frm_refresh
				);
			build(false).show();
		});
	}

	// New Event / New Task dialog (frappe InteractionComposer): Event gets Starts On and Ends On
	let composer_patched = false;
	function patch_composer() {
		const Composer = window.frappe && frappe.views && frappe.views.InteractionComposer;
		if (!Composer || composer_patched) return;
		composer_patched = true;
		const proto = Composer.prototype;
		const core_get_fields = proto.get_fields;
		const core_set_reqd_hidden = proto.set_reqd_hidden_fields;
		const core_create_interaction = proto.create_interaction;

		proto.get_fields = function () {
			const fields = core_get_fields.call(this);
			const at = fields.findIndex((f) => f.fieldname === "due_date");
			fields.splice(at + 1, 0, { label: __("Ends On"), fieldtype: "Datetime", fieldname: "ends_on" });
			return fields;
		};

		proto.set_reqd_hidden_fields = function (values) {
			core_set_reqd_hidden.call(this, values);
			const is_event = !!values && values.interaction_type === "Event";
			this.dialog.set_df_property("ends_on", "hidden", is_event ? 0 : 1);
			this.dialog.set_df_property("due_date", "label", is_event ? __("Starts On") : __("Date"));
		};

		// the core mapping has no entry for ends_on, so Events are created here with both dates
		proto.create_interaction = function (btn, form_values, selected_attachments) {
			if (form_values.interaction_type !== "Event") {
				return core_create_interaction.apply(this, arguments);
			}
			const me = this;
			me.dialog.hide();
			const doc = {
				doctype: "Event",
				subject: form_values.summary,
				description: form_values.description,
				event_category: form_values.category,
				starts_on: form_values.due_date,
				ends_on: form_values.ends_on || null,
				event_type: form_values.public == 1 ? "Public" : "Private",
				owner: frappe.session.user,
				event_participants: [
					{ reference_doctype: form_values.reference_doctype, reference_docname: form_values.reference_document },
				],
			};
			return frappe.call({
				method: "frappe.client.insert",
				args: { doc: doc },
				btn: btn,
				callback: function (r) {
					if (r.exc) {
						frappe.msgprint(__("There were errors while creating the document. Please try again."));
						return;
					}
					frappe.show_alert({ message: __("Event created successfully"), indicator: "green" });
					if (form_values.assigned_to) me.assign_document(r.message, form_values.assigned_to);
					if (selected_attachments) me.add_attachments(r.message, selected_attachments);
					if (cur_frm) cur_frm.reload_doc();
				},
			});
		};
	}

	// Task and event links in the open lists open the popup instead of their pages
	$(document).on("click", ".open-activities .open-tasks a[href^='/app/todo/']", function (e) {
		e.preventDefault();
		const name = decodeURIComponent($(this).attr("href").replace("/app/todo/", ""));
		open_task(name, () => window.cur_frm && cur_frm.refresh());
	});
	$(document).on("click", ".open-activities .open-events a[href^='/app/event/']", function (e) {
		e.preventDefault();
		const name = decodeURIComponent($(this).attr("href").replace("/app/event/", ""));
		open_event(name, () => window.cur_frm && cur_frm.refresh());
	});
	patch_composer();
	if (window.frappe && frappe.ready) frappe.ready(patch_composer);
})();
