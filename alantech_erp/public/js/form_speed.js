// Forms: less work for the browser on save, refresh and scroll. What is shown stays the same.
// 1. The help card of a field (the info icon beside its label, setup/crm_field_help.py). Frappe places every card
//    again on each scroll step, closed ones too, and a form has up to 200 of them. Here only an open card is placed.
// 2. Sections and columns. Each refresh of a form takes the classes of every section and column off and puts the same
//    ones back, and the browser then styles the whole form again, many times per save. Here only a change is written.
(() => {
	if (window.__alt_form_speed) return;
	window.__alt_form_speed = true;

	const Card = frappe.ui.Card?.prototype;
	if (Card?.make && Card.show && Card.hide) {
		const { make, show, hide } = Card;
		const listen = (popper, enabled) =>
			popper.setOptions((options) => ({
				...options,
				modifiers: [...(options.modifiers || []).filter((m) => m.name !== "eventListeners"), { name: "eventListeners", enabled }],
			}));
		const rest = (card) => {
			const { popper } = card;
			if (!popper?.setOptions || !popper.forceUpdate || card.__alt_place) return;
			card.__alt_place = popper.forceUpdate;
			popper.forceUpdate = () => {}; // popper.update() ends here
			listen(popper, false);
		};
		Card.make = function (...args) {
			const out = make.apply(this, args);
			if (!this.display) rest(this);
			return out;
		};
		Card.show = function (...args) {
			if (this.__alt_place) {
				this.popper.forceUpdate = this.__alt_place;
				this.__alt_place = null;
				listen(this.popper, true);
			}
			return show.apply(this, args);
		};
		Card.hide = function (...args) {
			if (this.display === false) return; // each click on the page closes every card, closed ones too
			const out = hide.apply(this, args);
			rest(this);
			return out;
		};
	}

	// Only while Frappe's own code is the one these were written for: after an update that changes it, Frappe's runs.
	// Compared without spaces: the built files are minified.
	const known = (fn, ...parts) => typeof fn === "function" && parts.every((part) => String(fn).replace(/\s/g, "").includes(part));
	const put = (el, name, on) => {
		if (el.classList.contains(name) !== on) el.classList.toggle(name, on);
	};

	const Layout = frappe.ui.form?.Layout?.prototype;
	if (known(Layout?.refresh_sections, "empty-sectionvisible-section", "form-page", "refresh_tabs")) {
		Layout.refresh_sections = function () {
			this.wrapper[0].querySelectorAll(".form-section:not(.hide-control)").forEach((section) => {
				const filled = !!section.querySelector(".frappe-control:not(.hide-control)");
				const { classList } = section.parentElement;
				put(section, "visible-section", filled);
				put(section, "empty-section", !filled && (classList.contains("tab-pane") || classList.contains("form-page")));
			});
			this.is_tabbed_layout() && this.refresh_tabs();
		};
	}

	const Column = frappe.ui.form?.Column?.prototype;
	if (known(Column?.resize_all_columns, "removeClass()", "col-sm-", "=20", "hide-control")) {
		const resize = Column.resize_all_columns;
		Column.resize_all_columns = function (...args) {
			const all = this.section.body.children(".form-column").toArray();
			const shown = all.filter((el) => !el.classList.contains("hide-control")).length || all.length;
			const size = `col-sm-${shown === 5 ? 20 : cint(12 / shown)}`;
			const same = all.every((el) => {
				const hidden = el.classList.contains("hide-control");
				return el.classList.contains(size) && el.classList.length === (hidden ? 3 : 2);
			});
			if (!same) return resize.apply(this, args);
		};
	}

	// 3. The placeholder of a dropdown: shown or hidden without asking the browser for the page's styles, for every
	//    dropdown of a form on every refresh.
	const Select = frappe.ui.form?.ControlSelect?.prototype;
	if (known(Select?.toggle_placeholder, "option:selected", '".placeholder").toggle(')) {
		Select.toggle_placeholder = function () {
			const chosen = !!this.$input[0]?.selectedOptions[0]?.text;
			this.$wrapper[0].querySelectorAll(".placeholder").forEach((el) => (el.style.display = chosen ? "none" : ""));
		};
	}
})();
