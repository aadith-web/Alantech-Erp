// Stacked popups: a popup opened from another one (Upload from an Attach field in a dialog, a
// Quick Entry, a grid row editor...) always opens above it, with its own overlay over the parent.
//
// Bootstrap 4 has no stacking: every .modal gets z-index 1050 and every backdrop 1040. The second
// backdrop sat *under* the parent dialog, so the parent stayed bright, and both dialogs shared one
// z-index, so the one later in the page (a dialog built earlier and shown again) covered the new one
// with its header, content and close button. Closing the child also removed "modal-open" from
// <body>, so the page behind the parent started to scroll.
//
// Here each modal shown while another is open gets a z-index above the highest open one, and its
// backdrop sits between the two. Nothing changes for a single popup (it keeps 1050 / 1040).
// Loaded through the desk bundle (scripts/build_desk_bundle.sh).
(function alt_modal_stack() {
  if (window.__alt_modal_stack) return;
  window.__alt_modal_stack = true;

  const BASE_MODAL = 1050; // Bootstrap's .modal; its backdrop is 1040 = BASE_MODAL - STEP / 2
  const STEP = 20;

  const open_modals = (except) =>
    [...document.querySelectorAll(".modal.show")].filter(
      (m) => m !== except && !m.classList.contains("modal-minimize") && getComputedStyle(m).display !== "none"
    );

  const z_of = (el) => parseInt(getComputedStyle(el).zIndex, 10) || 0;

  // the backdrop Bootstrap just added for this modal: the last one not yet claimed
  function claim_backdrop(modal, z) {
    const free = [...document.querySelectorAll(".modal-backdrop")].filter((b) => !b.dataset.altFor);
    const backdrop = free[free.length - 1];
    if (!backdrop) return;
    backdrop.dataset.altFor = modal.dataset.altStack;
    // a single popup keeps Bootstrap's own value (no inline style)
    backdrop.style.zIndex = z === BASE_MODAL ? "" : String(z - STEP / 2);
  }

  let counter = 0;
  $(document).on("show.bs.modal", ".modal", function (e) {
    if (e.target !== this) return; // a tooltip / collapse inside the dialog also fires show.*
    const modal = this;
    const others = open_modals(modal);
    const top = others.reduce((max, m) => Math.max(max, z_of(m)), 0);
    const z = others.length ? Math.max(BASE_MODAL, top + STEP) : BASE_MODAL;
    modal.dataset.altStack = String(++counter);
    modal.style.zIndex = others.length ? String(z) : "";
    // Bootstrap appends the backdrop right after this event, in the same task. A single popup's
    // backdrop is claimed too (at Bootstrap's 1040), so a later child never takes it for its own.
    setTimeout(() => claim_backdrop(modal, z), 0);
  });

  $(document).on("hidden.bs.modal", ".modal", function (e) {
    if (e.target !== this) return;
    this.style.zIndex = "";
    // a parent popup is still open: keep the page behind it frozen
    if (open_modals(this).length) document.body.classList.add("modal-open");
  });
})();
