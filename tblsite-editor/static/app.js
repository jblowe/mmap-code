(function () {
  var form = document.getElementById("site-form");
  if (!form) return;
  document.documentElement.classList.add("js");
  var buttons = form.querySelectorAll("[data-tab]");
  var key = "tab";            // stays the same while stepping through sites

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

// A story: Lao and English boxes in a row grow together; warn before losing edits.
(function () {
  var form = document.getElementById("story-form");
  if (!form) return;
  var list = sessionStorage.getItem("list:" + document.getElementById("steps-db").dataset.db);
  if (list) document.getElementById("back").href = list;

  function fit(row) {
    var boxes = Array.from(row.querySelectorAll("textarea"));
    var y = window.scrollY;
    boxes.forEach(function (b) { b.style.height = "auto"; });
    var h = Math.max.apply(null, boxes.map(function (b) { return b.scrollHeight; })) + 2;
    boxes.forEach(function (b) { b.style.height = h + "px"; });
    window.scrollTo(window.scrollX, y);
  }
  function fitAll() {
    form.querySelectorAll("tbody tr:not(.part)").forEach(fit);
  }
  fitAll();
  window.addEventListener("resize", fitAll);

  var dirty = form.dataset.dirty === "true";
  form.addEventListener("input", function (e) {
    dirty = true;
    var row = e.target.tagName === "TEXTAREA" && e.target.closest("tr");
    if (row) fit(row);
  });
  form.addEventListener("submit", function () { dirty = false; });
  window.addEventListener("beforeunload", function (e) {
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });
})();

// The list: sort in the page, and remember the order for Previous and Next.
(function () {
  var table = document.getElementById("site-list");
  if (!table) return;
  var db = table.dataset.db;
  var body = table.tBodies[0];
  var headings = Array.from(table.tHead.rows[0].cells);
  var collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

  function rows() { return Array.from(body.querySelectorAll("tr[data-record]")); }

  function value(row, column) {
    var cell = row.cells[column];
    return (cell.dataset.sort !== undefined ? cell.dataset.sort : cell.textContent).trim();
  }

  function remember() {
    sessionStorage.setItem("order:" + db, JSON.stringify(rows().map(function (r) { return r.dataset.record; })));
    sessionStorage.setItem("list:" + db, location.pathname + location.search);
  }

  function sort(column, descending) {
    var number = headings[column].dataset.kind === "number";
    rows().sort(function (a, b) {
      var x = value(a, column), y = value(b, column);
      if (!x || !y) return x ? -1 : y ? 1 : 0;          // blanks last, either way
      var order = number ? x - y : collator.compare(x, y);
      return descending ? -order : order;
    }).forEach(function (row) { body.appendChild(row); });
    headings.forEach(function (h, i) {
      if (i === column) h.setAttribute("aria-sort", descending ? "descending" : "ascending");
      else h.removeAttribute("aria-sort");
    });
    sessionStorage.setItem("sort:" + db, JSON.stringify([column, descending]));
    remember();
  }

  headings.forEach(function (heading, column) {
    heading.querySelector("button").addEventListener("click", function () {
      sort(column, heading.getAttribute("aria-sort") === "ascending");
    });
  });
  var saved = JSON.parse(sessionStorage.getItem("sort:" + db) || "null");
  if (saved) sort(saved[0], saved[1]); else remember();
})();

// A record: follow the order of the list it was opened from.
(function () {
  var steps = document.getElementById("steps");
  if (!steps) return;
  var db = steps.dataset.db;
  var list = sessionStorage.getItem("list:" + db);
  if (list) document.getElementById("back").href = list;
  var order = JSON.parse(sessionStorage.getItem("order:" + db) || "[]");
  var i = order.indexOf(steps.dataset.record);
  if (i < 0) return;          // not from the list: keep the links by site name
  function link(id, record) {
    var a = document.getElementById(id);
    if (record) a.href = steps.dataset.url.replace(/0$/, record);
    else a.removeAttribute("href");
  }
  link("previous", order[i - 1]);
  link("next", order[i + 1]);
  document.getElementById("position").textContent = (i + 1) + " of " + order.length;
})();
