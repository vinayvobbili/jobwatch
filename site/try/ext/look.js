/* Copied from chrome-extension/look.js by scripts/try_demo.py build: don't edit here. */
/**
 * The look of the side panel and the settings page: whether Pip, the mascot, is shown, the text size (Default, Large,
 * Larger: "textSize"; page.js scales the on-form tags by it too) and the theme: System (the default, follows the
 * computer), Light or Dark.
 * The choice is kept in chrome.storage.local ("theme"), changed on the settings page, and applied here to both pages,
 * including a page that is already open when it changes. An earlier version kept it in the page's localStorage; that
 * choice is carried over once.
 */
(function () {
  'use strict';
  const root = document.documentElement;
  const apply = (value) => {
    const theme = globalThis.JW.themeChoice(value);
    if (theme === 'system') root.removeAttribute('data-theme');
    else root.setAttribute('data-theme', theme);
  };

  chrome.storage.local.get('theme').then(({ theme }) => {
    if (theme === undefined) {
      try {
        theme = localStorage.getItem('theme') || undefined;
        if (theme) chrome.storage.local.set({ theme });
      } catch {
        /* no old choice to carry over */
      }
    }
    apply(theme);
  }, () => {});
  // Pip is shown unless jobwatch said otherwise (background.js keeps its ping's answer as "mascot")
  const pip = (value) => root.setAttribute('data-mascot', value === false ? 'off' : 'on');
  chrome.storage.local.get('mascot').then(({ mascot }) => pip(mascot), () => {});

  // Text size: the whole page scales, spacing with the type, so nothing gets cramped
  const size = (value) => {
    const scale = globalThis.JW.textScale(value);
    if (scale === 1) root.style.removeProperty('zoom');
    else root.style.zoom = String(scale);
  };
  chrome.storage.local.get('textSize').then(({ textSize }) => size(textSize), () => {});

  chrome.storage.onChanged.addListener((changes, area) => {
    if (area === 'local' && changes.textSize) size(changes.textSize.newValue);
    if (area === 'local' && changes.theme) apply(changes.theme.newValue);
    if (area === 'local' && changes.mascot) pip(changes.mascot.newValue);
  });
})();
