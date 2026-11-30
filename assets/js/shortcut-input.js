/* Shared text-entry policy for global single-character shortcuts. */
(function (global) {
  'use strict';
  var TYPING_TAGS = { TEXTAREA: true, SELECT: true };
  // Non-text <input> controls (such as Expo/gallery layout radios and tile-size
  // sliders) do not consume character keystrokes, so bare shortcuts keep working
  // after a reader clicks a toolbar control.
  var NON_TYPING_INPUT_TYPES = {
    button: true,
    checkbox: true,
    color: true,
    file: true,
    hidden: true,
    image: true,
    radio: true,
    range: true,
    reset: true,
    submit: true,
  };

  function isTypingElement(target) {
    if (!target || target.nodeType !== 1) return false;
    if (target.tagName === 'INPUT') {
      var inputType = String(
        target.type || (target.getAttribute && target.getAttribute('type')) || 'text',
      ).toLowerCase();
      return !NON_TYPING_INPUT_TYPES[inputType];
    }
    if (TYPING_TAGS[target.tagName]) return true;
    return typeof target.closest === 'function'
      ? target.closest('[contenteditable]:not([contenteditable="false"])') !== null
      : false;
  }

  function isTypingTarget(eventOrElement) {
    // OinkKeyboardNav.isTypingTarget also accepts an element directly.
    if (!eventOrElement || eventOrElement.nodeType) return isTypingElement(eventOrElement);
    var target = eventOrElement.target;
    if (isTypingElement(target)) return true;
    // Document listeners see the host of a shadow tree as the event target.
    var origin = eventOrElement.composedPath?.()[0];
    return origin !== target && isTypingElement(origin);
  }

  global.OinkIsTypingTarget = isTypingTarget;
  if (typeof module === 'object' && module.exports) module.exports = isTypingTarget;
})(typeof window === 'object' ? window : globalThis);
