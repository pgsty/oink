/* Shared by the synchronous suggestion and enhanced language controls. */
(function (win) {
  'use strict';
  const doc = win.document;
  if (win.OinkLanguagePreference || win.top !== win || doc.documentElement.hasAttribute('data-td-compare-pane')) return;

  const key = 'td-language-suggest';
  const lifetime = 365 * 24 * 60 * 60 * 1000;
  const pending = new Map();

  function tag(value) {
    if (typeof value !== 'string' || !/^[a-z]{2,8}(?:-[a-z0-9]{1,8})*$/i.test(value)) return '';
    try {
      const canonical = typeof Intl !== 'undefined' && Intl.getCanonicalLocales
        ? Intl.getCanonicalLocales(value)[0] : value;
      const base = canonical.toLowerCase().split(/-[a-z0-9]-/)[0];
      return base.split('-')[0] === 'und' ? '' : base;
    } catch (_) { return ''; }
  }

  function read(name) {
    if (pending.has(name)) return pending.get(name);
    return win.localStorage.getItem(name);
  }

  function write(name, value) {
    try {
      if (value === null) win.localStorage.removeItem(name);
      else win.localStorage.setItem(name, value);
      pending.delete(name);
    } catch (_) {
      // A readable store can still be full. Honor the click in this document.
      pending.set(name, value);
    }
  }

  function fresh(at) {
    const age = Date.now() - at;
    return Number.isFinite(at) && at > 0 && age >= 0 && age < lifetime;
  }

  function choice() {
    const raw = read(key);
    if (!raw) return '';
    try {
      const item = JSON.parse(raw);
      return item && fresh(item.at) ? tag(item.lang) : '';
    } catch (_) { return ''; }
  }

  function dismissalKey(lang) { return key + '.dismissed.' + lang; }
  function dismissed(lang) { return fresh(Number(read(dismissalKey(lang)))); }

  function choose(value) {
    const lang = tag(value);
    if (!lang) return;
    write(dismissalKey(lang), null);
    write(key, JSON.stringify({ lang, at: Date.now() }));
    doc.dispatchEvent(new Event('td:language-choice'));
  }

  function dismiss(lang) { write(dismissalKey(lang), String(Date.now())); }

  win.OinkLanguagePreference = { tag, choice, dismissed, choose, dismiss, key };
  doc.addEventListener('click', function (event) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.altKey || event.shiftKey) return;
    const control = event.target.closest && event.target.closest(
      '[data-td-language-action], .td-language-selector a[hreflang], button[data-td-language-current]'
    );
    if (control && !control.closest('.td-compare__menu')) choose(control.hreflang || control.lang);
  });

  function enableCurrentChoice() {
    for (const current of doc.querySelectorAll('.td-language-selector span.td-language-selector__item[aria-current="page"]')) {
      const button = doc.createElement('button');
      button.type = 'button';
      button.className = current.className;
      button.lang = current.lang;
      button.dir = current.dir;
      button.setAttribute('aria-current', 'page');
      button.setAttribute('data-td-language-current', '');
      button.textContent = current.textContent;
      current.replaceWith(button);
    }
  }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', enableCurrentChoice, { once: true });
  else enableCurrentChoice();
})(window);
