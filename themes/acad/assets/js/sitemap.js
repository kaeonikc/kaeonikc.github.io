/* Whole-site map: a radial tree (Home in the centre, menu sections, topics, notes, ideas) with dashed
   curves for links between notes. No libraries. Data: <script id="map-data" type="application/json">
   {nodes:[{id,label,kind,status,url,ref,parent}], links:[{source,target}]}. Used by `web map` (a local
   file) and the private /map/ page. Drag to pan, wheel/pinch to zoom, hover to see links, click to open. */
(function () {
  var box = document.getElementById("map"), src = document.getElementById("map-data");
  if (!box || !src) return;
  var data = JSON.parse(src.textContent), base = box.getAttribute("data-base") || "";
  var cv = document.createElement("canvas"), ctx = cv.getContext("2d");
  box.appendChild(cv);
  var tip = document.createElement("div");
  tip.className = "map-tip"; tip.hidden = true; box.appendChild(tip);

  // ---- tree + radial layout
  var byId = {}, root = null;
  data.nodes.forEach(function (n) { n.children = []; byId[n.id] = n; });
  data.nodes.forEach(function (n) {
    var p = n.parent && byId[n.parent];
    if (p) p.children.push(n); else if (!root) root = n;
  });
  if (!root) return;
  var weight = function (n) { return n.kind === "idea" ? 0.6 : 1; };
  (function leaves(n) { n.leaves = n.children.length ? n.children.reduce(function (s, c) { return s + leaves(c); }, 0) : weight(n); return n.leaves; })(root);
  var RING = [0, 150, 270, 380, 470, 550];
  (function place(n, a0, a1, d) {
    n.depth = d; n.angle = (a0 + a1) / 2;
    var r = RING[Math.min(d, RING.length - 1)] + (d >= RING.length ? (d - RING.length + 1) * 80 : 0);
    n.x = r * Math.cos(n.angle); n.y = r * Math.sin(n.angle);
    // the first ring shares the circle more evenly (big sections do not squeeze the small ones)
    var w = function (c) { return d === 0 ? Math.pow(c.leaves, 0.55) : c.leaves; };
    var tot = n.children.reduce(function (t, c) { return t + w(c); }, 0), a = a0;
    n.children.forEach(function (c) { var span = (a1 - a0) * w(c) / tot; place(c, a, a + span, d + 1); a += span; });
  })(root, -Math.PI / 2, Math.PI * 1.5, 0);
  var links = (data.links || []).map(function (l) { return { s: byId[l.source], t: byId[l.target] }; })
    .filter(function (l) { return l.s && l.t; });
  links.forEach(function (l) { (l.s.out = l.s.out || []).push(l.t); (l.t.inn = l.t.inn || []).push(l.s); });

  // ---- colours from the theme (light/dark)
  var C = {};
  function colours() {
    var cs = getComputedStyle(document.documentElement), v = function (k, d) { return (cs.getPropertyValue(k) || "").trim() || d; };
    C = { bg: v("--bg", "#fff"), text: v("--text", "#1f2328"), muted: v("--muted", "#5b616e"), rule: v("--rule", "#e3e5ea"),
          accent: v("--accent", "#2d5bb9"), warn: v("--warn", "#8a5300"), danger: v("--danger", "#b42318"), surface: v("--surface", "#eef2fb") };
  }
  colours();
  var SIZE = { home: 11, section: 8, topic: 6.5, note: 4.5, page: 4.5, idea: 3.5 };
  function fill(n) {
    if (n.status === "idea") return null;
    if (n.status === "missing") return C.danger;
    if (n.status === "hidden" || n.status === "empty") return C.rule;
    if (n.status === "draft" || n.status === "preview") return C.warn;
    return n.kind === "home" || n.kind === "section" ? C.text : C.accent;
  }

  // ---- view
  var k = 1, tx = 0, ty = 0, W = 0, H = 0, dpr = 1, hover = null, query = "", dirty = true;
  function fit() {
    var xs = data.nodes.map(function (n) { return n.x; }), ys = data.nodes.map(function (n) { return n.y; });
    var x0 = Math.min.apply(0, xs) - 90, x1 = Math.max.apply(0, xs) + 90, y0 = Math.min.apply(0, ys) - 40, y1 = Math.max.apply(0, ys) + 40;
    k = Math.min(W / (x1 - x0), H / (y1 - y0), 2.2);
    tx = W / 2 - k * (x0 + x1) / 2; ty = H / 2 - k * (y0 + y1) / 2;
  }
  function resize() {
    dpr = window.devicePixelRatio || 1; W = box.clientWidth; H = box.clientHeight;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px";
    dirty = true;
  }
  var near = function (n) { return hover && (n === hover || (hover.out || []).indexOf(n) >= 0 || (hover.inn || []).indexOf(n) >= 0 || n === hover.parentNode); };
  function matches(n) { return query && (n.label.toLowerCase().indexOf(query) >= 0 || (n.ref || "").toLowerCase() === query); }

  function draw() {
    dirty = false;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = C.bg; ctx.fillRect(0, 0, W, H);
    ctx.setTransform(dpr * k, 0, 0, dpr * k, dpr * tx, dpr * ty);
    var lw = 1 / k;
    // rings
    ctx.strokeStyle = C.rule; ctx.lineWidth = lw; ctx.setLineDash([2 / k, 6 / k]);
    [1, 2, 3].forEach(function (d) { ctx.beginPath(); ctx.arc(0, 0, RING[d], 0, Math.PI * 2); ctx.stroke(); });
    ctx.setLineDash([]);
    // tree edges
    data.nodes.forEach(function (n) {
      n.children.forEach(function (c) {
        ctx.globalAlpha = hover ? (near(c) && near(n) ? 0.9 : 0.15) : 0.55;
        ctx.strokeStyle = C.muted; ctx.lineWidth = (n.depth === 0 ? 1.4 : 1) * lw;
        ctx.beginPath(); ctx.moveTo(n.x, n.y);
        var rm = (Math.hypot(n.x, n.y) + Math.hypot(c.x, c.y)) / 2;      // radial link: leave and arrive along the rays
        if (n.depth === 0) ctx.lineTo(c.x, c.y);
        else ctx.bezierCurveTo(rm * Math.cos(n.angle), rm * Math.sin(n.angle), rm * Math.cos(c.angle), rm * Math.sin(c.angle), c.x, c.y);
        ctx.stroke();
      });
    });
    // links between notes: dashed curves bending towards the centre
    ctx.setLineDash([5 / k, 4 / k]);
    links.forEach(function (l) {
      var on = hover && (l.s === hover || l.t === hover);
      ctx.globalAlpha = hover ? (on ? 1 : 0.08) : 0.5;
      ctx.strokeStyle = C.accent; ctx.lineWidth = (on ? 2 : 1.2) * lw;
      ctx.beginPath(); ctx.moveTo(l.s.x, l.s.y);
      ctx.quadraticCurveTo((l.s.x + l.t.x) * 0.25, (l.s.y + l.t.y) * 0.25, l.t.x, l.t.y); ctx.stroke();
    });
    ctx.setLineDash([]); ctx.globalAlpha = 1;
    // nodes
    data.nodes.forEach(function (n) {
      var r = (SIZE[n.kind] || 4) * Math.max(0.7, Math.min(1.6, 1 + ((n.out || []).length + (n.inn || []).length) * 0.12)) / Math.sqrt(k) * (k < 1 ? 1 : 1);
      var f = fill(n), m = matches(n);
      ctx.globalAlpha = hover && !near(n) ? 0.25 : 1;
      ctx.beginPath(); ctx.arc(n.x, n.y, r, 0, Math.PI * 2);
      if (f) { ctx.fillStyle = f; ctx.fill(); }
      ctx.lineWidth = (m || n === hover ? 2.5 : 1.2) * lw; ctx.strokeStyle = m ? C.danger : (f ? C.bg : C.muted); ctx.stroke();
      if (n.kind === "topic") { ctx.strokeStyle = C.accent; ctx.lineWidth = 1.2 * lw; ctx.beginPath(); ctx.arc(n.x, n.y, r + 2.5 / k, 0, Math.PI * 2); ctx.stroke(); }
    });
    // labels (constant screen size)
    data.nodes.forEach(function (n) {
      var small = data.nodes.length <= 90;                 // a small site: every label fits
      var show = n.depth <= 2 || near(n) || matches(n) || small || (k > 1.3 && n.kind !== "idea") || k > 2.2;
      if (!show) return;
      var fs = (n.kind === "home" ? 14 : n.kind === "section" ? 13 : n.kind === "topic" ? 12.5 : 11.5) / k;
      ctx.globalAlpha = hover && !near(n) ? 0.3 : 1;
      ctx.font = (n.depth <= 1 ? "600 " : n.kind === "idea" ? "italic " : "") + fs + "px system-ui, sans-serif";
      ctx.fillStyle = n.kind === "idea" ? C.muted : C.text;
      var out = n.depth === 0 ? 0 : 1, c = Math.cos(n.angle), s = Math.sin(n.angle);
      var gap = ((SIZE[n.kind] || 4) + 5) / k;
      var lx = n.x + out * c * gap, ly = n.y + out * s * gap;
      ctx.textAlign = n.depth === 0 ? "center" : (c < -0.2 ? "right" : c > 0.2 ? "left" : "center");
      ctx.textBaseline = n.depth === 0 ? "top" : (s > 0.5 ? "top" : s < -0.5 ? "bottom" : "middle");
      var text = (n.ref ? n.ref + "  " : "") + n.label;
      ctx.lineWidth = 3 / k; ctx.strokeStyle = C.bg; ctx.strokeText(text, lx, n.depth === 0 ? n.y + gap : ly);
      ctx.fillText(text, lx, n.depth === 0 ? n.y + gap : ly);
    });
    ctx.globalAlpha = 1;
  }
  function loop() { if (dirty) draw(); requestAnimationFrame(loop); }

  // ---- interaction
  var drag = null, moved = false;
  function toWorld(ex, ey) { var b = cv.getBoundingClientRect(); return [(ex - b.left - tx) / k, (ey - b.top - ty) / k]; }
  function pick(ex, ey) {
    var p = toWorld(ex, ey), best = null, bd = 14 / k;
    data.nodes.forEach(function (n) { var d = Math.hypot(n.x - p[0], n.y - p[1]); if (d < bd) { bd = d; best = n; } });
    return best;
  }
  data.nodes.forEach(function (n) { n.children.forEach(function (c) { c.parentNode = n; }); });
  cv.addEventListener("pointerdown", function (e) { drag = [e.clientX, e.clientY, tx, ty]; moved = false; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", function (e) {
    if (drag) {
      if (Math.abs(e.clientX - drag[0]) + Math.abs(e.clientY - drag[1]) > 3) moved = true;
      tx = drag[2] + e.clientX - drag[0]; ty = drag[3] + e.clientY - drag[1]; dirty = true; return;
    }
    var n = pick(e.clientX, e.clientY);
    if (n !== hover) { hover = n; dirty = true; }
    if (n) {
      var b = box.getBoundingClientRect();
      var st = { live: "live", draft: "draft", idea: "idea (not written yet)", preview: "preview only", hidden: "hidden", empty: "empty", missing: "no note with this name" }[n.status] || n.status || "";
      tip.innerHTML = "";
      var h = document.createElement("strong"); h.textContent = n.label; tip.appendChild(h);
      var m = document.createElement("div"); m.textContent = [n.kind, st, n.ref ? "web " + n.ref : "", n.url || ""].filter(Boolean).join(" · "); tip.appendChild(m);
      if ((n.out || []).length || (n.inn || []).length) { var l = document.createElement("div"); l.textContent = "links: " + (n.out || []).length + " out · " + (n.inn || []).length + " in"; tip.appendChild(l); }
      tip.style.left = (e.clientX - b.left + 14) + "px"; tip.style.top = (e.clientY - b.top + 14) + "px"; tip.hidden = false;
      cv.style.cursor = n.url ? "pointer" : "default";
    } else { tip.hidden = true; cv.style.cursor = "grab"; }
  });
  cv.addEventListener("pointerup", function (e) {
    var wasDrag = drag && moved; drag = null;
    if (wasDrag) return;
    var n = pick(e.clientX, e.clientY);
    if (n && n.url) window.open(base + n.url, "_blank", "noopener");
  });
  cv.addEventListener("pointerleave", function () { hover = null; tip.hidden = true; dirty = true; });
  cv.addEventListener("wheel", function (e) {
    e.preventDefault();
    var b = cv.getBoundingClientRect(), mx = e.clientX - b.left, my = e.clientY - b.top;
    var f = Math.exp(-e.deltaY * 0.0015), nk = Math.max(0.2, Math.min(8, k * f));
    tx = mx - (mx - tx) * nk / k; ty = my - (my - ty) * nk / k; k = nk; dirty = true;
  }, { passive: false });
  cv.addEventListener("dblclick", function () { fit(); dirty = true; });
  var q = document.getElementById("map-search");
  if (q) q.addEventListener("input", function () { query = q.value.trim().toLowerCase(); dirty = true; });
  window.addEventListener("resize", function () { resize(); fit(); });
  new MutationObserver(function () { colours(); dirty = true; }).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  if (window.matchMedia) window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", function () { colours(); dirty = true; });
  resize(); fit(); loop();
})();
