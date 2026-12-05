// Hydrate the active path of a visible cached sidebar without fetching fragments.
(function () {
  'use strict';
  if (typeof window !== 'undefined' && window.OinkComparePane) return;

  // A link that leaves the site has no path here. The page's own address is
  // exempt: its canonical link names the configured base URL, and a preview
  // host, a LAN address or a mirror serves the page from another origin.
  function pathOf(url, own) {
    try {
      var parsed = new URL(url, window.location.href);
      if (!own && parsed.origin !== window.location.origin) return '';
      var path = parsed.pathname;
      return path.endsWith('/') ? path : path + '/';
    } catch (_) {
      return '';
    }
  }

  function init() {
    var menu = document.getElementById('td-sidebar-menu');
    if (!menu || !menu.hasAttribute('data-td-sidebar-hydrate-active')) return;

    var canonical = document.querySelector('link[rel="canonical"]');
    var current = pathOf(canonical ? canonical.href : window.location.href, true);
    var active = null;
    var ancestor = null;
    var ancestorLen = 0;

    menu.querySelectorAll('a[href]').forEach(function (link) {
      var raw = typeof link.getAttribute === 'function' ? (link.getAttribute('href') || '') : '';
      var path = '';
      if (raw.charAt(0) === '/' && raw.charAt(1) !== '/' && raw.indexOf('?') < 0 && raw.indexOf('#') < 0) {
        path = raw.charAt(raw.length - 1) === '/' ? raw : raw + '/';
      } else {
        path = pathOf(link.href);
      }
      if (path === current) active = link;
      if (path && current.startsWith(path) && path.length > ancestorLen) {
        ancestor = link;
        ancestorLen = path.length;
      }
    });

    var anchor = active || ancestor;
    if (active) {
      active.classList.add('active');
      active.setAttribute('aria-current', 'page');
      var row = active.closest('.td-shell-tree__row');
      if (row) row.classList.add('td-shell-active');
    }

    for (
      var item = anchor && anchor.closest('li');
      item;
      item = item.parentElement && item.parentElement.closest('li')
    ) {
      item.classList.add('td-active-path');
      item.classList.remove('td-shell-tree__item--hidden');
      var toggle = item.querySelector(
        ':scope > .td-shell-tree__row [data-td-shell-tree-toggle]',
      );
      if (toggle && window.OinkSidebar) {
        window.OinkSidebar.setExpanded(toggle.getAttribute('aria-controls'), true, {
          source: 'active-path',
        });
      }
    }

    // Resolve the marker-scoped transition suppression before restoring the
    // ordinary disclosure motion used after hydration.
    menu.getBoundingClientRect();
    menu.removeAttribute('data-td-sidebar-hydrate-active');
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
