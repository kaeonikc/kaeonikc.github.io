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
  document.addEventListener("DOMContentLoaded", function () {
    sidenotes();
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
