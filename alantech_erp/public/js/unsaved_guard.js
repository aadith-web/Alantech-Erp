// No browser "Reload site? Changes you made may not be saved" dialog anywhere in the desk.
// * Why: Frappe's Form.dirty() adds a window beforeunload listener that only that same form's
//   refresh() removes, so after leaving a Not Saved form (closing a new-record drawer, a sidebar
//   link) every refresh of any page asked to confirm. Other desk pages (Print Format Builder) ask too.
// * Form.dirty() still marks the doc "Not Saved" (indicator, Save button); its listener is removed
//   at once.
// * Every beforeunload listener still runs (Customize Form keeps the last DocType in localStorage),
//   but none can cancel the unload: preventDefault and returnValue are made no-ops on the event.
(() => {
	const Form = window.frappe?.ui?.form?.Form;
	if (Form?.prototype?.dirty && !Form.prototype.__alt_unsaved_guard) {
		Form.prototype.__alt_unsaved_guard = true;
		const dirty = Form.prototype.dirty;
		Form.prototype.dirty = function (...args) {
			const out = dirty.apply(this, args);
			if (this.beforeUnloadListener) {
				removeEventListener("beforeunload", this.beforeUnloadListener, { capture: true });
			}
			return out;
		};
	}

	// Registered at desk load, before the listeners pages add later, so it runs first.
	addEventListener(
		"beforeunload",
		(event) => {
			try {
				Object.defineProperty(event, "preventDefault", { value: () => {}, configurable: true });
				Object.defineProperty(event, "returnValue", { get: () => "", set: () => {}, configurable: true });
			} catch (e) {
				// leave the event as it is
			}
			window.onbeforeunload = null;
		},
		{ capture: true }
	);
})();
