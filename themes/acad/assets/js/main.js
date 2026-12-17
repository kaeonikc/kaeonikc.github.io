// acad theme: dark-mode toggle and copy buttons. No dependencies.
(function () {
  var root = document.documentElement;
  document.addEventListener("click", function (e) {
    if (!e.target.closest(".theme-toggle")) return;
    var t = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = t;
    try { localStorage.setItem("theme", t); } catch (err) {}
  });
  // Footnotes -> margin sidenotes (shown by CSS only on wide screens; footnotes remain for narrow/print).
  function sidenotes() {
    var art = document.querySelector(".article");
    if (!art || art.dataset.sidenotes === "off") return;
    var refs = art.querySelectorAll(".content a.footnote-ref");
    if (!refs.length) return;
    refs.forEach(function (a) {
      var id = decodeURIComponent(a.getAttribute("href").slice(1));
      var li = document.getElementById(id);
      if (!li) return;
      var note = document.createElement("span");
      note.className = "sidenote"; note.setAttribute("role", "note");
      var num = document.createElement("span");
      num.className = "sidenote-num"; num.textContent = a.textContent;
      note.appendChild(num);
      li.querySelectorAll(":scope > p").forEach(function (p, i) {
        var part = p.cloneNode(true);
        part.querySelectorAll(".footnote-backref").forEach(function (b) { b.remove(); });
        var span = document.createElement("span");
        span.className = "sidenote-p"; span.innerHTML = part.innerHTML;
        note.appendChild(span);
      });
      var sup = a.closest("sup") || a;
      sup.insertAdjacentElement("afterend", note);
    });
    art.classList.add("has-sidenotes");
  }
  // "/" opens search (or focuses it on the search page)
  document.addEventListener("keydown", function (e) {
    if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
    var t = e.target;
    if (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName))) return;
    var box = document.getElementById("search-input");
    e.preventDefault();
    if (box) { box.focus(); box.select(); return; }
    var link = document.querySelector(".search-link");
    if (link) location.href = link.href;
  });
  // giscus: load when the comments come near the viewport; follow the light/dark toggle
  function giscusTheme() { return root.dataset.theme === "dark" ? "dark" : "light"; }
  function comments() {
    var m = document.querySelector(".giscus-mount");
    if (!m) return;
    var load = function () {
      var s = document.createElement("script");
      s.src = "https://giscus.app/client.js"; s.async = true; s.crossOrigin = "anonymous";
      var a = { repo: m.dataset.repo, "repo-id": m.dataset.repoId, category: m.dataset.category, "category-id": m.dataset.categoryId,
        mapping: "specific", term: m.dataset.term, strict: "1", "reactions-enabled": "1", "emit-metadata": "0",
        "input-position": "bottom", theme: giscusTheme(), lang: m.dataset.lang, loading: "lazy" };
      Object.keys(a).forEach(function (k) { s.setAttribute("data-" + k, a[k]); });
      m.appendChild(s);
    };
    if (!("IntersectionObserver" in window)) return load();
    var io = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { io.disconnect(); load(); } }, { rootMargin: "600px" });
    io.observe(m);
  }
  new MutationObserver(function () {
    var f = document.querySelector("iframe.giscus-frame");
    if (f) f.contentWindow.postMessage({ giscus: { setConfig: { theme: giscusTheme() } } }, "https://giscus.app");
  }).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
  document.addEventListener("DOMContentLoaded", function () {
    sidenotes();
    comments();
    var th = root.lang === "th";
    document.querySelectorAll("pre > code").forEach(function (code) {
      var b = document.createElement("button");
      b.className = "copy-btn"; b.type = "button"; b.textContent = th ? "คัดลอก" : "Copy";
      b.addEventListener("click", function () {
        navigator.clipboard.writeText(code.innerText).then(function () {
          b.textContent = th ? "คัดลอกแล้ว" : "Copied";
          setTimeout(function () { b.textContent = th ? "คัดลอก" : "Copy"; }, 1500);
        });
      });
      code.parentNode.appendChild(b);
    });
  });
})();
