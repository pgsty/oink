'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

// A site may concatenate either raw member with its own scripts.
for (const [file, api] of [
  ['keyboard-nav.js', 'OinkKeyboardNav'],
  ['command-palette.js', 'OinkCommandPalette'],
]) {
  const source = fs.readFileSync(path.join(__dirname, '../../assets/js', file), 'utf8');
  const requireShim = () => assert.fail('a browser bundle called require');
  for (const [host, globals] of [
    ['classic', {}],
    ['module', { module: { exports: {} } }],
    ['require', { require: requireShim }],
    ['module and require', { module: { exports: {} }, require: requireShim }],
  ]) {
    test(`${file} runs standalone with ${host} globals`, () => {
      const browser = vm.createContext({
        document: { documentElement: {} },
        console: { warn: message => assert.fail(message) },
        __OINK_KEYBOARD_NAV_MANUAL_INIT__: true,
        __OINK_PALETTE_MANUAL_INIT__: true,
        ...globals,
      });
      browser.window = browser;
      vm.runInContext(source + '\n;window.nextBundleMember = true;', browser, { filename: file });
      assert.equal(browser.nextBundleMember, true);
      assert.equal(typeof browser[api].init, 'function');
      if (globals.module) assert.equal(globals.module.exports, browser[api]);
    });
  }
}
