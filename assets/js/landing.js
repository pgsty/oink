/**
 * landing.js — small, data-attribute-driven runtime for landing surfaces.
 * The bundle is included only when a renderer sets Page.Store.hasLanding.
 */
(function (factory) {
  'use strict';
  var api = factory();
  if (typeof window !== 'undefined') window.OinkLanding = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(function () {
  'use strict';

  function reducedMotion(win) {
    return !!(win && win.matchMedia && win.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function revealAll(elements) {
    elements.forEach(function (element) {
      element.removeAttribute('data-td-reveal-pending');
      element.classList.add('td-is-revealed');
      element.setAttribute('data-td-revealed', '');
    });
  }

  function initReveal(root, win) {
    var elements = Array.from(root.querySelectorAll('[data-td-reveal]'));
    if (!elements.length) return 0;
    if (reducedMotion(win) || !win || typeof win.IntersectionObserver !== 'function') {
      revealAll(elements);
      return elements.length;
    }
    var observer = new win.IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        revealAll([entry.target]);
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.08, rootMargin: '0px 0px -40px 0px' });
    elements.forEach(function (element) {
      // Static content stays visible until its observer is successfully wired.
      observer.observe(element);
      element.setAttribute('data-td-reveal-pending', '');
    });
    return elements.length;
  }

  function terminalCount(element) {
    var raw = element.getAttribute('data-td-count');
    var target = Number(raw);
    if (!Number.isFinite(target)) return false;
    var decimals = Number(element.getAttribute('data-td-count-decimals') || (String(raw).split('.')[1] || '').length);
    var prefix = element.getAttribute('data-td-count-prefix') || '';
    var suffix = element.getAttribute('data-td-count-suffix') || '';
    var display = element.getAttribute('data-td-count-display');
    element.textContent = display !== null ? display : prefix + target.toLocaleString(undefined, {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    }) + suffix;
    element.setAttribute('data-td-count-complete', '');
    return true;
  }

  function animateCount(element, win, duration) {
    var target = Number(element.getAttribute('data-td-count'));
    if (!Number.isFinite(target)) return false;
    var start = null;
    function frame(now) {
      if (start === null) start = now;
      var progress = Math.min((now - start) / duration, 1);
      var eased = 1 - Math.pow(1 - progress, 3);
      var raw = element.getAttribute('data-td-count');
      var decimals = Number(element.getAttribute('data-td-count-decimals') || (String(raw).split('.')[1] || '').length);
      var prefix = element.getAttribute('data-td-count-prefix') || '';
      var suffix = element.getAttribute('data-td-count-suffix') || '';
      element.textContent = prefix + (target * eased).toLocaleString(undefined, {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      }) + suffix;
      if (progress < 1) win.requestAnimationFrame(frame);
      else terminalCount(element);
    }
    win.requestAnimationFrame(frame);
    return true;
  }

  function initCounts(root, win) {
    var elements = Array.from(root.querySelectorAll('[data-td-count]'));
    if (!elements.length) return 0;
    if (reducedMotion(win) || !win || typeof win.IntersectionObserver !== 'function' || typeof win.requestAnimationFrame !== 'function') {
      elements.forEach(terminalCount);
      return elements.length;
    }
    var observer = new win.IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        animateCount(entry.target, win, Number(entry.target.getAttribute('data-td-count-duration')) || 1600);
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.5 });
    elements.forEach(function (element) { observer.observe(element); });
    return elements.length;
  }

  function writeClipboard(text, doc, nav) {
    var clipboard = typeof window === 'object' ? window.OinkClipboard : globalThis.OinkClipboard;
    return clipboard.writeText(text, doc, nav);
  }

  function flashCopied(button, win) {
    var previous = button.getAttribute('data-td-copy-initial-label');
    if (previous === null) {
      previous = button.getAttribute('aria-label') || button.getAttribute('title') || '';
      button.setAttribute('data-td-copy-initial-label', previous);
    }
    var copied = button.getAttribute('data-td-label-copied') || 'Copied';
    button.classList.add('td-is-copied');
    button.setAttribute('data-td-copy-state', 'success');
    button.setAttribute('aria-label', copied);
    var status = button.querySelector('[data-td-copy-status]');
    if (status) status.textContent = copied;
    if (button._tdCopyTimer) win.clearTimeout(button._tdCopyTimer);
    button._tdCopyTimer = win.setTimeout(function () {
      button._tdCopyTimer = 0;
      button.classList.remove('td-is-copied');
      button.removeAttribute('data-td-copy-state');
      if (previous) button.setAttribute('aria-label', previous);
      if (status) status.textContent = '';
    }, 1800);
  }

  function initCopy(root, win, doc, nav) {
    var buttons = Array.from(root.querySelectorAll('[data-td-copy-text]'));
    buttons.forEach(function (button) {
      if (button.hasAttribute('data-td-copy-ready')) return;
      button.setAttribute('data-td-copy-ready', '');
      button.addEventListener('click', function () {
        writeClipboard(button.getAttribute('data-td-copy-text') || '', doc, nav)
          .then(function () { flashCopied(button, win); })
          .catch(function () { button.setAttribute('data-td-copy-state', 'error'); });
      });
    });
    return buttons.length;
  }

  function resolvedTheme(doc) {
    return doc.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'dark' : 'light';
  }

  function syncThemeImages(root, doc) {
    var theme = resolvedTheme(doc);
    var images = Array.from(root.querySelectorAll('[data-td-theme-src-light][data-td-theme-src-dark]'));
    images.forEach(function (image) {
      var src = image.getAttribute(theme === 'dark' ? 'data-td-theme-src-dark' : 'data-td-theme-src-light');
      if (src && image.getAttribute('src') !== src) image.setAttribute('src', src);
    });
    return images.length;
  }

  function initThemeImages(root, win, doc) {
    var count = syncThemeImages(root, doc);
    if (!count) return 0;
    if (win && typeof win.MutationObserver === 'function') {
      var observer = new win.MutationObserver(function () { syncThemeImages(root, doc); });
      observer.observe(doc.documentElement, { attributes: true, attributeFilter: ['data-bs-theme'] });
    } else if (win && win.addEventListener) {
      win.addEventListener('td-theme-change', function () { syncThemeImages(root, doc); });
    }
    return count;
  }

  function initMobileMenu(root, win, doc) {
    var toggle = root.querySelector('[data-td-landing-menu-toggle]');
    var menu = root.querySelector('[data-td-landing-menu]');
    if (!toggle || !menu) return false;
    var header = root.querySelector('.td-site-header');
    var ribbons = root.querySelector('.td-ribbons');
    var ribbonObserver = ribbons && win && win.ResizeObserver ? new win.ResizeObserver(syncTop) : null;
    function syncTop() {
      if (!header || typeof header.getBoundingClientRect !== 'function' || !menu.style || typeof menu.style.setProperty !== 'function') return;
      var rect = header.getBoundingClientRect();
      if (rect && rect.height > 0) {
        menu.style.setProperty('--td-site-drawer-top', Math.max(0, Math.round(rect.bottom)) + 'px');
      }
    }
    function setOpen(open, restoreFocus) {
      var wasOpen = !menu.hidden;
      if (open) syncTop();
      menu.hidden = !open;
      menu.classList.toggle('td-is-open', open);
      toggle.classList.toggle('td-is-open', open);
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
      if (open && !wasOpen) {
        if (ribbonObserver) ribbonObserver.observe(ribbons);
        if (win && typeof win.addEventListener === 'function') {
          win.addEventListener('scroll', syncTop, { passive: true });
          win.addEventListener('resize', syncTop);
        }
        if (doc && typeof doc.addEventListener === 'function') {
          doc.addEventListener('click', syncTop);
        }
      } else if (!open && wasOpen) {
        if (ribbonObserver) ribbonObserver.disconnect();
        if (win && typeof win.removeEventListener === 'function') {
          win.removeEventListener('scroll', syncTop);
          win.removeEventListener('resize', syncTop);
        }
        if (doc && typeof doc.removeEventListener === 'function') {
          doc.removeEventListener('click', syncTop);
        }
        if (restoreFocus) toggle.focus();
      }
    }
    var coordinator = win && win.OinkSurfaceCoordinator;
    if (coordinator && typeof coordinator.register === 'function') {
      coordinator.register('mobile-menu', function (restoreFocus) { setOpen(false, restoreFocus === true); });
    }
    toggle.addEventListener('click', function () {
      var open = menu.hidden;
      if (open && coordinator && typeof coordinator.closeOthers === 'function') coordinator.closeOthers('mobile-menu');
      setOpen(open, false);
    });
    Array.from(menu.querySelectorAll('a, [data-td-landing-menu-dismiss]')).forEach(function (item) {
      item.addEventListener('click', function () { setOpen(false, false); });
    });
    doc.addEventListener('keydown', function (event) {
      if (event.key === 'Escape' && !event.defaultPrevented && !menu.hidden) setOpen(false, true);
    });
    if (win && typeof win.matchMedia === 'function') {
      var desktop = win.matchMedia('(min-width: 768px)');
      if (desktop && typeof desktop.addEventListener === 'function') {
        desktop.addEventListener('change', function (mq) {
          if (mq.matches && !menu.hidden) setOpen(false, false);
        });
      }
    }
    return true;
  }

  // Download channels: one tablist per product. A click or an arrow key
  // selects a channel; one that is not published yet cannot be selected.
  function initDownloadTabs(root, doc) {
    var sets = Array.from(root.querySelectorAll('[data-td-download-tabs]'));
    sets.forEach(function (set) {
      var list = set.querySelector(':scope > [role="tablist"]');
      if (!list || !list.hidden) return;
      var tabs = Array.from(list.children);
      var panels = Array.from(set.querySelectorAll(':scope > .tab-content > .tab-pane'));
      var enabled = tabs.filter(function (tab) { return !tab.disabled; });
      if (!enabled.length) return;
      var selected;
      panels.forEach(function (panel, index) {
        panel.setAttribute('role', 'tabpanel');
        panel.setAttribute('aria-labelledby', tabs[index].id);
        panel.tabIndex = 0;
      });
      function select(tab, focus) {
        if (tab === selected) return;
        tabs.forEach(function (item, index) {
          var active = item === tab;
          item.classList.toggle('active', active);
          item.setAttribute('aria-selected', active ? 'true' : 'false');
          item.setAttribute('tabindex', active ? '0' : '-1');
          panels[index].hidden = !active;
          panels[index].classList.toggle('active', active);
        });
        var previous = selected;
        selected = tab;
        if (focus) tab.focus();
        if (previous) panels[tabs.indexOf(tab)].dispatchEvent(new CustomEvent('td:tab-shown', { bubbles: true }));
      }
      enabled.forEach(function (tab, index) {
        tab.addEventListener('click', function () { select(tab, false); });
        tab.addEventListener('keydown', function (event) {
          var rtl = doc.defaultView.getComputedStyle(list).direction === 'rtl';
          var next = index;
          if (event.key === 'Home') next = 0;
          else if (event.key === 'End') next = enabled.length - 1;
          else if (event.key === (rtl ? 'ArrowLeft' : 'ArrowRight')) next = (index + 1) % enabled.length;
          else if (event.key === (rtl ? 'ArrowRight' : 'ArrowLeft')) next = (index - 1 + enabled.length) % enabled.length;
          else return;
          event.preventDefault();
          select(enabled[next], true);
        });
      });
      select(enabled[0], false);
      list.hidden = false;
    });
    return sets.length;
  }

  function init(root, win, doc, nav) {
    root = root || doc;
    return {
      reveal: initReveal(root, win),
      count: initCounts(root, win),
      copy: initCopy(root, win, doc, nav),
      themeImages: initThemeImages(root, win, doc),
      mobileMenu: initMobileMenu(root, win, doc),
      downloadTabs: initDownloadTabs(root, doc),
    };
  }

  if (typeof window !== 'undefined' && typeof document !== 'undefined') {
    var boot = function () { init(document, window, document, window.navigator); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
    else boot();
  }

  return {
    reducedMotion: reducedMotion,
    terminalCount: terminalCount,
    initReveal: initReveal,
    initCounts: initCounts,
    writeClipboard: writeClipboard,
    flashCopied: flashCopied,
    initCopy: initCopy,
    syncThemeImages: syncThemeImages,
    initThemeImages: initThemeImages,
    initMobileMenu: initMobileMenu,
    initDownloadTabs: initDownloadTabs,
    init: init,
  };
});
