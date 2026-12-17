// Site search on the Pagefind index (built in CI). Searches both languages.
const root = document.getElementById("search");
const input = root.querySelector("input");
const out = root.querySelector(".search-results");
const status = root.querySelector(".search-status");
const { base, other, lang } = root.dataset;
let section = "";
let pf = null;

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function load() {
  try {
    pf = await import(base + "pagefind.js");
    await pf.options({ excerptLength: 26 });
    if (other) { try { await pf.mergeIndex(new URL(base, location.origin).href, { language: other }); } catch (e) { /* only one language indexed */ } }
  } catch (e) {
    status.textContent = root.dataset.msgUnavailable;
  }
}

async function run() {
  const q = input.value.trim();
  const url = new URL(location.href);
  q ? url.searchParams.set("q", q) : url.searchParams.delete("q");
  history.replaceState(null, "", url);
  if (!pf || !q) { out.innerHTML = ""; status.textContent = pf || !q ? "" : status.textContent; return; }
  const res = await pf.debouncedSearch(q, section ? { filters: { section } } : {}, 200);
  if (res === null) return; // superseded by a newer keystroke
  const items = await Promise.all(res.results.slice(0, 25).map((r) => r.data()));
  status.textContent = items.length ? root.dataset.msgCount.replace("{n}", res.results.length) : root.dataset.msgNone;
  out.innerHTML = items.map((d) => {
    const l = d.meta.lang && d.meta.lang !== lang ? ` <span class="lang-badge">${esc(d.meta.lang.toUpperCase())}</span>` : "";
    return `<li class="search-hit"><a href="${esc(d.url)}">${esc(d.meta.title || d.url)}</a>${l}<p class="search-excerpt">${d.excerpt}</p></li>`;
  }).join("");
}

root.querySelectorAll(".search-filters button").forEach((b) => b.addEventListener("click", () => {
  section = b.dataset.section;
  root.querySelectorAll(".search-filters button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  run();
}));
input.addEventListener("input", run);

const q0 = new URL(location.href).searchParams.get("q");
if (q0) input.value = q0;
await load();
if (input.value) run();
