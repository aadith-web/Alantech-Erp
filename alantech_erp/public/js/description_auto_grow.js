// Text areas (Small Text, Text, Long Text) start one input high and grow with their text, on every form. The CSS does it
// (alantech_desk.css, "Text areas"); this sets the height in browsers without field-sizing.
(() => {
	const ControlText = frappe.ui?.form?.ControlText;
	if (!ControlText || ControlText.prototype.__alt_desc_grow) return;
	if (window.CSS?.supports?.("field-sizing", "content")) return;
	ControlText.prototype.__alt_desc_grow = true;

	const TYPES = ["Small Text", "Text", "Long Text"];

	const fit = (el) => {
		if (!el.offsetParent) return; // hidden tab or section: fitted when it shows
		el.style.overflow = "hidden"; // a scrollbar while measuring would wrap the text narrower
		el.style.setProperty("--alt-desc-fit", "0px"); // min-height keeps it one input high
		const border = el.offsetHeight - el.clientHeight;
		el.style.setProperty("--alt-desc-fit", `${el.scrollHeight + border}px`);
		el.style.overflow = "";
	};

	// shown, or its width changed: the lines wrap differently
	const widths = new WeakMap();
	const observer = new ResizeObserver((entries) =>
		entries.forEach(({ target }) => {
			if (widths.get(target) === target.offsetWidth) return;
			widths.set(target, target.offsetWidth);
			requestAnimationFrame(() => fit(target));
		})
	);

	const { make_input, set_formatted_input } = ControlText.prototype;

	ControlText.prototype.make_input = function (...args) {
		const out = make_input.apply(this, args);
		const el = this.$input?.get(0);
		if (el && !this.alt_desc_grow && TYPES.includes(this.df.fieldtype)) {
			this.alt_desc_grow = true;
			el.addEventListener("input", () => fit(el));
			observer.observe(el);
		}
		return out;
	};

	ControlText.prototype.set_formatted_input = function (...args) {
		const out = set_formatted_input.apply(this, args);
		if (this.alt_desc_grow) fit(this.$input.get(0));
		return out;
	};
})();
