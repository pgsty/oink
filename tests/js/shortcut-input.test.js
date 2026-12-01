'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

// A classic-script host can expose module.exports without providing require.
for (const [file, api] of [
  ['keyboard-nav.js', 'OinkKeyboardNav'],
  ['command-palette.js', 'OinkCommandPalette'],
]) {
  test(`${file} uses the bundled input guard with an ambient module`, () => {
    const browser = vm.createContext({
      document: { documentElement: {} },
      module: { exports: {} },
      __OINK_KEYBOARD_NAV_MANUAL_INIT__: true,
      __OINK_PALETTE_MANUAL_INIT__: true,
    });
    browser.window = browser;
    for (const name of ['shortcut-input.js', file]) {
      const source = fs.readFileSync(path.join(__dirname, '../../assets/js', name), 'utf8');
      vm.runInContext(source, browser, { filename: name });
    }
    assert.equal(typeof browser.OinkIsTypingTarget, 'function');
    assert.equal(typeof browser[api].init, 'function');
  });

  // Site-owned bundles concatenate theme files; one that predates the shared
  // guard must keep running the files after this one.
  for (const [host, extra] of [
    ['a classic script', {}],
    ['an ambient module', { module: { exports: {} } }],
    ['an AMD require', { require() { throw new Error('AMD require is asynchronous'); } }],
  ]) {
    test(`${file} without shortcut-input.js keeps its bundle running in ${host}`, () => {
      const warnings = [];
      const browser = vm.createContext({
        document: { documentElement: {} },
        console: { warn: (message) => warnings.push(message) },
        __OINK_KEYBOARD_NAV_MANUAL_INIT__: true,
        __OINK_PALETTE_MANUAL_INIT__: true,
        ...extra,
      });
      browser.window = browser;
      const source = fs.readFileSync(path.join(__dirname, '../../assets/js', file), 'utf8');
      vm.runInContext(`${source}\n;window.nextBundleMember = true;`, browser, { filename: file });
      assert.equal(browser.nextBundleMember, true);
      assert.equal(typeof browser[api].init, 'function');
      assert.equal(warnings.length, 1);
      assert.match(warnings[0], new RegExp(`shortcut-input\\.js before js/${file.replace('.', '\\.')}`));
      if (browser[api].isTypingTarget) {
        assert.equal(browser[api].isTypingTarget({ target: { nodeType: 1, tagName: 'BODY' } }), true);
      }
    });
  }
}
