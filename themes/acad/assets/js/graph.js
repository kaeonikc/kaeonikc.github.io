// Knowledge map: small canvas force-graph, no dependencies.
// Reads <script id="map-data" type="application/json">{nodes, links}</script> and draws into #map.
// Used by the public /map/ page and by `web map --open` (private, with drafts and ideas).
(function () {
  var box = document.getElementById("map"), dataEl = document.getElementById("map-data");
  if (!box || !dataEl) return;
  var data = JSON.parse(dataEl.textContent), base = box.dataset.base || "";
  var css = getComputedStyle(document.documentElement);
  function v(name, fb) { var x = css.getPropertyValue(name).trim(); return x || fb; }
  var C = { accent: v("--accent", "#2d5bb9"), heading: v("--heading", "#2b2d33"), muted: v("--muted", "#5b616e"),
            rule: v("--rule", "#e3e5ea"), bg: v("--bg", "#ffffff"), text: v("--text", "#1f2328") };
  var canvas = document.createElement("canvas"); box.appendChild(canvas);
  var ctx = canvas.getContext("2d"), dpr = window.devicePixelRatio || 1, W = 0, H = 0;
  var byId = {}, nodes = data.nodes.map(function (n, i) {
    var a = i * 2.39996;      // golden-angle spiral start: stable, readable first frame
    var o = Object.assign({ x: Math.cos(a) * 12 * Math.sqrt(i + 1), y: Math.sin(a) * 12 * Math.sqrt(i + 1), vx: 0, vy: 0 }, n);
    byId[n.id] = o; return o;
  });
  var links = data.links.filter(function (l) { return byId[l.source] && byId[l.target]; })
                        .map(function (l) { return { s: byId[l.source], t: byId[l.target], kind: l.kind }; });
  var nb = {}; links.forEach(function (l) { (nb[l.s.id] = nb[l.s.id] || []).push(l.t); (nb[l.t.id] = nb[l.t.id] || []).push(l.s); });
  var view = { x: 0, y: 0, k: 1 }, hover = null, drag = null, pan = null, query = "", alpha = 1;
  var running = false;
  function loop() { tick(); draw(); if (alpha > 0.021 || drag) requestAnimationFrame(loop); else running = false; }
  function start() { if (!running) { running = true; requestAnimationFrame(loop); } }
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  function radius(n) { return n.kind === "topic" ? 9 : n.kind === "idea" ? 3.5 : 5.5 + Math.min(4, (nb[n.id] || []).length * 0.6); }
  function resize() {
    var r = box.getBoundingClientRect(); W = r.width; H = r.height;
    canvas.width = W * dpr; canvas.height = H * dpr; canvas.style.width = W + "px"; canvas.style.height = H + "px";
    draw();
  }
  function tick() {
    var i, j, a, b, dx, dy, d2, f;
    for (i = 0; i < nodes.length; i++) {            // repulsion
      a = nodes[i];
      for (j = i + 1; j < nodes.length; j++) {
        b = nodes[j]; dx = a.x - b.x; dy = a.y - b.y; d2 = dx * dx + dy * dy + 0.01;
        if (d2 > 90000) continue;
        f = 900 / d2; a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f;
      }
    }
    links.forEach(function (l) {                      // springs
      var L = l.kind === "member" ? 55 : 85, dx = l.t.x - l.s.x, dy = l.t.y - l.s.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
      var f = (d - L) / d * (l.kind === "member" ? 0.04 : 0.025);
      l.s.vx += dx * f; l.s.vy += dy * f; l.t.vx -= dx * f; l.t.vy -= dy * f;
    });
    nodes.forEach(function (n) {                      // gravity, damping
      n.vx -= n.x * 0.004; n.vy -= n.y * 0.004;
      if (n !== drag) { n.x += n.vx * alpha; n.y += n.vy * alpha; }
      n.vx *= 0.6; n.vy *= 0.6;
    });
    alpha = Math.max(0.02, alpha * 0.985);
  }
  function toScreen(n) { return { x: (n.x - view.x) * view.k + W / 2, y: (n.y - view.y) * view.k + H / 2 }; }
  function toWorld(px, py) { return { x: (px - W / 2) / view.k + view.x, y: (py - H / 2) / view.k + view.y }; }
  function match(n) { return query && n.title.toLowerCase().indexOf(query) >= 0; }
  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    var focus = hover ? [hover].concat(nb[hover.id] || []) : null;
    links.forEach(function (l) {
      var a = toScreen(l.s), b = toScreen(l.t), on = focus && (l.s === hover || l.t === hover);
      ctx.strokeStyle = on ? C.accent : C.rule; ctx.lineWidth = on ? 1.6 : (l.kind === "member" ? 0.6 : 1);
      ctx.setLineDash(l.kind === "member" ? [2, 3] : []);
      ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    });
    ctx.setLineDash([]);
    nodes.forEach(function (n) {
      var p = toScreen(n), r = radius(n) * Math.max(0.7, Math.min(1.6, view.k)), dim = focus && focus.indexOf(n) < 0;
      ctx.globalAlpha = dim ? 0.25 : 1;
      ctx.beginPath();
      if (n.kind === "topic") { ctx.moveTo(p.x, p.y - r); ctx.lineTo(p.x + r, p.y); ctx.lineTo(p.x, p.y + r); ctx.lineTo(p.x - r, p.y); ctx.closePath(); }
      else ctx.arc(p.x, p.y, r, 0, 6.2832);
      if (n.kind === "topic") { ctx.fillStyle = C.heading; ctx.fill(); }
      else if (n.status === "published") { ctx.fillStyle = n.kind === "post" ? C.muted : C.accent; ctx.fill(); }
      else { ctx.fillStyle = C.bg; ctx.fill(); ctx.strokeStyle = n.kind === "idea" ? C.muted : C.accent; ctx.lineWidth = 1.4;
             if (n.kind === "idea") ctx.setLineDash([2, 2]); ctx.stroke(); ctx.setLineDash([]); }
      if (match(n)) { ctx.strokeStyle = "#c0392b"; ctx.lineWidth = 2.5; ctx.beginPath(); ctx.arc(p.x, p.y, r + 4, 0, 6.2832); ctx.stroke(); }
      var label = n.kind === "topic" || n === hover || (focus && !dim) || match(n) || view.k > 1.6 || nodes.length <= 40;
      if (label) {
        ctx.font = (n.kind === "topic" ? "600 13px " : "12px ") + v("--font-body", "system-ui, sans-serif");
        ctx.fillStyle = n.kind === "topic" ? C.heading : C.text; ctx.textAlign = "center";
        ctx.fillText(n.title.length > 42 ? n.title.slice(0, 40) + "…" : n.title, p.x, p.y - r - 5);
      }
      ctx.globalAlpha = 1;
    });
  }
  function pick(px, py) {
    var best = null, bd = 14;
    nodes.forEach(function (n) { var p = toScreen(n), d = Math.hypot(p.x - px, p.y - py); if (d < bd) { bd = d; best = n; } });
    return best;
  }
  function pos(e) { var r = canvas.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
  var moved = false;
  canvas.addEventListener("pointerdown", function (e) {
    var p = pos(e); moved = false; drag = pick(p.x, p.y); canvas.setPointerCapture(e.pointerId);
    if (!drag) pan = { x: p.x, y: p.y, vx: view.x, vy: view.y };
  });
  canvas.addEventListener("pointermove", function (e) {
    var p = pos(e);
    if (drag) { var w = toWorld(p.x, p.y); drag.x = w.x; drag.y = w.y; moved = true; alpha = Math.max(alpha, 0.3); start(); }
    else if (pan) { view.x = pan.vx - (p.x - pan.x) / view.k; view.y = pan.vy - (p.y - pan.y) / view.k; moved = true; draw(); }
    else { var h = pick(p.x, p.y); if (h !== hover) { hover = h; canvas.style.cursor = h && h.url ? "pointer" : "grab"; draw(); } }
  });
  canvas.addEventListener("pointerup", function () {
    if (drag && !moved && drag.url) location.href = base + drag.url;
    drag = null; pan = null;
  });
  canvas.addEventListener("wheel", function (e) {
    e.preventDefault(); var p = pos(e), before = toWorld(p.x, p.y);
    view.k = Math.max(0.25, Math.min(4, view.k * (e.deltaY < 0 ? 1.12 : 0.89)));
    var after = toWorld(p.x, p.y); view.x += before.x - after.x; view.y += before.y - after.y; draw();
  }, { passive: false });
  var search = document.getElementById("map-search");
  if (search) search.addEventListener("input", function () {
    query = search.value.trim().toLowerCase();
    var first = nodes.filter(match)[0]; if (first) { view.x = first.x; view.y = first.y; view.k = Math.max(view.k, 1.4); }
    draw();
  });
  function fit() {
    if (!nodes.length) return;
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    nodes.forEach(function (n) { x0 = Math.min(x0, n.x); y0 = Math.min(y0, n.y); x1 = Math.max(x1, n.x); y1 = Math.max(y1, n.y); });
    view.x = (x0 + x1) / 2; view.y = (y0 + y1) / 2;
    view.k = Math.max(0.3, Math.min(2.2, Math.min((W - 80) / (x1 - x0 || 1), (H - 80) / (y1 - y0 || 1))));
  }
  window.addEventListener("resize", function () { resize(); fit(); draw(); });
  resize();
  var pre = Math.min(300, Math.ceil(60000 / Math.max(1, nodes.length)));   // settle before the first frame
  for (var i = 0; i < pre; i++) tick();
  alpha = reduce ? 0.02 : 0.15;
  fit(); draw();
  if (!reduce) start();
})();
