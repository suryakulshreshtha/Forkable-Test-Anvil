// Small progressive enhancements. Every page also works without JavaScript.
(function () {
  "use strict";

  // Light / dark theme toggle, remembered in this browser only.
  document.addEventListener("click", function (event) {
    var toggle = event.target.closest("[data-theme-toggle]");
    if (!toggle) return;
    var root = document.documentElement;
    var next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    try { localStorage.setItem("anvil-theme", next); } catch (e) { /* storage may be blocked */ }
  });

  // <select data-auto-submit> sends its form as soon as the choice changes.
  document.addEventListener("change", function (event) {
    var field = event.target;
    if (field.matches && field.matches("select[data-auto-submit]") && field.form) field.form.submit();
  });

  // Ask before destructive actions: <button data-confirm="Delete?">.
  document.addEventListener("submit", function (event) {
    var button = event.submitter;
    var message = (button && button.dataset.confirm) || event.target.dataset.confirm;
    if (message && !window.confirm(message)) event.preventDefault();
  });

  // Tab key inserts two spaces in JSON editors instead of leaving the field.
  document.addEventListener("keydown", function (event) {
    var area = event.target;
    if (event.key !== "Tab" || !area.matches || !area.matches("textarea.code") || event.shiftKey) return;
    event.preventDefault();
    var start = area.selectionStart;
    area.value = area.value.slice(0, start) + "  " + area.value.slice(area.selectionEnd);
    area.selectionStart = area.selectionEnd = start + 2;
  });
})();
