'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const scripts = ['language-preference', 'ribbon-focus', 'language-suggest'].map(name =>
  fs.readFileSync(path.join(__dirname, '../../assets/js', name + '.js'), 'utf8'));
const key = 'td-language-suggest';

function visit({ page = 'en', peers = ['zh-CN'], languages = ['zh-CN'], language, intl = Intl,
  entries = new Map(), denyRead = false, denyWrite = false, frame = false, pane = false } = {}) {
  const doc = new EventTarget();
  const win = new EventTarget();
  const store = {
    getItem(k) { if (denyRead) throw Error('unreadable'); return entries.get(k) ?? null; },
    setItem(k, v) { if (denyWrite) throw Error('quota'); entries.set(k, v); },
    removeItem(k) { if (denyWrite) throw Error('quota'); entries.delete(k); },
  };
  const state = { visible: null };
  const close = new EventTarget();
  const templates = peers.map(tag => ({
    dataset: { tdLanguageSuggest: tag },
    content: { firstElementChild: { cloneNode: () => ({
      tag, isConnected: true, querySelector: () => close,
      remove() { this.isConnected = false; state.visible = null; },
    }) } },
  }));
  Object.assign(doc, {
    readyState: 'loading', documentElement: { lang: page, hasAttribute: () => pane },
    currentScript: { parentElement: { querySelectorAll: () => templates }, before: el => { state.visible = el.tag; } },
    getElementById: () => null,
  });
  Object.assign(win, { document: doc, localStorage: store, navigator: { languages, language }, top: frame ? {} : win });
  const context = vm.createContext({ window: win, Intl: intl, Event });
  for (const source of scripts) vm.runInContext(source, context);
  return { state, entries, pref: win.OinkLanguagePreference, close: () => close.dispatchEvent(new Event('click')), win };
}

test('prefers exact and same-script translations before any cross-script fallback', () => {
  const cases = [
    ['en', ['zh-CN'], ['zh-CN', 'zh', 'en'], 'zh-CN'],
    ['en', ['zh-CN'], ['en-US', 'zh-CN'], null],
    ['en', ['zh-CN'], ['ja', 'en'], null],
    ['en', ['zh-CN'], ['ja', 'zh', 'en'], 'zh-CN'],
    ['en', ['zh-CN'], ['zh-TW', 'en'], null],
    ['en', ['zh-CN'], ['zh-TW'], 'zh-CN'],
    ['en', ['zh-CN', 'zh-TW'], ['zh-HK'], 'zh-TW'],
    ['en', ['zh-CN', 'zh-TW'], ['zh-Hant-CN'], 'zh-TW'],
    ['en', ['sr-Latn', 'sr-Cyrl'], ['sr'], 'sr-Cyrl'],
    ['en', ['sr-Latn', 'sr-Cyrl'], ['sr-Latn-RS'], 'sr-Latn'],
    ['pt-BR', ['pt-PT'], ['pt-PT'], 'pt-PT'],
    ['pt-BR', ['pt-PT'], ['pt-AO'], null],
    ['en', ['pa-IN'], ['pa-PK', 'en'], null],
    ['en', ['he-IL'], ['und', 'bad_tag', 'iw-IL'], 'he-IL'],
  ];
  for (const [page, peers, languages, expected] of cases) {
    assert.equal(visit({ page, peers, languages }).state.visible, expected, JSON.stringify([page, peers, languages]));
  }
  assert.equal(visit({ page: 'pt-BR', peers: ['pt-PT'], languages: ['pt-PT'], intl: {} }).state.visible, 'pt-PT');
  assert.equal(visit({ languages: [], language: 'zh-TW' }).state.visible, 'zh-CN');
});

test('closing, choosing again, and expiry are independent per canonical target', () => {
  const first = visit();
  const { entries } = first;
  assert.equal(entries.size, 0);
  first.close();
  assert.equal(visit({ entries }).state.visible, null);
  assert.equal(visit({ entries, peers: ['zh-CN', 'zh-TW'], languages: ['zh-HK'] }).state.visible, 'zh-TW');
  assert.equal(visit({ entries, peers: ['zh-CN-u-nu-hanidec'] }).state.visible, null);
  const japanese = visit({ entries, peers: ['ja', 'zh-CN'], languages: ['ja'] });
  assert.equal(japanese.state.visible, 'ja');
  japanese.close();
  japanese.pref.choose('zh-CN');
  assert.equal(visit({ entries, languages: ['en'] }).state.visible, 'zh-CN');
  assert.ok(entries.has(key + '.dismissed.ja'));
  japanese.pref.choose('en');
  assert.equal(visit({ entries }).state.visible, null);
  const expired = Date.now() - 365 * 86400000;
  entries.set(key, JSON.stringify({ lang: 'en', at: expired }));
  entries.set(key + '.dismissed.zh-cn', String(expired));
  assert.equal(visit({ entries }).state.visible, 'zh-CN');
  entries.set(key, '{');
  assert.equal(visit({ entries }).state.visible, 'zh-CN');
  assert.equal(entries.get(key), '{');
});

test('denied reads, quota failures, frames and restored pages', () => {
  for (const arg of [{ denyRead: true }, { frame: true }, { pane: true }]) assert.equal(visit(arg).state.visible, null);
  const readonly = visit({ denyWrite: true });
  assert.equal(readonly.state.visible, 'zh-CN');
  readonly.close();
  assert.equal(readonly.state.visible, null);
  assert.equal(readonly.entries.size, 0);
  for (const type of ['pageshow', 'storage']) {
    const old = visit();
    visit({ entries: old.entries }).close();
    old.win.dispatchEvent(Object.assign(new Event(type), { persisted: true, key: key + '.dismissed.zh-cn' }));
    assert.equal(old.state.visible, null);
  }
});
