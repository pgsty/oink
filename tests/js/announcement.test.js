'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const sources = ['ribbon-focus', 'announcement'].map(name =>
  fs.readFileSync(path.join(__dirname, '../../assets/js', name + '.js'), 'utf8'));

function mount({
  id = 'v1.9',
  entries = new Map(),
  denyRead = false,
  denyWrite = false,
  frame = false,
  pane = false,
} = {}) {
  const doc = new EventTarget();
  const win = new EventTarget();
  const store = {
    getItem(k) { if (denyRead) throw Error('unreadable'); return entries.get(k) ?? null; },
    setItem(k, v) { if (denyWrite) throw Error('quota'); entries.set(k, v); },
  };
  let focused = 0;
  let ready = false;
  let onClick;
  const banner = {
    isConnected: true,
    hasAttribute: name => name === 'data-td-announcement' && id !== null,
    getAttribute: name => (name === 'data-td-announcement' ? id : null),
    setAttribute(name) { if (name === 'data-td-announcement-ready') ready = true; },
    remove() { this.isConnected = false; },
    addEventListener(type, handler) { if (type === 'click') onClick = handler; },
  };
  Object.assign(doc, {
    documentElement: { hasAttribute: name => name === 'data-td-compare-pane' && pane },
    currentScript: { parentElement: banner },
    getElementById: elId => (elId === 'td-main-content' ? { focus() { focused += 1; } } : null),
  });
  Object.assign(win, { document: doc, localStorage: store, top: frame ? {} : win });
  const context = vm.createContext({ window: win, Event });
  for (const source of sources) vm.runInContext(source, context);
  return {
    banner,
    ready: () => ready,
    entries,
    win,
    focused: () => focused,
    click(detail = 1, onButton = true) {
      const target = { closest: selector => onButton && selector === '[data-td-announcement-close]' };
      onClick({ target, detail });
    },
  };
}

test('unhides close control, persists dismissal by id, and manages keyboard focus', () => {
  const first = mount({ id: 'release-1.9' });
  assert.equal(first.banner.isConnected, true);
  assert.equal(first.ready(), true);
  assert.equal(first.entries.size, 0);

  first.click(1, false); // Following a link leaves the announcement available.
  assert.equal(first.banner.isConnected, true);
  assert.equal(first.entries.size, 0);
  first.click(1);
  assert.equal(first.banner.isConnected, false);
  assert.equal(first.entries.get('td-announcement:release-1.9'), '1');
  assert.equal(first.focused(), 0);

  // Subsequent visit with the same id removes the ribbon synchronously.
  const second = mount({ id: 'release-1.9', entries: first.entries });
  assert.equal(second.banner.isConnected, false);
  assert.equal(second.ready(), false);

  // A new announcement id remains visible and keyboard dismissal focuses main.
  const newer = mount({ id: 'release-2.0', entries: first.entries });
  assert.equal(newer.banner.isConnected, true);
  assert.equal(newer.ready(), true);
  newer.click(0);
  assert.equal(newer.banner.isConnected, false);
  assert.equal(newer.focused(), 1);
});

test('handles denied storage, frames, compare panes, and cross-tab/bfcache reconciliation', () => {
  for (const arg of [{ frame: true }, { pane: true }]) {
    const res = mount(arg);
    assert.equal(res.banner.isConnected, true);
    assert.equal(res.ready(), false);
  }

  const unreadable = mount({ denyRead: true, denyWrite: true });
  assert.equal(unreadable.banner.isConnected, true);
  assert.equal(unreadable.ready(), true);
  unreadable.click(1);
  assert.equal(unreadable.banner.isConnected, false);
  assert.equal(unreadable.entries.size, 0);

  for (const [type, init] of [
    ['pageshow', { persisted: true }],
    ['storage', { key: 'td-announcement:v1.9' }],
    ['storage', { key: null }],
  ]) {
    const open = mount({ id: 'v1.9' });
    open.entries.set('td-announcement:v1.9', '1');
    open.win.dispatchEvent(Object.assign(new Event(type), init));
    assert.equal(open.banner.isConnected, false, `${type} ${JSON.stringify(init)}`);
  }

  // Unrelated storage key leaves the ribbon open.
  const unrelated = mount({ id: 'v1.9' });
  unrelated.entries.set('td-announcement:v1.9', '1');
  unrelated.win.dispatchEvent(Object.assign(new Event('storage'), { key: 'td-announcement:other' }));
  assert.equal(unrelated.banner.isConnected, true);
});
