/* Shared by Expo and Image Zoom. Each viewer owns its images and modal state. */
(function (root) {
  'use strict';
  const navigation = ({ dialog, prev, next, position, render, allowArrows = () => true }) => {
    let active = 0;
    let count = 0;
    const show = (index, length = count) => {
      // Do not reload the current image or reset its zoom at a boundary.
      if (index < 0 || index >= length) return;
      active = index;
      count = length;
      prev.setAttribute('aria-disabled', String(index === 0));
      next.setAttribute('aria-disabled', String(index === count - 1));
      position.textContent = (index + 1) + ' / ' + count;
      render(index);
    };
    prev.addEventListener('click', () => show(active - 1));
    next.addEventListener('click', () => show(active + 1));
    dialog.addEventListener('keydown', event => {
      const { key } = event;
      if (key !== 'ArrowLeft' && key !== 'ArrowRight') return;
      if (!dialog.open || count < 2 || event.defaultPrevented || event.isComposing ||
          event.ctrlKey || event.metaKey || event.altKey || event.shiftKey ||
          event.target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])') ||
          !allowArrows()) return;
      event.preventDefault();
      const rtl = getComputedStyle(dialog).direction === 'rtl';
      show(active + ((key === 'ArrowRight') !== rtl ? 1 : -1));
    });
    return show;
  };
  if (typeof module === 'object' && module.exports) module.exports = navigation;
  else root.OinkImageNavigation = navigation;
})(globalThis);
