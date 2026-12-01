'use strict';

// Exercise both independently bundled key handlers with the same DOM targets.
module.exports = function* shortcutInputCases(Element) {
  const host = new Element('div');
  const editableChild = new Element('span');
  editableChild.closest = selector => selector.includes('[contenteditable]') ? host : null;
  const cases = [
    ['plain element', host, false],
    ['editable descendant', editableChild, true],
    ['textarea', new Element('textarea'), true],
    ['select', new Element('select'), true],
    ['default input', new Element('input'), true],
  ];
  for (const [typing, types] of [
    [true, ['text', 'search', 'number', 'date', 'password']],
    [false, ['button', 'checkbox', 'color', 'file', 'hidden', 'image', 'radio', 'range', 'reset', 'submit']],
  ]) {
    for (const type of types) {
      const input = new Element('input');
      input.setAttribute('type', type);
      cases.push([type, input, typing]);
    }
  }
  for (const [label, target, typing] of cases) {
    yield { label, event: { target }, typing };
    yield { label: 'shadow ' + label, event: { target: host, composedPath: () => [target, host] }, typing };
  }
  yield { label: 'editable shadow host', event: { target: editableChild, composedPath: () => [host, editableChild] }, typing: true };
};
