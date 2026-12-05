/* PM design reference only. Shows the intended rendering with a real data sample (mock-data.js).
   Codex re-implements this inside site/app.js against the real site data; do not ship this file. */
const M = window.MOCK;
const nz = new Intl.NumberFormat("en-NZ");
const pct = (x, d = 1) => `${x.toFixed(d)}%`;
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

function fmtDelay(s) {
  if (s === null || s === undefined) return "";
  const v = Math.round(s);
  if (v === 0) return "on schedule";
  const a = Math.abs(v);
  return `${Math.floor(a / 60)}:${String(a % 60).padStart(2, "0")} ${v < 0 ? "early" : "late"}`;
}
const cls = (s) => (s < -60 ? "early" : s > 300 ? "late" : "ontime");

/* One tooltip for the page. Enhancement only: every value is also in a table view. */
function bindTips() {
  const tip = $(".tip");
  const show = (el, x, y) => {
    tip.innerHTML = el.dataset.tip;
    tip.style.display = "block";
    const r = tip.getBoundingClientRect();
    tip.style.left = `${Math.min(x + 12, innerWidth - r.width - 8)}px`;
    tip.style.top = `${Math.max(8, y - r.height - 12)}px`;
  };
  $$("[data-tip]").forEach((el) => {
    if (!el.hasAttribute("tabindex")) el.tabIndex = 0;
    el.addEventListener("mousemove", (e) => show(el, e.clientX, e.clientY));
    el.addEventListener("focus", () => { const r = el.getBoundingClientRect(); show(el, r.left, r.top); });
    ["mouseleave", "blur"].forEach((ev) => el.addEventListener(ev, () => (tip.style.display = "none")));
  });
}

const BINS = [
  ["early_more_than_5_minutes", "More than 5 min early", "--early-2", "early"],
  ["early_5_to_1_minutes", "1–5 min early", "--early-1", "early"],
  ["on_time_-1_to_+5_minutes", "On time", "--ontime", "ontime"],
  ["late_5_to_15_minutes", "5–15 min late", "--late-1", "late"],
  ["late_15_to_30_minutes", "15–30 min late", "--late-2", "late"],
  ["late_more_than_30_minutes", "More than 30 min late", "--late-3", "late"],
];
const PERIODS = [
  ["AM peak", "AM peak", "6–9 am"],
  ["Interpeak", "Interpeak", "9 am–3 pm"],
  ["PM peak", "PM peak", "3–7 pm"],
  ["Evening/overnight", "Evening", "7 pm–6 am"],
];
const TRAINS = new Set(["S-C-201", "E-W-201", "O-W-201"]); // mockup shortcut; the build uses GTFS route_type

function strip(value, lo = 40, hi = 100) {
  const x = Math.max(0, Math.min(100, ((value - lo) / (hi - lo)) * 100));
  return `<div class="strip" aria-hidden="true"><i style="left:${x}%"></i></div>`;
}

function renderHome() {
  const d = M.dist;
  const total = BINS.reduce((a, b) => a + d[b[0]], 0);
  const share = (k) => (100 * d[k]) / total;
  $$('[data-k="observed"]').forEach((el) => (el.textContent = nz.format(total)));
  const c = M.collection;
  $$('[data-k="collected"]').forEach((el) => (el.textContent = `${nz.format(c.received)} of ${nz.format(c.planned)} (${pct((100 * c.received) / c.planned)})`));

  // Figure 1 — grouped direct labels, six segments with 2px gaps
  const grp = { early: 0, ontime: 0, late: 0 };
  BINS.forEach(([k, , , g]) => (grp[g] += share(k)));
  $(".dist-groups").innerHTML =
    `<div style="flex:0 0 ${grp.early}%"><b>${pct(grp.early)}</b>early</div>` +
    `<div style="flex:0 0 ${grp.ontime}%"><b>${pct(grp.ontime)}</b>on time</div>` +
    `<div style="flex:1;border-left:0;border-right:1px solid var(--ink);text-align:right;white-space:nowrap"><b>${pct(grp.late)}</b>late</div>`;
  const bar = $(".dist-bar");
  bar.setAttribute("aria-label", `Early ${pct(grp.early)}, on time ${pct(grp.ontime)}, late ${pct(grp.late)} of ${nz.format(total)} confirmed arrivals`);
  bar.innerHTML = BINS.map(([k, label, color]) =>
    `<span style="flex:${d[k]};background:var(${color})" data-tip="<b>${label}</b><br>${nz.format(d[k])} arrivals · ${pct(share(k))}"></span>`).join("");
  $("#fig-dist .key").innerHTML = BINS.map(([, label, color]) => `<span><i style="background:var(${color})"></i>${label}</span>`).join("");
  $(".dist-table").innerHTML = `<thead><tr><th>Difference from timetable</th><th class="n">Arrivals</th><th class="n">Share</th></tr></thead><tbody>` +
    BINS.map(([k, label]) => `<tr><td>${label}</td><td class="n">${nz.format(d[k])}</td><td class="n">${pct(share(k))}</td></tr>`).join("") + "</tbody>";

  // Figure 2 — dot plot on a 40–100% scale (mockup: summary has only on-time counts per period)
  const per = M.on_time.periods;
  const vals = PERIODS.map(([k]) => per[k].on_time_percent);
  const worst = Math.min(...vals), best = Math.max(...vals);
  const ticks = [40, 50, 60, 70, 80, 90, 100];
  $(".period-rows").innerHTML =
    `<div></div><div style="position:relative;height:16px;font-size:.72rem;color:var(--ink-3)">${ticks.map((t) => `<span style="position:absolute;left:${((t - 40) / 60) * 100}%;transform:translateX(-50%)">${t}%</span>`).join("")}</div><div></div>` +
    PERIODS.map(([k, label, hours]) => {
      const p = per[k], w = p.on_time_percent === worst;
      return `<div class="label${w ? " worst" : ""}">${label}<small>${hours}</small></div>` +
        `<div class="strip" style="width:100%" data-tip="<b>${label}, ${hours}</b><br>${pct(p.on_time_percent)} on time · ${nz.format(p.on_time)} of ${nz.format(p.observed)}"><i style="left:${((p.on_time_percent - 40) / 60) * 100}%;${w ? "background:var(--dot-late)" : ""}"></i></div>` +
        `<div class="value${w ? " worst" : ""}">${pct(p.on_time_percent)}</div>`;
    }).join("");
  $(".period-table").innerHTML = `<thead><tr><th>Time of day</th><th class="n">On time</th><th class="n">Confirmed arrivals</th><th class="n">Share</th></tr></thead><tbody>` +
    PERIODS.map(([k, label, hours]) => `<tr><td>${label} (${hours})</td><td class="n">${nz.format(per[k].on_time)}</td><td class="n">${nz.format(per[k].observed)}</td><td class="n">${pct(per[k].on_time_percent)}</td></tr>`).join("") + "</tbody>";
  const wk = PERIODS.find(([k]) => per[k].on_time_percent === worst), bk = PERIODS.find(([k]) => per[k].on_time_percent === best);
  $(".period-text").textContent = `Between ${wk[2].replace("–", " and ")}, ${pct(worst)} of confirmed arrivals were on time, compared with ${pct(best)} in the ${bk[1].toLowerCase()} (${bk[2]}).`;

  // Figure 3 — neutral magnitude bars. Values: PM recomputation from route files (all timetabled modes); Codex rebuilds bus-only.
  const cov = [["First stop of the trip", 5.7], ["Intermediate stops", 36.7], ["Final stop", 92.0], ["All stops", 37.4]];
  $(".hbars").innerHTML = cov.map(([l, v], i) =>
    `<div${i === 3 ? ' style="font-weight:600"' : ""}>${l}</div><div class="track"><div class="fill" style="width:${v}%${i === 3 ? ";background:var(--ink)" : ""}"></div></div><div class="value">${pct(v)}</div>`).join("");

  // Ranking — complete list, buses then trains for reference
  const rows = [...M.ranking].sort((a, b) => b.on_time - a.on_time);
  const tr = (r) => `<tr><td class="route"><a href="route.html">${esc(r.short)}</a></td><td>${esc(r.endpoints)}</td><td class="n">${pct(r.on_time)}</td><td>${strip(r.on_time, 0, 100)}</td><td class="n">${nz.format(r.n)}</td><td class="n">${pct(r.cov, 0)}</td></tr>`;
  const bus = rows.filter((r) => !TRAINS.has(r.id));
  $(".rank-table tbody").innerHTML = bus.map(tr).join("");
  $(".rank-table.reference tbody").innerHTML = rows.filter((r) => TRAINS.has(r.id)).map(tr).join("");
  $$('[data-k="nbus"]').forEach((el) => (el.textContent = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"][bus.length] || bus.length));
  bindTips();
}

/* Route page: line diagram (stops) × four period columns. Each cell is a tiny number line:
   shaded on-time window (−1 to +5 min), zero tick, median dot, whisker to the 90th percentile. */
const LO = -180, HI = 420; // −3 to +7 min; values beyond are pinned to the edge with an arrow
const xOf = (s) => ((Math.max(LO, Math.min(HI, s)) - LO) / (HI - LO)) * 100;

function splitStop(name) {
  const m = /^Stop ([A-Z0-9]+) (.+)$/.exec(name);
  return m ? { name: m[2], sub: `Stop ${m[1]}` } : { name, sub: "" };
}

function cellSvg(g) {
  const col = `var(--dot-${cls(g.med)})`;
  const x = xOf(g.med), x90 = xOf(g.p90);
  return `<svg viewBox="0 0 100 52" preserveAspectRatio="none" aria-hidden="true">
    <rect x="${xOf(-60)}" y="10" width="${xOf(300) - xOf(-60)}" height="32" fill="var(--band)"/>
    <line x1="${xOf(0)}" x2="${xOf(0)}" y1="10" y2="42" stroke="#c9c9c9" stroke-width="1" vector-effect="non-scaling-stroke"/>
    <line x1="${x}" x2="${x90}" y1="26" y2="26" stroke="${col}" stroke-opacity=".55" stroke-width="2" vector-effect="non-scaling-stroke"/>
  </svg><span class="dot" style="position:absolute;left:calc(${x}% - 6px);top:20px;width:12px;height:12px;border-radius:50%;background:${col};box-shadow:0 0 0 2px #fff"></span>`;
}

function renderRoute() {
  const r = M.route;
  let dirIdx = 0, mobileCol = 0;
  const draw = () => {
    const dir = r.dirs[dirIdx];
    const [from, to] = dir.endpoints.split(" → ");
    $(".route-ends").textContent = `${from} → ${to}`;
    let n = 0, e = 0;
    dir.stops.forEach((s) => Object.values(s.p).forEach((g) => { n += g.n; e += g.e || 0; }));
    $(".route-meta").textContent = `Bus · ${dir.stops.length} stops · ${nz.format(n)} confirmed arrivals this week · ${pct((100 * n) / e)} of scheduled stop visits confirmed`;
    $$(".dir-tabs button").forEach((b, i) => b.setAttribute("aria-pressed", String(i === dirIdx)));
    $$(".period-tabs button").forEach((b, i) => b.setAttribute("aria-pressed", String(i === mobileCol)));

    const head = `<div></div>` + PERIODS.map(([, label, hours], i) =>
      `<div class="colhead${i === mobileCol ? " on" : ""}" data-col="${i}">${label}<small>${hours}</small></div>`).join("");
    const ticks = `<div class="ticks"><span style="left:auto;right:0;transform:none">min vs timetable</span></div>` + PERIODS.map((_, i) =>
      `<div class="ticks${i === mobileCol ? " on" : ""}" data-col="${i}"><span style="left:${xOf(-60)}%">−1</span><span style="left:${xOf(0)}%">0</span><span style="left:${xOf(300)}%">+5</span></div>`).join("");
    const body = dir.stops.map((s) => {
      const nm = splitStop(s.name);
      const role = s.pos === "first" ? "trip start" : s.pos === "last" ? "end of trip" : "";
      const sub = [nm.sub, role].filter(Boolean).join(" · ");
      let row = `<div class="stop ${s.pos}">${esc(nm.name)}${sub ? `<small>${sub}</small>` : ""}</div>`;
      PERIODS.forEach(([k, label, hours], i) => {
        const g = s.p[k];
        const on = i === mobileCol ? " on" : "";
        if (!g) { row += `<div class="cell${on}" data-col="${i}"><span class="why">no scheduled service</span></div>`; return; }
        if (!g.ok || g.med === null) {
          const why = s.pos === "first" ? "trip start — rarely reported" : `too few seen (${Math.round(g.cov)}%)`;
          row += `<div class="cell${on}" data-col="${i}"><span class="why">${why}</span></div>`; return;
        }
        const tip = `<b>${esc(nm.name)} · ${label}</b><br>Median ${fmtDelay(g.med)} · 90th percentile ${fmtDelay(g.p90)}<br>${nz.format(g.n)} confirmed (${Math.round(g.cov)}% of scheduled)${g.hw ? `<br>Typical gap between buses ${g.hw} min` : ""}`;
        row += `<div class="cell${on}" data-col="${i}" data-tip="${esc(tip)}">${cellSvg(g)}<span class="val">${fmtDelay(g.med)}</span></div>`;
      });
      return row;
    }).join("");
    $(".ld").innerHTML = head + ticks + body;

    const th = `<thead><tr><th>Stop</th><th>Time of day</th><th class="n">Confirmed</th><th class="n">Coverage</th><th class="n">Median</th><th class="n">90th pct</th><th class="n">Gap between buses</th></tr></thead>`;
    $(".route-table").innerHTML = th + "<tbody>" + dir.stops.flatMap((s) => PERIODS.map(([k, label]) => {
      const g = s.p[k]; if (!g) return "";
      const shown = g.ok && g.med !== null;
      return `<tr><td>${esc(splitStop(s.name).name)}</td><td>${label}</td><td class="n">${nz.format(g.n)}</td><td class="n">${g.cov === null ? "—" : pct(g.cov, 0)}</td><td class="n">${shown ? fmtDelay(g.med) : "—"}</td><td class="n">${shown ? fmtDelay(g.p90) : "—"}</td><td class="n">${shown && g.hw ? `${g.hw} min` : "—"}</td></tr>`;
    })).join("") + "</tbody>";
    bindTips();
  };
  $(".dir-tabs").innerHTML = `<span class="tabs-label">Direction</span>` + r.dirs.map((d, i) => `<button type="button" data-i="${i}">To ${esc(d.endpoints.split(" → ")[1])}</button>`).join("");
  $(".period-tabs").innerHTML = PERIODS.map(([, label], i) => `<button type="button" data-i="${i}">${label}</button>`).join("");
  $$(".dir-tabs button").forEach((b) => b.addEventListener("click", () => { dirIdx = +b.dataset.i; draw(); }));
  $$(".period-tabs button").forEach((b) => b.addEventListener("click", () => { mobileCol = +b.dataset.i; draw(); }));
  $(".route-no").textContent = r.short;
  draw();
}
