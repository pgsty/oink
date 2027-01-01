const test = require('node:test');
const assert = require('node:assert/strict');
const navigation = require('../../assets/js/image-navigation.js');

function controls(t) {
  const target = () => ({
    addEventListener(type, handler) { this[type] = handler; },
    setAttribute(key, value) { this[key] = value; },
  });
  const dialog = Object.assign(target(), { open: true, direction: 'ltr' });
  const prev = target(), next = target(), position = {}, frames = [];
  const show = navigation({
    dialog, prev, next, position, render: i => frames.push(i), allowArrows: () => !dialog.panning,
  });
  const original = globalThis.getComputedStyle;
  globalThis.getComputedStyle = element => element;
  t.after(() => {
    if (original) globalThis.getComputedStyle = original;
    else delete globalThis.getComputedStyle;
  });
  function key(key, overrides = {}) {
    let handled = false;
    dialog.keydown({
      key, target: { closest: () => null }, preventDefault: () => { handled = true; }, ...overrides,
    });
    return handled;
  }
  return { dialog, prev, next, position, frames, show, key };
}

test('image navigation keeps focusable boundaries inert and resets for each group', t => {
  const { prev, next, position, frames, show, key } = controls(t);
  show(1, 3);
  assert.equal(position.textContent, '2 / 3');
  prev.click();
  assert.equal(prev['aria-disabled'], 'true');
  prev.click();
  key('ArrowLeft');
  next.click();
  key('ArrowRight');
  assert.equal(next['aria-disabled'], 'true');
  next.click();
  show(0, 1);
  assert.equal(key('ArrowRight'), false);
  assert.equal(prev['aria-disabled'], 'true');
  assert.equal(next['aria-disabled'], 'true');
  assert.deepEqual(frames, [1, 0, 1, 2, 0]);
});

test('image arrows follow reading direction and leave native inputs, pan and shortcuts alone', t => {
  const { dialog, show, frames, key } = controls(t);
  show(0, 3);
  dialog.direction = 'rtl';
  assert.equal(key('ArrowLeft'), true);
  assert.equal(key('ArrowRight'), true);
  for (const modifier of ['altKey', 'shiftKey', 'ctrlKey', 'metaKey', 'isComposing', 'defaultPrevented']) {
    assert.equal(key('ArrowLeft', { [modifier]: true }), false);
  }
  assert.equal(key('ArrowLeft', { target: { closest: () => true } }), false);
  assert.equal(key('ArrowDown'), false);
  dialog.panning = true;
  assert.equal(key('ArrowLeft'), false);
  dialog.panning = false;
  dialog.open = false;
  assert.equal(key('ArrowLeft'), false);
  assert.deepEqual(frames, [0, 1, 0]);
});
