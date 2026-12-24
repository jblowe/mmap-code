(function () {
  var form = document.getElementById("site-form");
  if (!form) return;
  document.documentElement.classList.add("js");
  var buttons = form.querySelectorAll("[data-tab]");
  var key = "tab:" + location.pathname;

  function show(n) {
    buttons.forEach(function (b) { b.classList.toggle("active", b.dataset.tab === n); });
    form.querySelectorAll("[data-panel]").forEach(function (p) { p.classList.toggle("active", p.dataset.panel === n); });
    sessionStorage.setItem(key, n);
  }
  buttons.forEach(function (b) { b.addEventListener("click", function () { show(b.dataset.tab); }); });
  show(sessionStorage.getItem(key) || "0");

  var dirty = form.dataset.dirty === "true";
  form.addEventListener("input", function () { dirty = true; });
  form.addEventListener("submit", function () { dirty = false; });
  window.addEventListener("beforeunload", function (e) {
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });
})();
