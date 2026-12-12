/*
 * ClientFlow CRM — progressive enhancement (vanilla JS, no deps).
 *
 * Everything here enhances markup that already works without JS:
 * charts, numbers and forms are server-rendered with their final
 * values, so a failure here never hides data or blocks an action.
 *
 *   - Confirm modal for destructive / important POST forms
 *   - Count-up for KPI numbers (always ends on the server's exact text)
 *   - Donut / ring segment draw-in
 *   - Shared tooltip for [data-tip]
 *   - Client-side quick find over the rows already on the page
 *   - "/" shortcut to the global search
 */
(function () {
  "use strict";

  if (window.__cfAppInit) return; // never bind handlers twice
  window.__cfAppInit = true;

  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------------------------------------------------------
     Confirm modal
     --------------------------------------------------------------- */
  function initConfirm() {
    var modalEl = document.getElementById("cfConfirmModal");
    if (!modalEl || !window.bootstrap || !window.bootstrap.Modal) return; // native submit still works

    var modal = window.bootstrap.Modal.getOrCreateInstance(modalEl);
    var messageEl = modalEl.querySelector("[data-confirm-message]");
    var titleEl = modalEl.querySelector(".cf-modal__title");
    var acceptEl = modalEl.querySelector("[data-confirm-accept]");
    var pending = null;

    document.addEventListener("submit", function (event) {
      var form = event.target;
      if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-confirm")) return;
      if (form.dataset.cfConfirmed === "1") return; // second pass: let it go
      event.preventDefault();
      pending = form;

      var tone = form.getAttribute("data-confirm-tone") || "danger";
      var action = form.getAttribute("data-confirm-action") || "Confirm";
      messageEl.textContent = form.getAttribute("data-confirm");
      if (titleEl) titleEl.textContent = tone === "danger" ? "Are you sure?" : "Please confirm";
      acceptEl.textContent = action;
      modalEl.setAttribute("data-tone", tone);
      modal.show();
    });

    acceptEl.addEventListener("click", function () {
      if (!pending) return;
      var form = pending;
      pending = null;
      form.dataset.cfConfirmed = "1";
      acceptEl.disabled = true;
      modal.hide();
      // requestSubmit keeps the native submit pipeline (and CSRF hidden input).
      if (typeof form.requestSubmit === "function") form.requestSubmit();
      else form.submit();
    });

    // Pages restored from the back/forward cache must ask again.
    window.addEventListener("pageshow", function () {
      Array.prototype.forEach.call(document.querySelectorAll("form[data-cf-confirmed]"), function (f) {
        delete f.dataset.cfConfirmed;
      });
    });

    modalEl.addEventListener("shown.bs.modal", function () { acceptEl.focus(); });
    modalEl.addEventListener("hidden.bs.modal", function () {
      acceptEl.disabled = false;
      pending = null;
    });
  }

  /* ---------------------------------------------------------------
     Count-up
     --------------------------------------------------------------- */
  function formatNumber(value, decimals) {
    return value.toLocaleString("en-US", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals
    });
  }

  function initCountUp() {
    var nodes = document.querySelectorAll("[data-countup]");
    if (!nodes.length || reduceMotion) return;

    Array.prototype.forEach.call(nodes, function (el) {
      var finalText = el.textContent;
      var target = parseFloat(el.getAttribute("data-countup"));
      var decimals = parseInt(el.getAttribute("data-decimals") || "0", 10) || 0;
      if (!isFinite(target) || target <= 0) return;

      var duration = 1100;
      var start = null;
      el.textContent = formatNumber(0, decimals);

      function step(ts) {
        if (start === null) start = ts;
        var t = Math.min(1, (ts - start) / duration);
        var eased = 1 - Math.pow(1 - t, 4);
        if (t < 1) {
          el.textContent = formatNumber(target * eased, decimals);
          window.requestAnimationFrame(step);
        } else {
          el.textContent = finalText; // exact server-rendered value
        }
      }
      window.requestAnimationFrame(step);
    });
  }

  /* ---------------------------------------------------------------
     Donut / ring draw-in
     --------------------------------------------------------------- */
  function initDonuts() {
    var segs = document.querySelectorAll(".cf-donut__seg[data-dash]");
    if (!segs.length || reduceMotion) return;

    Array.prototype.forEach.call(segs, function (seg, i) {
      var dash = parseFloat(seg.getAttribute("data-dash"));
      var circ = parseFloat(seg.getAttribute("data-circ"));
      if (!isFinite(dash) || !isFinite(circ)) return;
      var finalArray = seg.getAttribute("stroke-dasharray");
      seg.style.transition = "none";
      seg.style.strokeDasharray = "0 " + circ;
      // Force layout so the starting state is committed before animating.
      void seg.getBoundingClientRect();
      window.setTimeout(function () {
        seg.style.transition = "stroke-dasharray 1100ms cubic-bezier(0.16, 1, 0.3, 1), stroke-width 200ms, opacity 200ms";
        seg.style.strokeDasharray = finalArray;
      }, 200 + i * 90);
    });
  }

  /* ---------------------------------------------------------------
     Tooltip
     --------------------------------------------------------------- */
  function initTooltip() {
    var tip = document.getElementById("cfTooltip");
    if (!tip) return;
    var current = null;

    function place(target, x, y) {
      var rect = tip.getBoundingClientRect();
      var px, py;
      if (typeof x === "number") {
        px = x - rect.width / 2;
        py = y - rect.height - 14;
      } else {
        var r = target.getBoundingClientRect();
        px = r.left + r.width / 2 - rect.width / 2;
        py = r.top - rect.height - 10;
      }
      px = Math.max(8, Math.min(px, window.innerWidth - rect.width - 8));
      if (py < 8) py = (typeof y === "number" ? y : target.getBoundingClientRect().bottom) + 14;
      tip.style.setProperty("--x", Math.round(px) + "px");
      tip.style.setProperty("--y", Math.round(py) + "px");
    }

    function show(target, x, y) {
      var text = target.getAttribute("data-tip");
      if (!text) return;
      current = target;
      tip.textContent = text;
      tip.hidden = false;
      place(target, x, y);
      tip.classList.add("is-visible");
    }

    function hide() {
      current = null;
      tip.classList.remove("is-visible");
      tip.hidden = true;
    }

    document.addEventListener("mouseover", function (e) {
      var t = e.target.closest && e.target.closest("[data-tip]");
      if (t && t !== current) show(t, e.clientX, e.clientY);
      else if (!t && current) hide();
    });
    document.addEventListener("mousemove", function (e) {
      if (current) place(current, e.clientX, e.clientY);
    });
    document.addEventListener("focusin", function (e) {
      var t = e.target.closest && e.target.closest("[data-tip]");
      if (t) show(t);
    });
    document.addEventListener("focusout", hide);
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") hide(); });
    window.addEventListener("scroll", hide, { passive: true });
  }

  /* ---------------------------------------------------------------
     Quick find (filters rows already rendered on this page)
     --------------------------------------------------------------- */
  function initQuickFind() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-quickfind]"), function (input) {
      var scope = document.getElementById(input.getAttribute("data-quickfind"));
      if (!scope) return;
      var rows = scope.querySelectorAll("[data-qf-row]");
      var empty = scope.querySelector(".cf-qf-empty");
      var groups = scope.querySelectorAll(".cf-activity-group");

      input.addEventListener("input", function () {
        var q = input.value.trim().toLowerCase();
        var shown = 0;
        Array.prototype.forEach.call(rows, function (row) {
          var match = !q || row.textContent.toLowerCase().indexOf(q) !== -1;
          row.hidden = !match;
          if (match) shown += 1;
        });
        Array.prototype.forEach.call(groups, function (group) {
          group.hidden = !group.querySelector("[data-qf-row]:not([hidden])");
        });
        if (empty) empty.hidden = shown !== 0;
      });
    });
  }

  /* ---------------------------------------------------------------
     Keyboard shortcut: "/" focuses the global search
     --------------------------------------------------------------- */
  function initShortcuts() {
    document.addEventListener("keydown", function (e) {
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey) return;
      var el = document.activeElement;
      var tag = el && el.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || (el && el.isContentEditable)) return;
      var target = document.querySelector('[data-shortcut="/"]');
      if (!target || target.offsetParent === null) return;
      e.preventDefault();
      target.focus();
    });
  }

  function init() {
    initConfirm();
    initCountUp();
    initDonuts();
    initTooltip();
    initQuickFind();
    initShortcuts();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
