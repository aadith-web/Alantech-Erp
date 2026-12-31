// Form drawer, expanded to the whole screen (form_drawer.js): the sections stand one below the other, three fields
// per row as in the side panel, when that needs no scrolling (.alt-fs-stacked). If it does, they stand side by side in two columns. They go down the left column
// first, then the right one, split where the two are most even. A section with a table, rich text or HTML takes the
// whole width, and so does one that would have nothing beside it.
// This sets where each section stands (--alt-fs-*); public/css/alantech_desk.css ("Expanded") uses it from 1200px on.
(() => {
	const FULL = "alt-drawer-full";
	const WIDE = ["Table", "Text Editor", "Code", "HTML Editor", "Markdown Editor", "HTML", "Geolocation", "Signature"];
	const GAP = 10; // between the sections, as in the CSS

	const is_wide = (section) =>
		WIDE.some((type) =>
			[...section.querySelectorAll(`.frappe-control[data-fieldtype="${type}"]`)].some((el) => el.offsetHeight > 24)
		);
	const height = (section) => Math.ceil(section.getBoundingClientRect().height) + GAP;
	const total = (list) => list.reduce((sum, h) => sum + h, 0);

	// Do the sections fit one below the other? Decided when the form is expanded, its tab opened or the window
	// resized, and then kept: a "... is required." line does not turn the form around while it is being filled.
	const SETTLE = 1000; // a tab just opened may still be drawing its fields
	let decided = new WeakMap(); // pane -> { stacked, until }
	const fits_stacked = (pane, shown) => {
		const known = decided.get(pane);
		if (known && Date.now() > known.until) return known.stacked;
		const panel = pane.closest(".alt-drawer");
		pane.classList.add("alt-fs-stacked"); // as high as they are that way
		shown.forEach((el) => el.classList.remove("alt-fs-half"));
		const room = panel.clientHeight - (pane.getBoundingClientRect().top - panel.getBoundingClientRect().top + panel.scrollTop);
		const stacked = total(shown.map(height)) <= room; // with the gap under the last one
		decided.set(pane, { stacked, until: known ? known.until : Date.now() + SETTLE });
		return stacked;
	};

	const place = (pane) => {
		const shown = [...pane.children].filter((el) => el.offsetHeight > 0);
		if (!shown.length) return;
		const stacked = fits_stacked(pane, shown);
		pane.classList.toggle("alt-fs-stacked", stacked);
		pane.parentElement.classList.toggle("alt-fs-one-column", stacked); // the open tab decides for the banner above it
		let row = 1;
		const set = (el, column, span) => {
			el.classList.toggle("alt-fs-half", column !== "1 / -1");
			el.style.setProperty("--alt-fs-column", column);
			el.style.setProperty("--alt-fs-row", `${row} / span ${span}`);
		};
		let group = [];
		const flush = () => {
			if (group.length === 1) {
				group[0].classList.remove("alt-fs-half");
				const span = height(group[0]);
				set(group[0], "1 / -1", span);
				row += span;
			} else if (group.length) {
				group.forEach((el) => el.classList.add("alt-fs-half")); // measured at their half width
				const heights = group.map(height);
				let split = 1;
				let best = Infinity;
				for (let i = 1; i < group.length; i++) {
					const tallest = Math.max(total(heights.slice(0, i)), total(heights.slice(i)));
					if (tallest < best) [best, split] = [tallest, i];
				}
				const columns = [[], []];
				group.forEach((el, i) => columns[i < split ? 0 : 1].push([el, heights[i]]));
				const end = (column) => total(column.map(([, h]) => h));
				// the last section of a column that starts below the end of the other one has nothing beside it:
				// over the whole width, under both
				const below = [];
				for (const [column, other] of [[columns[1], columns[0]], [columns[0], columns[1]]]) {
					while (column.length > 1 && end(column.slice(0, -1)) >= end(other)) below.unshift(column.pop()[0]);
				}
				const start = row;
				columns.forEach((column, i) => {
					row = start;
					column.forEach(([el, h]) => {
						set(el, String(i + 1), h);
						row += h;
					});
				});
				row = start + Math.max(...columns.map(end));
				for (const el of below) {
					el.classList.remove("alt-fs-half");
					const span = height(el);
					set(el, "1 / -1", span);
					row += span;
				}
			}
			group = [];
		};
		for (const el of shown) {
			if (!stacked && el.classList.contains("form-section") && !is_wide(el)) {
				group.push(el);
				continue;
			}
			flush();
			group = [el];
			flush();
		}
		flush();
	};

	let queued = false;
	const layout = () => {
		if (queued) return;
		queued = true;
		requestAnimationFrame(() => {
			queued = false;
			if (!document.body.classList.contains(FULL)) return;
			document.querySelectorAll(".alt-drawer .at-gtd-pane:is(.active, .show, .form-page)").forEach(place);
		});
	};

	// a section, or its tab, shown, hidden, or higher than before
	const sizes = new ResizeObserver(layout);
	const update = () => {
		sizes.disconnect();
		decided = new WeakMap();
		if (!document.body.classList.contains(FULL)) return;
		document.querySelectorAll(".alt-drawer .at-gtd-pane > *").forEach((el) => sizes.observe(el));
		layout();
	};
	window.addEventListener("resize", () => {
		decided = new WeakMap();
		layout();
	});
	let full = false;
	new MutationObserver(() => {
		const now = document.body.classList.contains(FULL);
		if (now !== full) {
			full = now;
			update();
		}
	}).observe(document.body, { attributes: true, attributeFilter: ["class"] });
})();
