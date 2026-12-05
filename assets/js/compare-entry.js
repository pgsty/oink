// The reader and its two documents are loaded only after an explicit action.
(function () {
  'use strict';
  if (window.OinkComparePane || !window.HTMLDialogElement) return;
  const node = document.getElementById('td-compare-config');
  if (!node) return;
  let config;
  try { config = JSON.parse(node.textContent); } catch (_) { return; }
  const buttons = [...document.querySelectorAll('[data-td-compare-open]')];
  const status = document.querySelector('[data-td-compare-error]');
  let pending;
  let stylesheet;
  function loadStylesheet() {
    const slot = document.querySelector('template[data-td-compare-style]');
    if (!slot) return; // Custom shells may supply the public compare bundle themselves.
    if (!stylesheet) stylesheet = new Promise((resolve, reject) => {
      const sheet = slot.content.firstElementChild.cloneNode(false);
      sheet.onload = resolve;
      sheet.onerror = () => { sheet.remove(); stylesheet = null; reject(new Error(config.labels.error)); };
      slot.before(sheet);
    });
    return stylesheet;
  }
  let opening;
  let pendingResumeToken = null;
  function open(trigger, options) {
    if (opening) return opening;
    if (status) status.textContent = '';
    if (!pending) pending = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = config.src;
      if (config.integrity) { script.integrity = config.integrity; script.crossOrigin = 'anonymous'; }
      script.onload = () => resolve();
      script.onerror = () => { script.remove(); pending = null; reject(new Error(config.labels.error)); };
      document.head.appendChild(script);
    });
    buttons.forEach(button => { button.setAttribute('aria-disabled', 'true'); button.setAttribute('aria-busy', 'true'); });
    opening = Promise.all([pending, loadStylesheet()]).then(() => {
      // A reload can start loading the reader before the user presses Back.
      // Do not turn that completed traversal into a new reader history entry.
      if (options?.resumeToken && history.state?.oinkCompareReader !== options.resumeToken) return;
      return window.OinkCompare.open(config, trigger || buttons[0], options);
    })
      .catch(error => { if (status) status.textContent = config.labels.error; throw error; })
      .finally(() => {
        opening = null;
        buttons.forEach(button => { button.removeAttribute('aria-disabled'); button.removeAttribute('aria-busy'); });
      });
    return opening;
  }
  // A reload or a back/forward restore can land on the reader's own history
  // entry. Reopen the reader there, so Back closes it instead of doing nothing.
  function resume() {
    const token = history.state?.oinkCompareReader;
    if (!token || window.OinkCompare?.isOpen()) {
      if (!token) pendingResumeToken = null;
      return;
    }
    if (pendingResumeToken === token) return;
    pendingResumeToken = token;
    open(buttons[0], { resumeToken: token })
      .catch(() => {})
      .finally(() => {
        if (pendingResumeToken === token) pendingResumeToken = null;
      });
  }
  buttons.forEach(button => {
    button.hidden = false;
    button.addEventListener('click', () => { open(button).catch(() => {}); });
  });
  if (config.axes ? config.axes.translation : true) {
    window.OinkActions?.registerExecutor('compare_translations', () => open(buttons[0], { axis: 'translation' }));
  }
  if (config.axes?.version) {
    window.OinkActions?.registerExecutor('compare_versions', () => open(buttons[0], { axis: 'version' }));
  }
  window.OinkCompareEntry = {
    open: (axis, trigger) => open(trigger || buttons[0], axis ? { axis } : undefined),
  };
  // Forward traversal can restore the reader's history entry after the
  // reader itself was closed by Back. Reuse that entry without pushing one.
  window.addEventListener('popstate', () => {
    // Let the reader finish closing or processing a queued user action first.
    window.setTimeout(resume, 0);
  });
  window.addEventListener('pageshow', event => { if (event.persisted) resume(); });
  resume();
})();
