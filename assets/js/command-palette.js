/**
 * Command Palette: one dialog for local pages, quick links, and safe actions.
 * Bundled only when shell/search-enabled.html is true.
 */
(function (global) {
  'use strict';
  if (typeof window !== 'undefined' && window.OinkComparePane) return;

  var html = document.documentElement;
  // Typing this prefix, or pressing "\\" outside a field, restricts the
  // palette to commands. "/" opens the full search surface.
  var COMMAND_PREFIX = '>';
  // Site-owned classic bundles load this member independently.
  function isTypingElement(target) {
    if (target?.nodeType !== 1) return false;
    if (target.tagName === 'INPUT') {
      var type = target.type || target.getAttribute?.('type');
      return !/^(button|checkbox|color|file|hidden|image|radio|range|reset|submit)$/i.test(type);
    }
    if (target.tagName === 'TEXTAREA' || target.tagName === 'SELECT') return true;
    return typeof target.closest === 'function' && Boolean(target.closest('[contenteditable]:not([contenteditable="false"])'));
  }

  function isTypingTarget(event) {
    if (isTypingElement(event.target)) return true;
    var origin = event.composedPath?.()[0];
    return origin !== event.target && isTypingElement(origin);
  }

  var extensions = new Map();
  var extensionsChanged = function () {};
  var SAFE_ID = /^[a-zA-Z0-9][a-zA-Z0-9_-]*$/;

  function registerSearchTail(extension) {
    if (!extension || typeof extension.id !== 'string' || !SAFE_ID.test(extension.id) ||
        typeof extension.rows !== 'function' || typeof extension.activate !== 'function')
      throw new TypeError('Invalid search-tail extension');
    if (extensions.has(extension.id)) throw new Error('Duplicate search-tail extension: ' + extension.id);
    var entry = { id: extension.id, rows: extension.rows, activate: extension.activate };
    extensions.set(entry.id, entry);
    extensionsChanged();
    return function () {
      if (extensions.get(entry.id) !== entry) return;
      extensions.delete(entry.id);
      extensionsChanged(entry);
    };
  }

  function isRendered(element) {
    if (!element) return false;
    if (typeof element.closest === 'function' && element.closest('[hidden], [inert], [aria-hidden="true"]'))
      return false;
    if (global.getComputedStyle) {
      var style = global.getComputedStyle(element);
      if (style.display === 'none' || style.visibility === 'hidden') return false;
    }
    return element.getClientRects().length > 0;
  }

  function hasOpenDialog(except) {
    if (Array.prototype.some.call(document.querySelectorAll('dialog[open]'), function (dialog) {
      return !dialog.classList.contains('td-appearance__panel') || dialog.matches(':modal');
    })) return true;
    return Array.prototype.some.call(
      document.querySelectorAll('[role="dialog"]'),
      function (dialog) {
        if (except && (dialog === except || (typeof except.contains === 'function' && except.contains(dialog))))
          return false;
        return isRendered(dialog);
      },
    );
  }

  // Match bare "/" and "\\" across ASCII and CJK IME layouts without
  // overriding non-US Latin keys that reuse the physical Slash key (e.g.
  // German QWERTZ sends "-" on code "Slash").
  function paletteShortcut(event) {
    var key = event.key;
    var altGraph = event.getModifierState && event.getModifierState('AltGraph');
    // Option (sometimes with Shift) types a literal backslash on several Mac layouts.
    var optionBackslash = event.altKey && !event.ctrlKey && key === '\\' &&
      /Mac|iPhone|iPad|iPod/.test(navigator.platform || navigator.userAgent);
    if (event.metaKey || ((event.ctrlKey || event.altKey) && !altGraph && !optionBackslash)) return '';
    if ((event.shiftKey || altGraph) && !['/', '\\', '／', '＼'].includes(key)) return '';
    if (key === '/' || key === '\\') return key;
    if (key === '／') return '/';
    if (key === '＼') return '\\';
    if (key === '、' || key === 'Process' || key === 'Unidentified') {
      if (event.code === 'Slash') return '/';
      if (event.code === 'Backslash') return '\\';
      if (key === '、' && !event.code) return '\\';
    }
    return '';
  }

  var FOCUSABLE =
    'a[href], button:not([disabled]), input:not([disabled]), ' +
    'select:not([disabled]), textarea:not([disabled]), ' +
    '[tabindex]:not([tabindex="-1"])';

  function focusable(container) {
    return Array.prototype.filter.call(
      container.querySelectorAll(FOCUSABLE),
      function (el) {
        // A native radio group contributes its checked item to the Tab order.
        return (el.type !== 'radio' || el.checked) &&
          (el.offsetParent !== null || el === document.activeElement);
      },
    );
  }

  function tabTrap(container, isActive) {
    return function (event) {
      if (event.key !== 'Tab' || !isActive()) return;
      var items = focusable(container);
      if (!items.length) return;
      var first = items[0];
      var last = items[items.length - 1];
      var active = document.activeElement;
      if (event.shiftKey && (active === first || !container.contains(active))) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && (active === last || !container.contains(active))) {
        event.preventDefault();
        first.focus();
      }
    };
  }

  function initSearch(options) {
    options = options || {};
    var root = options.root || document.getElementById('td-shell-search');
    if (!root) return null;
    var input = root.querySelector('.td-shell-search__input');
    var list = root.querySelector('.td-shell-search__list');
    var panel = root.querySelector('.td-shell-search__panel');
    var status = root.querySelector('[data-td-shell-search-status]');
    var scopeRow = root.querySelector('[data-td-search-scope-row]');
    if (!input || !list || !panel || !status) return null;

    var registry = options.registry || global.OinkActions;
    var model = options.model || global.OinkPaletteModel;
    var searchApi = options.searchApi || global.OinkSearchEngine;
    if (!registry || !model || !searchApi) return null;

    var engine = null;
    var loading = false;
    var loadFailed = false;
    // A large index is split in two. The first file locates pages by title,
    // heading and keyword; the page text follows in a second file. Text up to
    // AUTOMATIC_BODY_BYTES loads by itself. Larger text waits for the reader,
    // as does any size when the browser asks to save data.
    var AUTOMATIC_BODY_BYTES = 8 * 1024 * 1024;
    var bodySrc = root.dataset.tdBodySrc || '';
    var bodyBytes = parseInt(root.dataset.tdBodyBytes, 10) || 0;
    var bodyState = bodySrc ? 'waiting' : 'none'; // then loading, loaded or failed
    var documents = null;
    var indexRequest = 0;
    var rows = [];
    var selected = 0;
    var hideTimer = 0;
    var choiceState = null;
    var composing = false;
    // When a composition ended (ms). Safari ends a composition before the
    // Escape keydown that dismissed its candidates, then reports that keydown
    // as keyCode 229 with isComposing false.
    var compositionEndedAt = -Infinity;
    var pendingKey = '';
    var pendingActivation = 0;
    var pendingExtension = null;
    var extensionRenderQueued = false;
    var queryFailed = false;
    var activationSerial = 0;
    var session = 0;
    var delayedClose = false;
    var logicalOpen = false;
    var maxResults = parseInt(root.dataset.tdMaxResults, 10);
    if (!Number.isFinite(maxResults) || maxResults < 1) maxResults = 10;
    var openers = document.querySelectorAll('[data-td-shell-search-open]');
    var lastOpener = null;
    var labels = {
      actions: root.dataset.tdTActions || 'Actions',
      commands: root.dataset.tdTCommands || 'Commands',
      pageActions: root.dataset.tdTPageActions || 'Page actions',
      preferences: root.dataset.tdTPreferences || 'Preferences',
      choose: root.dataset.tdTChoice || 'Choose an option',
      pages: root.dataset.tdTPages || 'Pages',
      quickLinks: root.dataset.tdTQuickLinks || 'Quick links',
    };

    function isOpen() {
      return logicalOpen;
    }

    function announce(text) {
      status.textContent = '';
      global.requestAnimationFrame(function () { status.textContent = text; });
    }

    function resultMessage(count) {
      return (root.dataset.tdTResults || '{count} results').replace(
        '{count}', String(count),
      );
    }

    function clearRows() {
      list.textContent = '';
      rows = [];
      selected = 0;
      input.removeAttribute('aria-activedescendant');
    }

    function syncBusy() {
      if (loading || pendingKey) list.setAttribute('aria-busy', 'true');
      else list.removeAttribute('aria-busy');
    }

    function clearPending(activation) {
      if (activation && activation !== pendingActivation) return;
      pendingKey = '';
      pendingActivation = 0;
      syncBusy();
    }

    function cancelExtension() {
      if (!pendingExtension) return;
      var previous = pendingExtension;
      pendingExtension = null;
      previous.controller.abort();
      clearPending(previous.activation);
    }

    extensionsChanged = function (removed) {
      if (removed && pendingExtension && pendingExtension.owner === removed) cancelExtension();
      if (!isOpen() || extensionRenderQueued) return;
      extensionRenderQueued = true;
      Promise.resolve().then(function () {
        extensionRenderQueued = false;
        if (isOpen()) render(input.value, false);
      });
    };

    function message(text) {
      clearRows();
      var el = document.createElement('div');
      el.className = 'td-shell-search__empty';
      el.textContent = text;
      list.appendChild(el);
      announce(text);
    }

    function ensureIndex() {
      if (engine || loading) return;
      loadFailed = false;
      loading = true;
      var request = ++indexRequest;
      syncBusy();
      fetch(root.dataset.tdIndexSrc)
        .then(function (response) {
          if (!response.ok) throw new Error('Search index unavailable');
          return response.json();
        })
        .then(function (data) {
          if (request !== indexRequest) return;
          engine = searchApi.create(data, maxResults);
          loading = false;
          syncBusy();
          if (bodyState !== 'none' && bodyState !== 'loaded') {
            documents = data;
            bodyState = 'waiting';
            var connection = global.navigator && global.navigator.connection;
            if (bodyBytes <= AUTOMATIC_BODY_BYTES && !(connection && connection.saveData)) loadBody();
          }
          if (isOpen()) render(input.value);
        })
        .catch(function () {
          if (request !== indexRequest) return;
          loading = false;
          loadFailed = true;
          syncBusy();
          if (isOpen() && normalQuery(input.value))
            render(input.value, false);
        });
    }

    // Render again once the page text changed the results, keeping the row
    // the reader had reached.
    function refresh() {
      var current = rows[selected] && rows[selected].id;
      render(input.value, false);
      for (var n = 0; current && n < rows.length; n += 1)
        if (rows[n].id === current) { select(n); break; }
    }

    function loadBody() {
      if (!documents || bodyState === 'loading') return;
      var pending = documents;
      bodyState = 'loading';
      fetch(bodySrc)
        .then(function (response) {
          if (!response.ok) throw new Error('Page text unavailable');
          return response.json();
        })
        .then(function (entries) {
          if (documents !== pending) return;
          var bodies = new Map(entries.map(function (entry) { return [entry.ref, entry.body]; }));
          pending.forEach(function (doc) {
            if (typeof bodies.get(doc.ref) === 'string') doc.body = bodies.get(doc.ref);
          });
          engine = searchApi.create(pending, maxResults);
          documents = null;
          bodyState = 'loaded';
          if (isOpen()) refresh();
        })
        .catch(function () {
          if (documents !== pending) return;
          // The row that asks for the page text returns, so the reader can retry.
          bodyState = 'failed';
          if (isOpen()) refresh();
        });
    }

    function bodyRow() {
      var megabytes = bodyBytes / 1048576;
      var digits = megabytes < 10 ? 1 : 0;
      var size = megabytes.toFixed(digits);
      try {
        size = new Intl.NumberFormat(html.lang || undefined, {
          minimumFractionDigits: digits, maximumFractionDigits: digits,
        }).format(megabytes);
      } catch (_) { /* an unknown language tag keeps the plain number */ }
      return { id: 'body:load', sourceId: 'body', type: 'body', available: true,
        icon: 'fa-solid fa-file-lines',
        title: (root.dataset.tdTBodyLoad || 'Search page text ({size})').replace('{size}', size + ' MB') };
    }

    // `seed` pre-fills the query. Passing the command prefix opens straight
    // into command mode; it is undefined when `open` is used as a listener.
    function open(event, seed) {
      cancelExtension();
      session += 1;
      var openSession = session;
      logicalOpen = true;
      composing = false;
      var eventOpener = event && event.currentTarget;
      function canRestoreFocus(candidate) {
        return candidate && candidate !== document &&
          typeof candidate.focus === 'function';
      }
      var opener = canRestoreFocus(eventOpener)
        ? eventOpener
        : document.activeElement;
      if (!canRestoreFocus(opener)) opener = null;
      if (
        opener && opener.closest &&
        opener.closest('#td-shell-sidebar') &&
        html.hasAttribute('data-td-shell-drawer')
      ) {
        var drawerOpeners = document.querySelectorAll('[data-td-shell-drawer-open]');
        opener = Array.prototype.find.call(drawerOpeners, function (candidate) {
          return candidate.offsetParent !== null;
        }) || drawerOpeners[0] || opener;
      }
      if (
        opener && opener.closest && opener.closest('[data-td-landing-menu]')
      ) {
        opener = document.querySelector('[data-td-landing-menu-toggle]') || opener;
      }
      lastOpener = opener;
      if (global.OinkSurfaceCoordinator)
        global.OinkSurfaceCoordinator.closeOthers('palette');
      global.clearTimeout(hideTimer);
      delayedClose = false;
      root.hidden = false;
      root.inert = false;
      html.setAttribute('data-td-shell-lock', '');
      openers.forEach(function (el) { el.setAttribute('aria-expanded', 'true'); });
      input.setAttribute('aria-expanded', 'true');
      global.requestAnimationFrame(function () {
        if (logicalOpen && openSession === session) root.classList.add('td-is-open');
      });
      choiceState = null;
      clearPending();
      input.focus();
      if (typeof seed === 'string') {
        input.value = seed;
        // Caret after the prefix rather than selecting it, so the next
        // keystroke continues the query instead of replacing the mode.
        try {
          input.setSelectionRange(seed.length, seed.length);
        } catch (e) {
          /* selection is unsupported on some input types */
        }
      } else {
        if (String(input.value || '').trim().charAt(0) === COMMAND_PREFIX) {
          input.value = '';
        }
        input.select();
      }
      render(input.value);
      // Empty and command-only modes are immediately useful and must not wait
      // for or trigger the local index request.
      if (normalQuery(input.value)) ensureIndex();
    }

    function close(restoreFocus, preservePending) {
      var wasOpen = isOpen();
      if (!wasOpen && delayedClose) return;
      delayedClose = true;
      session += 1;
      logicalOpen = false;
      composing = false;
      root.classList.remove('td-is-open');
      root.inert = true;
      html.removeAttribute('data-td-shell-lock');
      openers.forEach(function (el) { el.setAttribute('aria-expanded', 'false'); });
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      choiceState = null;
      if (!preservePending) {
        cancelExtension();
        clearPending();
      }
      var activeEl = document.activeElement;
      if (
        wasOpen &&
        restoreFocus !== false &&
        (root.contains(activeEl) || activeEl === document.body || !activeEl)
      ) {
        var focusTarget = lastOpener;
        // A desktop hover panel may have closed while search owned focus.
        if (focusTarget && !isRendered(focusTarget)) {
          focusTarget = Array.prototype.find.call(document.querySelectorAll(
            '.td-shell-float [data-td-shell-sidebar-toggle], [data-td-shell-drawer-open]',
          ), isRendered) || document.getElementById('td-main-content');
        }
        if (focusTarget && typeof focusTarget.focus === 'function') {
          if (global.OinkSurfaceCoordinator && global.OinkSurfaceCoordinator.restoreFocus)
            global.OinkSurfaceCoordinator.restoreFocus(focusTarget);
          else focusTarget.focus();
        }
      }
      var reducedMotion = global.matchMedia &&
        global.matchMedia('(prefers-reduced-motion: reduce)').matches;
      hideTimer = global.setTimeout(function () {
        root.hidden = true;
        delayedClose = false;
      }, reducedMotion ? 0 : 240);
    }
    if (global.OinkSurfaceCoordinator)
      global.OinkSurfaceCoordinator.register('palette', close);

    function normalQuery(value) {
      var query = String(value || '').trim();
      return query && query.charAt(0) !== COMMAND_PREFIX;
    }

    // A page row marks what the engine found, which may be an inflection or
    // a corrected spelling; every other row marks the query as typed.
    function highlight(text, query, marks) {
      text = String(text || '');
      query = String(query || '').trim();
      var fragment = document.createDocumentFragment();
      var needles = marks || (searchApi.terms ? searchApi.terms(query) : [query.toLowerCase()]);
      var merged = searchApi.matchRanges ? searchApi.matchRanges(text, needles) : [];
      var cursor = 0;
      merged.forEach(function (range) {
        fragment.appendChild(document.createTextNode(text.slice(cursor, range[0])));
        var mark = document.createElement('mark');
        mark.textContent = text.slice(range[0], range[1]);
        fragment.appendChild(mark);
        cursor = range[1];
      });
      fragment.appendChild(document.createTextNode(text.slice(cursor)));
      return fragment;
    }

    function select(index) {
      var options = Array.prototype.slice.call(
        list.querySelectorAll('[role="option"]'),
      );
      if (!options.length) {
        input.removeAttribute('aria-activedescendant');
        return;
      }
      selected = Math.max(0, Math.min(index, options.length - 1));
      options.forEach(function (row, n) {
        row.setAttribute('aria-selected', n === selected ? 'true' : 'false');
      });
      var row = options[selected];
      input.setAttribute('aria-activedescendant', row.id);
      row.scrollIntoView({ block: 'nearest' });
    }

    function pageGroups(results) {
      var order = registry.rootOrder ? registry.rootOrder() : [];
      return searchApi.group(results).map(function (group, sourceOrder) {
        return {
          key: group.key,
          label: group.label || labels.pages,
          rows: group.results.map(function (result) {
            return {
              id: 'page:' + result.doc.ref,
              sourceId: result.doc.ref,
              type: 'page',
              title: (result.doc.title || result.doc.ref) + (result.heading ? ' › ' + result.heading : ''),
              description: result.excerpt || result.doc.description || '',
              ref: result.ref || result.doc.ref,
              icon: result.doc.icon || 'fa-regular fa-file-lines',
              available: true,
              page: result,
            };
          }),
          sourceOrder: sourceOrder,
        };
      }).sort(function (a, b) {
        var aIndex = order.indexOf(a.key);
        var bIndex = order.indexOf(b.key);
        aIndex = aIndex < 0 ? Number.MAX_SAFE_INTEGER : aIndex;
        bIndex = bIndex < 0 ? Number.MAX_SAFE_INTEGER : bIndex;
        return aIndex - bIndex || model.lexical(a.label, b.label) ||
          a.sourceOrder - b.sourceOrder;
      });
    }

    function groupsFor(value) {
      queryFailed = false;
      if (choiceState)
        return model.choiceGroup(choiceState.action, choiceState.command, labels);
      var raw = String(value || '').trim();
      if (!raw) return model.emptyGroups(registry, labels);
      if (raw.charAt(0) === COMMAND_PREFIX)
        return model.commandGroups(registry, raw.slice(1).trim(), labels);

      var groups = [];
      if (engine) {
        var scope = root.querySelector('[data-td-search-scope]:checked');
        try { groups = pageGroups(engine.query(raw, { root: scope ? scope.value : '' })); } catch (_) { groups = []; queryFailed = true; }
      }
      var actions = model.actionRows(registry, raw);
      if (engine && !queryFailed && (bodyState === 'waiting' || bodyState === 'failed'))
        actions = actions.concat([bodyRow()]);
      if (actions.length)
        groups.push({ key: 'actions', label: labels.actions, rows: actions });
      return groups;
    }

    function appendSearchTail(groups, query) {
      var pageCount = groups.reduce(function (count, group) {
        return count + group.rows.filter(function (row) { return row.type === 'page'; }).length;
      }, 0);
      var context = Object.freeze({ query: query, locale: html.lang || 'en',
        phase: loadFailed || queryFailed ? 'error' : pageCount ? 'results' : 'empty',
        pageResultCount: pageCount });
      var tail = [];
      Array.from(extensions.values()).forEach(function (owner) {
        try {
          var descriptors = owner.rows(context);
          if (!Array.isArray(descriptors)) {
            if (descriptors && typeof descriptors.then === 'function')
              Promise.resolve(descriptors).catch(function () {});
            throw new TypeError('rows must return an array');
          }
          var seen = new Set();
          var accepted = descriptors.map(function (descriptor) {
            if (!descriptor || typeof descriptor !== 'object' ||
                typeof descriptor.id !== 'string' || !SAFE_ID.test(descriptor.id) || seen.has(descriptor.id) ||
                typeof descriptor.title !== 'string' || !descriptor.title.trim())
              throw new TypeError('Invalid search-tail row');
            seen.add(descriptor.id);
            ['description', 'icon', 'disabledReason'].forEach(function (key) {
              if (descriptor[key] !== undefined && typeof descriptor[key] !== 'string')
                throw new TypeError('Invalid search-tail field');
            });
            if (descriptor.available !== undefined && typeof descriptor.available !== 'boolean')
              throw new TypeError('Invalid availability');
            var copy = Object.freeze({ id: descriptor.id, title: descriptor.title,
              description: descriptor.description || '', icon: descriptor.icon || '',
              available: descriptor.available !== false, disabledReason: descriptor.disabledReason || '' });
            return Object.assign({}, copy, { id: 'extension:' + owner.id + ':' + copy.id,
              type: 'extension', owner: owner, descriptor: copy, context: context });
          });
          if (extensions.get(owner.id) === owner) tail = tail.concat(accepted);
        } catch (_) { /* One invalid provider cannot break native search. */ }
      });
      if (!tail.length) return false;
      var actions = groups.find(function (group) {
        return group.key === 'actions' && group.rows.every(function (row) { return row.type !== 'page'; });
      });
      if (actions) actions.rows = actions.rows.concat(tail);
      else groups.push({ key: 'actions', label: labels.actions, rows: tail });
      return true;
    }

    function appendIcon(container, icon) {
      if (!icon) return;
      var el = document.createElement('i');
      String(icon).split(/\s+/).filter(Boolean).forEach(function (token) {
        el.classList.add(token);
      });
      el.classList.add('td-shell-search__item-icon');
      el.setAttribute('aria-hidden', 'true');
      container.appendChild(el);
    }

    function renderGroups(groups, query) {
      clearRows();
      groups.forEach(function (group) {
        if (!group.rows || !group.rows.length) return;
        var section = document.createElement('div');
        section.className = 'td-shell-search__group';
        section.setAttribute('role', 'group');

        var heading = document.createElement('div');
        heading.className = 'td-shell-search__group-label';
        heading.id = 'td-shell-search-group-' + group.key;
        heading.textContent = group.label;
        section.setAttribute('aria-labelledby', heading.id);
        section.appendChild(heading);

        group.rows.forEach(function (rowData) {
          var index = rows.length;
          rows.push(rowData);
          var row = document.createElement('div');
          row.className = 'td-shell-search__item';
          row.id = 'td-shell-search-option-' + index;
          row.setAttribute('role', 'option');
          row.setAttribute('aria-selected', 'false');
          row.setAttribute('tabindex', '-1');
          row.dataset.paletteRow = String(index);
          if (!rowData.available) {
            row.classList.add('td-is-disabled');
            row.setAttribute('aria-disabled', 'true');
          }
          if (rowData.option && rowData.option.active)
            row.setAttribute('aria-current', 'true');

          appendIcon(row, rowData.icon);
          var meta = document.createElement('div');
          meta.className = 'td-shell-search__item-meta';
          var title = document.createElement('div');
          title.className = 'td-shell-search__item-title';
          var marks = rowData.page && rowData.page.marks;
          title.appendChild(highlight(rowData.title, query, marks));
          meta.appendChild(title);
          if (rowData.page && rowData.page.partial) {
            var coverage = document.createElement('div');
            coverage.className = 'td-shell-search__item-ref';
            coverage.textContent = (root.dataset.tdTPartial || 'Partial match: {matched}/{total} terms')
              .replace('{matched}', rowData.page.matched).replace('{total}', rowData.page.total);
            meta.appendChild(coverage);
          }
          var detail = rowData.disabledReason || rowData.description || rowData.ref;
          if (detail && detail !== rowData.title) {
            var description = document.createElement('div');
            description.id = row.id + '-description';
            description.className = rowData.type === 'page'
              ? 'td-shell-search__item-excerpt'
              : 'td-shell-search__item-ref';
            description.appendChild(highlight(detail, query, marks));
            meta.appendChild(description);
            if (!rowData.available)
              row.setAttribute('aria-describedby', description.id);
          }
          row.appendChild(meta);
          row.addEventListener('pointermove', function (event) {
            if ((!event.pointerType || event.pointerType === 'mouse') && selected !== index)
              select(index);
          });
          row.addEventListener('click', function () { activate(index); });
          section.appendChild(row);
        });
        list.appendChild(section);
      });
      if (rows.length) {
        select(0);
        var hasPartial = rows.some(function (row) { return row.page && row.page.partial; });
        announce(resultMessage(rows.length) + (hasPartial
          ? '. ' + (root.dataset.tdTPartialResults || 'No page matches every term; showing partial matches') : '') +
          (bodyState === 'loading' && normalQuery(input.value) && !choiceState
            ? '. ' + (root.dataset.tdTBodyLoading || 'Loading page text…') : ''));
      }
    }

    function render(value, retryIndex) {
      if (composing) return;
      if (retryIndex === undefined) retryIndex = true;
      var raw = String(value || '').trim();
      if (pendingExtension && pendingExtension.query !== raw) cancelExtension();
      var commandOnly = raw.charAt(0) === COMMAND_PREFIX;
      if (scopeRow) scopeRow.hidden = !!choiceState || commandOnly;
      var groups = groupsFor(value);
      var actionCount = groups.reduce(function (total, group) {
        return total + group.rows.length;
      }, 0);

      var indexFailed = (loadFailed && !retryIndex) || queryFailed;
      if (!raw || choiceState || commandOnly || engine || indexFailed) {
        if (raw && !choiceState && !commandOnly && extensions.size && appendSearchTail(groups, raw)) {
          var note = !actionCount
            ? (indexFailed
              ? (root.dataset.tdTIndexUnavailable || root.dataset.tdTEmpty || 'Page index unavailable')
              // Titles and headings found nothing; the page text may yet.
              : bodyState === 'loading'
                ? (root.dataset.tdTBodyLoading || 'Loading page text…')
                : (root.dataset.tdTEmpty || 'No results'))
            : indexFailed ? root.dataset.tdTIndexUnavailable : '';
          renderGroups(groups, raw);
          if (note) {
            var nativeMessage = document.createElement('div');
            nativeMessage.className = 'td-shell-search__empty';
            nativeMessage.textContent = note;
            list.insertBefore(nativeMessage, list.firstChild);
            announce(note + '. ' + resultMessage(rows.length));
          }
          return;
        }
        if (!actionCount) {
          message(indexFailed && !commandOnly
            ? (root.dataset.tdTIndexUnavailable || root.dataset.tdTEmpty || 'Page index unavailable')
            : commandOnly
              ? (root.dataset.tdTNoCommands || root.dataset.tdTEmpty || 'No results')
              // Titles and headings found nothing; the page text may yet.
              : raw && !choiceState && bodyState === 'loading'
                ? (root.dataset.tdTBodyLoading || 'Loading page text…')
                : (root.dataset.tdTEmpty || 'No results'));
        } else {
          renderGroups(groups, choiceState ? '' : (commandOnly ? raw.slice(1).trim() : raw));
          if (indexFailed)
            announce(root.dataset.tdTIndexUnavailable || resultMessage(rows.length));
        }
        return;
      }

      // Normal search can still offer matching actions while the index loads.
      if (actionCount) renderGroups(groups, raw);
      else message(root.dataset.tdTLoading || '…');
      ensureIndex();
    }

    function runRow(row) {
      if (row.type === 'extension') {
        if (extensions.get(row.owner.id) !== row.owner) throw new Error('Extension removed');
        var token = pendingExtension;
        return row.owner.activate(row.descriptor, Object.freeze(Object.assign({}, row.context, {
          signal: token.controller.signal,
          handoff: function () {
            if (pendingExtension !== token || token.controller.signal.aborted) return false;
            token.handedOff = true;
            close(false, true);
            return true;
          },
        })));
      }
      if (row.type === 'page' || row.type === 'quick') {
        var destination = row.ref || row.url;
        destination = registry.safeUrl ? registry.safeUrl(destination) : null;
        if (!destination)
          return Promise.reject(new Error(root.dataset.tdTActionFailed || 'Unsafe link'));
        if (row.target === 'blank') {
          global.open(destination, '_blank', 'noopener,noreferrer');
          return Promise.resolve();
        }
        global.location.assign(destination);
        return Promise.resolve();
      }
      if (row.type === 'choice') {
        return row.command
          ? registry.runCommand(row.command.id, { source: 'palette', value: row.option })
          : registry.run(row.action.id, { source: 'palette', value: row.option });
      }
      if (row.type === 'command')
        return registry.runCommand(row.sourceId, { source: 'palette' });
      return registry.run(row.sourceId, { source: 'palette' });
    }

    function activate(index) {
      var row = rows[index];
      if (!row) return;
      if (row.type === 'body') {
        loadBody();
        render(input.value, false);
        input.focus({ preventScroll: true });
        return;
      }
      if (pendingKey) return;
      if (!row.available) {
        announce(row.disabledReason || root.dataset.tdTActionFailed || 'Unavailable');
        return;
      }
      var targetChoice = row.type === 'action' && row.action && row.action.kind === 'choice'
        ? row.action
        : row.type === 'command' && row.command && row.command.action
          ? registry.get(row.command.action)
          : null;
      if (targetChoice && targetChoice.kind === 'choice') {
        choiceState = {
          action: targetChoice,
          command: row.type === 'command' ? row.command : null,
        };
        render(input.value);
        announce(root.dataset.tdTChoice || 'Choose an option');
        return;
      }
      var activationSession = session;
      var activation = ++activationSerial;
      pendingKey = row.id;
      pendingActivation = activation;
      var extensionActivation = row.type === 'extension' ? {
        owner: row.owner, query: row.context.query, activation: activation,
        controller: new AbortController(), handedOff: false,
      } : null;
      if (extensionActivation) pendingExtension = extensionActivation;
      syncBusy();
      var actionId = (row.action && row.action.id) ||
        (row.command && row.command.action) ||
        row.sourceId || '';
      // Print and browsing history need the palette closed and focus restored
      // before they open, so print drops the overlay and history records the
      // page element the reader actually came from.
      var closesBeforeRun = actionId === 'print' || actionId === 'browse_history';
      if (closesBeforeRun) close(true, true);
      var operation;
      try { operation = runRow(row); } catch (error) { operation = Promise.reject(error); }
      Promise.resolve(operation).then(function (result) {
        if (extensionActivation) {
          if (pendingExtension !== extensionActivation) return;
          pendingExtension = null;
          result = undefined;
        }
        clearPending(activation);
        if (extensionActivation && extensionActivation.handedOff) return;
        if (activationSession !== session && !closesBeforeRun) return;
        if (result && result.requiresChoice) {
          choiceState = { action: result.action, command: result.command || null };
          render(input.value);
          announce(root.dataset.tdTChoice || 'Choose an option');
          return;
        }
        var completedInPlace = result && (
          result.theme ||
          result.preset ||
          (result.action &&
            (result.action.id === 'copy_markdown' ||
              result.action.id === 'copy_link' ||
              result.action.id === 'copy_version_link'))
        );
        if (completedInPlace) {
          var restoreInput = root.contains(document.activeElement);
          choiceState = null;
          render(input.value);
          if (restoreInput) input.focus({ preventScroll: true });
          announce(row.title || (result.action && result.action.title) || labels.actions);
        } else if (!closesBeforeRun) {
          close(true);
        }
      }).catch(function (error) {
        if (extensionActivation) {
          if (pendingExtension !== extensionActivation) return;
          pendingExtension = null;
        }
        clearPending(activation);
        if (activationSession !== session) return;
        announce(
          (extensionActivation ? root.dataset.tdTActionFailed : error && error.message) ||
          row.disabledReason || root.dataset.tdTActionFailed || 'Action failed',
        );
      });
    }

    var debounce = 0;
    if (scopeRow) scopeRow.addEventListener('change', function () {
      // Explicit tab stops also expose native radios with macOS Tab preferences.
      scopeRow.querySelectorAll('[data-td-search-scope]').forEach(function (radio) {
        radio.tabIndex = radio.checked ? 0 : -1;
      });
      cancelExtension();
      global.clearTimeout(debounce);
      render(input.value);
    });
    input.addEventListener('compositionstart', function () {
      composing = true;
      global.clearTimeout(debounce);
    });
    input.addEventListener('compositionend', function () {
      composing = false;
      compositionEndedAt = Date.now();
      global.clearTimeout(debounce);
      choiceState = null;
      render(input.value);
    });
    input.addEventListener('compositioncancel', function () {
      composing = false;
    });
    input.addEventListener('blur', function () {
      composing = false;
    });
    input.addEventListener('input', function () {
      if (composing) return;
      choiceState = null;
      global.clearTimeout(debounce);
      debounce = global.setTimeout(function () { render(input.value); }, 80);
    });
    input.addEventListener('keydown', function (event) {
      if (event.isComposing || composing || event.keyCode === 229) return;
      if (event.key === 'ArrowDown') {
        event.preventDefault();
        if (rows.length) select(Math.min(selected + 1, rows.length - 1));
      } else if (event.key === 'ArrowUp') {
        event.preventDefault();
        if (rows.length) select(Math.max(selected - 1, 0));
      } else if (event.key === 'Home' && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        if (rows.length) select(0);
      } else if (event.key === 'End' && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        if (rows.length) select(rows.length - 1);
      } else if (event.key === 'Enter') {
        event.preventDefault();
        activate(selected);
      }
    });

    document.addEventListener('keydown', tabTrap(panel, isOpen), true);
    document.addEventListener('keydown', function (event) {
      if ((event.key === 'Escape' || event.code === 'Escape') && isOpen()) {
        // The input method owns an Escape that cancels a composition, either
        // during it or as Safari's trailing 229 keydown. A stale composing
        // flag never blocks Escape.
        if (event.isComposing || (event.keyCode === 229 && Date.now() - compositionEndedAt < 100)) return;
        event.preventDefault();
        if (typeof event.stopPropagation === 'function') event.stopPropagation();
        close();
        return;
      }
      if (event.isComposing || composing) return;
      var shortcut = !isOpen() && !isTypingTarget(event) ? paletteShortcut(event) : '';
      if (event.keyCode === 229 && !shortcut) return;
      if (!event.defaultPrevented && Boolean(event.metaKey) !== Boolean(event.ctrlKey) &&
          !event.shiftKey && !event.altKey && String(event.key).toLowerCase() === 'k') {
        if (!isOpen() && hasOpenDialog(root)) return;
        event.preventDefault();
        if (isOpen()) close();
        else open();
      } else if (
        shortcut &&
        !document.documentElement.hasAttribute('data-td-shortcuts-off') &&
        !event.defaultPrevented && !isOpen() && !hasOpenDialog(root)
      ) {
        // Slash and backslash are bare shortcuts, so they never steal a
        // character from a field. Slash is full search; backslash is commands.
        event.preventDefault();
        if (shortcut === '\\') open(event, COMMAND_PREFIX);
        else open(event);
      }
    });
    openers.forEach(function (el) { el.addEventListener('click', open); });
    root.querySelectorAll('[data-td-shell-search-close]').forEach(function (el) {
      el.addEventListener('click', function () { close(true); });
    });

    var apple = /Mac|iPhone|iPad|iPod/.test(
      navigator.platform || navigator.userAgent,
    );
    if (!apple) {
      document.querySelectorAll('[data-td-shell-meta-key]').forEach(function (el) {
        el.textContent = 'Ctrl';
      });
    }

    return Object.freeze({
      activate: activate,
      close: close,
      ensureIndex: ensureIndex,
      isOpen: isOpen,
      open: open,
      render: render,
      rows: function () { return rows.slice(); },
    });
  }

  // Let keyboard-nav.js reuse this instance without duplicating dialog logic.
  global.OinkCommandPalette = {
    init: initSearch,
    registerSearchTail: registerSearchTail,
    commandPrefix: COMMAND_PREFIX,
  };
  if (typeof module === 'object' && module.exports)
    module.exports = global.OinkCommandPalette;
  if (!global.__OINK_PALETTE_MANUAL_INIT__)
    global.OinkCommandPalette.instance = initSearch();
})(typeof window === 'object' ? window : globalThis);
