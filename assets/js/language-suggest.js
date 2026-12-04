/* The parser runs this at the notice slot, before it reads the article. */
(function (win) {
  'use strict';
  const pref = win.OinkLanguagePreference;
  if (!pref) return;
  const doc = win.document;
  const script = doc.currentScript;
  const templates = Array.from(script.parentElement.querySelectorAll(':scope > template[data-td-language-suggest]'));

  function locale(raw) {
    const tag = pref.tag(raw);
    if (!tag) return null;
    let script = '';
    if (typeof Intl !== 'undefined' && Intl.Locale && Intl.Locale.prototype.maximize) {
      script = new Intl.Locale(tag).maximize().script || '';
    }
    return { tag, primary: tag.split('-')[0], script };
  }

  // Keep the current page first on ties, then preserve the site's language order.
  const available = [doc.documentElement.lang, ...templates.map(t => t.dataset.tdLanguageSuggest)]
    .map(locale);
  const current = available[0];
  if (!current) return;

  function match(preferences) {
    let weak = null;
    for (const raw of preferences) {
      const wanted = locale(raw);
      if (!wanted) continue;
      const same = available.filter(item => item && item.primary === wanted.primary);
      const exact = same.find(item => item.tag === wanted.tag);
      const strong = exact || (wanted.script && same.find(item => item.script === wanted.script));
      if (strong) return strong;
      if (!weak && same.length) weak = same[0];
    }
    return weak;
  }

  function target() {
    try {
      const nav = win.navigator;
      const languages = nav.languages && nav.languages.length ? nav.languages : [nav.language];
      const result = match([pref.choice(), ...languages]);
      if (result && result !== current && !pref.dismissed(result.tag)) return result;
    } catch (_) { /* A blocked storage getter suppresses the suggestion. */ }
    return null;
  }

  const selected = target();
  if (!selected) return;
  const template = templates[available.indexOf(selected) - 1];
  const notice = template.content.firstElementChild.cloneNode(true);
  notice.querySelector('[data-td-language-close]').addEventListener('click', function (event) {
    pref.dismiss(selected.tag);
    notice.remove();
    if (event.detail === 0) doc.getElementById('td-main-content')?.focus({ preventScroll: true });
  });
  script.before(notice);

  // Restored pages bypass HTML parsing. Remove stale UI without adding a new
  // notice to an article that the reader has already started reading.
  function reconcile() {
    if (notice.isConnected && target() !== selected) notice.remove();
  }
  doc.addEventListener('td:language-choice', reconcile);
  win.addEventListener('pageshow', event => { if (event.persisted) reconcile(); });
  win.addEventListener('storage', event => {
    if (event.key === null || event.key === pref.key || event.key.startsWith(pref.key + '.dismissed.')) reconcile();
  });
})(window);
