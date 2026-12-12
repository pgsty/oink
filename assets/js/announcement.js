/* Synchronous pre-header boot for dismissible top announcements. */
(function (win) {
  'use strict';
  const doc = win.document;
  if (win.top !== win || doc.documentElement.hasAttribute('data-td-compare-pane')) return;
  const script = doc.currentScript;
  const banner = script && script.parentElement;
  if (!banner || !banner.hasAttribute('data-td-announcement')) return;
  const id = banner.getAttribute('data-td-announcement');
  if (!id) return;
  const storageKey = 'td-announcement:' + id;

  function isDismissed() {
    try { return win.localStorage.getItem(storageKey) === '1'; }
    catch (_) { return false; }
  }

  if (isDismissed()) {
    banner.remove();
    return;
  }

  // The parser has not reached the contents yet. Delegate the future button.
  banner.setAttribute('data-td-announcement-ready', '');
  banner.addEventListener('click', function (event) {
    if (!event.target.closest('[data-td-announcement-close]')) return;
    try { win.localStorage.setItem(storageKey, '1'); } catch (_) { /* dismissal still applies to this visit */ }
    banner.remove();
    if (event.detail === 0) win.OinkFocusRibbonMain(doc);
  });

  function reconcile() {
    if (banner.isConnected && isDismissed()) banner.remove();
  }
  win.addEventListener('pageshow', function (event) { if (event.persisted) reconcile(); });
  win.addEventListener('storage', function (event) {
    if (event.key === null || event.key === storageKey) reconcile();
  });
})(window);
