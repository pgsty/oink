/* OINK image zoom: progressive enhancement around one native dialog. */
(() => {
  'use strict';

  const dialog = document.querySelector('[data-td-image-zoom-dialog]');
  if (
    !dialog ||
    typeof window.HTMLDialogElement === 'undefined' ||
    typeof dialog.showModal !== 'function'
  ) {
    return;
  }

  const dialogImage = dialog.querySelector('[data-td-image-zoom-image]');
  const dialogCaption = dialog.querySelector('[data-td-image-zoom-caption]');
  const closeButton = dialog.querySelector('[data-td-image-zoom-close]');
  if (!dialogImage || !dialogCaption || !closeButton) return;
  const preview = dialogImage.closest('figure');

  const nav = dialog.querySelector('[data-td-image-zoom-nav]');
  const status = dialog.querySelector('[data-td-image-zoom-status]');
  const position = dialog.querySelector('[data-td-image-zoom-position]');
  let group = [];
  let origin = null;
  let backdropPressed = false;
  let suppressRestoreFocus = false;

  window.OinkSurfaceCoordinator?.register('image-zoom', (restoreFocus) => {
    if (!dialog.open) return;
    suppressRestoreFocus = restoreFocus === false;
    dialog.close();
  });
  window.addEventListener('beforeprint', () => {
    if (dialog.open) {
      suppressRestoreFocus = true;
      dialog.close();
    }
  });

  const directCaption = (image) => {
    const item = image.closest('.td-gallery__item');
    if (item) return item.querySelector(':scope > .td-gallery__description')?.textContent.trim() || '';
    const figure = image.closest('figure');
    if (!figure) return '';
    // A social post, table or example can itself be a figure. Only borrow
    // the caption of a photo frame or a figure wrapping the image directly.
    const parent = image.parentElement.parentElement; // Skip our trigger.
    if (parent !== figure && !figure.classList.contains('td-figure') &&
        !(parent.parentElement === figure && parent.matches('p, picture'))) return '';
    return figure.querySelector(':scope > figcaption')?.textContent.trim() || '';
  };

  // `data-td-image-zoom` may carry the URL to open — the full-size original for
  // a processed figure. Without a value the rendered image is used.
  const zoomSource = (image) =>
    image.dataset.tdImageZoom?.trim() || image.currentSrc || image.src;

  const isEligible = (image) => {
    if (!(image instanceof HTMLImageElement)) return false;
    const ariaHidden = image.getAttribute('aria-hidden')?.trim().toLowerCase();
    const roles = image
      .getAttribute('role')
      ?.trim()
      .toLowerCase()
      .split(/\s+/);
    if (
      image.closest('a, button, [data-no-zoom]') ||
      ariaHidden === 'true' ||
      roles?.some((role) => role === 'presentation' || role === 'none') ||
      image.hasAttribute('data-td-image-zoom-ready')
    ) {
      return false;
    }

    const alt = image.getAttribute('alt');
    if (!alt?.trim() || !zoomSource(image)) return false;

    // The theme marks everything it renders itself, Gallery fence items
    // included; the structural checks below only cover images a site wrote as
    // raw HTML.
    if (image.hasAttribute('data-td-image-zoom')) return true;
    const parent = image.parentElement;
    if (!parent) return false;
    if (parent.tagName === 'FIGURE') return true;
    return (
      parent.tagName === 'P' &&
      parent.childElementCount === 1 &&
      !parent.textContent.trim()
    );
  };

  const render = (index) => {
    const image = group[index];
    const caption = directCaption(image);
    // Drop the old pixels before assigning the new description, even on a slow load.
    dialogImage.removeAttribute('src');
    dialogImage.alt = image.alt;
    dialogImage.src = zoomSource(image);
    dialogCaption.textContent = caption;
    dialogCaption.hidden = !caption;
    if (preview) {
      preview.scrollTop = 0;
      // Let keyboard users reach and scroll the caption in every browser.
      preview.tabIndex = caption ? 0 : -1;
    }
    if (status) {
      status.textContent = [group.length > 1 && position.textContent, image.alt, caption]
        .filter(Boolean).join(' · ');
    }
  };

  // Sites with an older dialog override retain single-image previews.
  const show = nav && window.OinkImageNavigation({
    dialog, position, render,
    prev: nav.querySelector('[data-td-image-zoom-prev]'),
    next: nav.querySelector('[data-td-image-zoom-next]'),
  });
  // Closed details can still give their descendants layout rectangles.
  const visible = image =>
    !image.closest('[hidden], [inert], [aria-hidden="true"], details:not([open]) > :not(summary)') &&
    (image.checkVisibility
      ? image.checkVisibility({ visibilityProperty: true, opacityProperty: true })
      : image.getClientRects().length > 0 && getComputedStyle(image).visibility === 'visible');

  const open = (button, image, candidates) => {
    window.OinkSurfaceCoordinator?.closeOthers('image-zoom');
    origin = button;
    // Native dialog restoration follows the focused trigger, including in WebKit.
    origin.focus({ preventScroll: true });
    suppressRestoreFocus = false;
    // Re-evaluate tabs and disclosures at open time. Offscreen lazy images count.
    group = show ? candidates.filter(item => item === image || visible(item)) : [image];
    if (show) {
      nav.hidden = group.length === 1;
      show(group.indexOf(image), group.length);
    } else {
      render(0);
    }
    dialog.showModal();
    closeButton.focus({ preventScroll: true });
  };

  const openLabel = dialog.dataset.tdOpenLabel?.trim();
  if (!openLabel) return;
  const contentImages = [
    '#td-main-content .td-content img',
    '#td-main-content > img',
    '#td-main-content > p > img',
    '#td-main-content > figure > img',
  ].join(', ');
  const groups = new Map();
  document.querySelectorAll(contentImages).forEach((image) => {
    if (!isEligible(image)) return;

    // Everything outside a gallery shares the null key: cards are articles too.
    const scope = image.closest('.td-gallery');
    if (!groups.has(scope)) groups.set(scope, []);
    const candidates = groups.get(scope);
    candidates.push(image);

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'td-image-zoom__trigger';
    button.setAttribute('aria-haspopup', 'dialog');
    // Keep the image description and action in the accessible name without
    // adding hidden article text that leaks into plain or rich-text copies.
    button.setAttribute('aria-label', `${image.alt} ${openLabel}`);
    image.setAttribute('data-td-image-zoom-ready', '');
    image.before(button);
    button.append(image);
    button.addEventListener('click', () => open(button, image, candidates));
  });

  closeButton.addEventListener('click', () => dialog.close());
  dialog.addEventListener('pointerdown', (event) => {
    backdropPressed = event.target === dialog;
  });
  dialog.addEventListener('click', (event) => {
    if (event.target === dialog && backdropPressed) dialog.close();
    backdropPressed = false;
  });
  dialog.addEventListener('close', () => {
    // A queued close event can arrive after another trigger has reopened the dialog.
    if (dialog.open) return;
    dialogImage.removeAttribute('src');
    group = [];
    if (status) status.textContent = '';
    if (nav) nav.hidden = true;
    dialogImage.alt = '';
    dialogCaption.textContent = '';
    dialogCaption.hidden = true;
    const shouldRestore = !suppressRestoreFocus;
    suppressRestoreFocus = false;
    const active = document.activeElement;
    const mayRestore =
      !active ||
      active === document.body ||
      active === document.documentElement ||
      active === dialog ||
      dialog.contains(active);
    if (shouldRestore && origin?.isConnected && mayRestore) origin.focus({ preventScroll: true });
    origin = null;
  });
})();
