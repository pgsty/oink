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
}
