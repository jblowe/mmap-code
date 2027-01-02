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
  if (list) document.querySelectorAll("a.back").forEach(function (a) { a.href = list; });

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
  form.querySelectorAll("button.remove").forEach(function (b) {
    b.addEventListener("click", function (e) {
      if (!confirm(b.textContent.trim() + " from this story? Anything else you have edited is saved too. " +
                   "A person in no other story is deleted for good.")) e.preventDefault();
    });
  });
  // the Lao name box shows the name of whichever village is picked
  var village = form.querySelector('select[name="Village_ID"]');
  var lao = form.querySelector('input[name="Village_Lo"]');
  if (village && lao) village.addEventListener("change", function () {
    lao.value = village.options[village.selectedIndex].dataset.lo || "";
    dirty = true;
  });

  form.addEventListener("input", function (e) {
    if (e.target.tagName === "SELECT") return;
    dirty = true;
    var row = e.target.tagName === "TEXTAREA" && e.target.closest("tr");
    if (row) fit(row);
  });
  form.addEventListener("submit", function () { dirty = false; });
  window.addEventListener("beforeunload", function (e) {
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });

  // Write all stories to Box: start it, then ask how far it has got.
  var box = form.querySelector(".savebar[data-export]");
  if (!box) return;
  var button = box.querySelector("button.export");
  var bar = box.querySelector("progress");
  var said = box.querySelector("span");
  var watching = false;

  function show(s) {
    watching = s.running;
    button.disabled = s.running;
    bar.hidden = !s.running;
    bar.max = s.total || 1;
    bar.value = s.done;
    said.className = s.error ? "failed" : "";
    if (s.running) {
      said.textContent = s.total ? s.done + " of " + s.total + ": " + s.name : "Reading the stories\u2026";
    } else if (s.error) {
      said.textContent = "Stopped after " + s.done + " of " + s.total + ". " + s.error;
    } else if (s.finished) {
      said.textContent = "Wrote " + s.done + " files to Box, " + s.finished + " (Laos time).";
    } else said.textContent = "";
    if (s.running) setTimeout(function () { ask("GET"); }, 1000);
  }
  function ask(method) {
    var options = { method: method, credentials: "same-origin" };
    if (method === "POST") options.body = new URLSearchParams({ csrf: form.elements.csrf.value });
    fetch(box.dataset.export, options).then(function (r) {
      // an ended sign-in answers with a page instead
      if (!r.ok || (r.headers.get("content-type") || "").indexOf("json") < 0) throw new Error();
      return r.json();
    }).then(show).catch(function () {
      button.disabled = false;
      bar.hidden = true;
      said.className = "failed";
      said.textContent = watching || method === "POST"
        ? "No answer. Reload the page to see how far it got; you may need to sign in again." : "";
    });
  }
  button.addEventListener("click", function () {
    if (dirty) { alert("Save your changes first: the export uses what is saved."); return; }
    if (!confirm("Write every story to Box? Files already in SiteStoriesExported are replaced.")) return;
    button.disabled = true;
    ask("POST");
  });
  ask("GET");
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

// Keep a copy of what is being saved, in case the sign-in has ended meanwhile.
(function () {
  var form = document.getElementById("site-form") || document.getElementById("story-form");
  if (!form) return;
  var key = "draft:" + document.body.dataset.path;

  function controls() {
    var by = {};
    Array.from(form.elements).forEach(function (e) {
      if (!e.name || e.type === "hidden" || e.tagName === "BUTTON" || e.name.indexOf("who-") === 0) return;
      (by[e.name] = by[e.name] || []).push(e);
    });
    return by;
  }
  // a field's value as text, either as the page came or as it is now
  function state(list, asLoaded) {
    return JSON.stringify(list.map(function (e) {
      if (e.type === "checkbox" || e.type === "radio") return asLoaded ? e.defaultChecked : e.checked;
      if (e.tagName === "SELECT") {
        return Array.from(e.options).filter(function (o) { return asLoaded ? o.defaultSelected : o.selected; })
          .map(function (o) { return o.value; });
      }
      return asLoaded ? e.defaultValue : e.value;
    }));
  }
  function apply(list, saved) {
    JSON.parse(saved).forEach(function (v, i) {
      var e = list[i];
      if (!e) return;
      if (e.type === "checkbox" || e.type === "radio") e.checked = v;
      else if (e.tagName === "SELECT") {
        if (v.length) Array.from(e.options).forEach(function (o) { o.selected = v.indexOf(o.value) >= 0; });
      } else e.value = v;
    });
    list[0].dispatchEvent(new Event("input", { bubbles: true }));
  }

  var draft = JSON.parse(sessionStorage.getItem(key) || "null");
  sessionStorage.removeItem(key);
  if (draft && document.body.dataset.restore) {
    var by = controls(), lost = [];
    Object.keys(draft).forEach(function (name) {
      var list = by[name], d = draft[name];
      if (list && state(list, true) === d.base) apply(list, d.value);
      else if (!list || state(list, true) !== d.value) lost.push(name + ": " + d.value);
    });
    var note = document.createElement("p");
    note.className = "flash warn";
    note.textContent = "Your unsaved changes were put back. Check them and press Save." +
      (lost.length ? "\nThese had been changed by someone else, so they were left alone. Your text was:\n" +
                     lost.join("\n") : "");
    form.parentNode.insertBefore(note, form);
  }

  form.addEventListener("submit", function () {
    var by = controls(), changed = {};
    Object.keys(by).forEach(function (name) {
      var base = state(by[name], true), value = state(by[name], false);
      if (base !== value) changed[name] = { base: base, value: value };
    });
    sessionStorage.setItem(key, JSON.stringify(changed));
  });
})();
