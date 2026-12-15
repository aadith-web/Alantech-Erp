// Each message is shown once at the top of a form or dialog. Every banner (frm.set_intro,
// frm.dashboard.set_headline / set_headline_alert / add_comment, layout.show_message) is drawn by
// frappe.ui.form.Layout.show_message, which only ever appends: a refresh that runs twice, or two
// scripts with the same message, stacked the same block again. Here the new block replaces an
// earlier one with the same message. The new one is kept, not the old one, because callers bind
// their links and close handler to the block they just added. Different messages are not touched,
// and neither are the colours, the close button or clearing.
(() => {
	const proto = frappe.ui?.form?.Layout?.prototype;
	if (!proto || proto.__alt_unique_banners) return;
	proto.__alt_unique_banners = true;

	// What the user reads, whatever the markup around it (set_intro and set_headline wrap the text
	// differently) or the colour. Links, buttons and inputs count too: the same words with another
	// action are another message. A block without text (e.g. an image) is compared by its markup.
	function message_key(block) {
		const $content = $(block).clone();
		$content.find(".close-message").remove();
		const text = $content.text().replace(/\s+/g, " ").trim();
		if (!text) return $content.html();
		const actions = $content
			.find("a, button, input, select, textarea")
			.get()
			.map((el) => el.outerHTML);
		return JSON.stringify([text, actions]);
	}

	const show_message = proto.show_message;
	proto.show_message = function (...args) {
		const $block = show_message.apply(this, args);
		if (!$block?.length || !this.message) return $block;

		const key = message_key($block);
		this.message
			.children(".form-message")
			.not($block)
			.filter((i, el) => message_key(el) === key)
			.remove();
		return $block;
	};
})();
