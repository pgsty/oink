/* Both pre-header boots can receive a keyboard click before main is parsed. */
window.OinkFocusRibbonMain = function (doc) {
  function focusMain() {
    doc.getElementById('td-main-content')?.focus({ preventScroll: true });
  }
  if (doc.getElementById('td-main-content')) {
    focusMain();
  } else if (doc.readyState === 'loading') {
    function cancel() { doc.removeEventListener('DOMContentLoaded', restore); }
    function restore() {
      doc.removeEventListener('focusin', cancel);
      if (doc.activeElement === doc.body) focusMain();
    }
    doc.addEventListener('focusin', cancel, { once: true });
    doc.addEventListener('DOMContentLoaded', restore, { once: true });
  }
};
