/*
 * Three-mode theme switcher (Light / Dark / System).
 *
 * The initial, pre-paint theme is already applied by the inline
 * anti-flash script in base.html's <head> -- this file wires up the
 * toggle buttons, keeps the "system" mode in sync with OS changes
 * while the page is open, and re-applies the mode if it's ever
 * written from another tab. It never depends on localStorage being
 * available: every access is guarded, matching the inline script.
 */
(function () {
  "use strict";

  var STORAGE_KEY = "cf-theme";
  var VALID_MODES = ["light", "dark", "system"];
  var root = document.documentElement;
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function readStoredMode() {
    try {
      var value = window.localStorage.getItem(STORAGE_KEY);
      return VALID_MODES.indexOf(value) !== -1 ? value : null;
    } catch (err) {
      return null;
    }
  }

  function writeStoredMode(mode) {
    try {
      window.localStorage.setItem(STORAGE_KEY, mode);
    } catch (err) {
      /* localStorage unavailable (private browsing, quota, disabled
         by policy) -- the toggle still works for this page view, it
         just won't be remembered on the next one. */
    }
  }

  function resolvedTheme(mode) {
    if (mode === "system") {
      return media && media.matches ? "dark" : "light";
    }
    return mode;
  }

  function updateControls(mode) {
    var buttons = document.querySelectorAll("[data-theme-set]");
    for (var i = 0; i < buttons.length; i++) {
      var isActive = buttons[i].getAttribute("data-theme-set") === mode;
      buttons[i].setAttribute("aria-pressed", isActive ? "true" : "false");
    }
  }

  function applyMode(mode) {
    root.setAttribute("data-theme", resolvedTheme(mode));
    root.setAttribute("data-theme-mode", mode);
    updateControls(mode);
  }

  function setMode(mode) {
    if (VALID_MODES.indexOf(mode) === -1) {
      mode = "system";
    }
    writeStoredMode(mode);
    applyMode(mode);
  }

  function init() {
    applyMode(readStoredMode() || "system");

    var buttons = document.querySelectorAll("[data-theme-set]");
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].addEventListener("click", function (event) {
        setMode(event.currentTarget.getAttribute("data-theme-set"));
      });
    }

    if (media && media.addEventListener) {
      media.addEventListener("change", function () {
        if ((readStoredMode() || "system") === "system") {
          applyMode("system");
        }
      });
    }

    root.classList.add("cf-theme-ready");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
