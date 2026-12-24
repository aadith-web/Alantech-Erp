// Recent Changes in the form's side panel: who changed which value, from what to what, and when, under
// "Last Edited By" / "Created By". "View all" opens the full list. Every form whose DocType tracks changes.
// Server: setup/change_log.py get_changes (only fields the user may see).
(() => {
	const API = "alantech_erp.setup.change_log.get_changes";
	const IN_PANEL = 4;
	const LINES_IN_PANEL = 3;
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));

	const value = (v) => (v ? `<b>${esc(v)}</b>` : `<i>${__("empty")}</i>`);
	const line = (l) =>
		l.text
			? `<div class="alt-chg__line">${l.label ? `<span>${esc(l.label)}</span> ` : ""}${esc(l.text)}</div>`
			: `<div class="alt-chg__line"><span>${esc(l.label)}</span> ${value(l.old)} <em>→</em> ${value(l.new)}</div>`;

	function entry(change, max) {
		const lines = max ? change.lines.slice(0, max) : change.lines;
		const more = change.lines.length - lines.length;
		return `<div class="alt-chg__item">
			<div class="alt-chg__by">${esc(change.by)}</div>
			<div class="alt-chg__when" title="${esc(frappe.datetime.str_to_user(change.when))}">${
				max ? esc(comment_when_text(change.when)) : esc(frappe.datetime.str_to_user(change.when))
			}${change.via ? ` · ${esc(change.via)}` : ""}</div>
			${lines.map(line).join("")}
			${more > 0 ? `<div class="alt-chg__line">${__("and {0} more", [more])}</div>` : ""}
		</div>`;
	}

	const comment_when_text = (when) => frappe.datetime.prettyDate(when);

	function view_all(frm) {
		const { doctype, docname } = frm;
		const dialog = new frappe.ui.Dialog({
			title: __("Changes of {0}", [frm.get_title ? frm.get_title() : docname]),
			fields: [{ fieldtype: "HTML", fieldname: "list" }],
		});
		const $box = $('<div class="alt-chg alt-chg--all"></div>').appendTo(dialog.fields_dict.list.$wrapper);
		const $more = $(`<button type="button" class="btn btn-default btn-sm">${__("Load More")}</button>`);
		const load = (start) => {
			$more.prop("disabled", true);
			frappe.xcall(API, { doctype, name: docname, start, limit: 30 }).then((r) => {
				$box.append(r.changes.map((c) => entry(c)).join(""));
				if (!$box.children().length) $box.html(`<div class="text-muted">${__("No changes yet")}</div>`);
				$more.detach().prop("disabled", false);
				if (r.next) $more.off("click").on("click", () => load(r.next)).insertAfter($box);
			});
		};
		load(0);
		dialog.show();
	}

	function show(frm) {
		const $side = frm.page?.sidebar;
		if (!$side?.length) return;
		$side.find(".alt-chg-section").remove();
		// nothing recorded: no request, no section
		if (frm.is_new() || !(frm.get_docinfo()?.versions || []).length) return;
		const { doctype, docname } = frm;
		frappe
			.xcall(API, { doctype, name: docname, start: 0, limit: IN_PANEL })
			.then((r) => {
				if (frm.docname !== docname || !r.changes.length) return; // another record meanwhile
				$side.find(".alt-chg-section").remove();
				const $section = $(`<li class="alt-chg-section alt-chg">
					<div class="alt-chg__head"><span>${__("Recent Changes")}</span>
						<button type="button" class="alt-chg__all">${__("View all")}</button></div>
					${r.changes.map((c) => entry(c, LINES_IN_PANEL)).join("")}</li>`);
				$section.find(".alt-chg__all").on("click", () => view_all(frm));
				const $after = $side.find(".created-by, .modified-by").last();
				if ($after.length) $section.insertAfter($after);
				else $section.appendTo($side.find(".form-sidebar").first().length ? $side.find(".form-sidebar").first() : $side);
			})
			.catch(() => {});
	}

	$(document).on("form-refresh", (e, frm) => frm && frm.doc && show(frm));
})();
