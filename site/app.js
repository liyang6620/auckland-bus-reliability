"use strict";

const Q = (selector, root=document) => root.querySelector(selector);
const QA = (selector, root=document) => [...root.querySelectorAll(selector)];
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
const nz = new Intl.NumberFormat("en-NZ");
function led(text) {
  const raw=String(text);
  return `<span aria-label="${esc(raw)}">${esc(raw).replaceAll(".", '<span class="dp" aria-hidden="true">.</span>')}</span>`;
}
const percent = (numerator, denominator) => denominator ? `${(100*numerator/denominator).toFixed(1)}%` : "—";
const fmtPercent = (value) => `${Number(value).toFixed(1)}%`;
const periodNames = ["AM peak","Interpeak","PM peak","Evening/overnight"];
const periodHours = ["6–9 am","9 am–3 pm","3–7 pm","7 pm–6 am"];
const bins = [
  ["early_more_than_5_minutes","More than 5 min early","--early-2"],
  ["early_5_to_1_minutes","1–5 min early","--early-1"],
  ["on_time_-1_to_+5_minutes","On time","--ontime"],
  ["late_5_to_15_minutes","5–15 min late","--late-1"],
  ["late_15_to_30_minutes","15–30 min late","--late-2"],
  ["late_more_than_30_minutes","More than 30 min late","--late-3"],
];
const dataCache = new Map();
let summary, routeIndex, stops;

async function getJson(path) {
  if (!dataCache.has(path)) dataCache.set(path, fetch(`/data/${path}`).then((r) => {
    if (!r.ok) throw Error(`Data unavailable (${r.status})`);
    return r.json();
  }));
  return dataCache.get(path);
}
async function getStops() {
  if (!stops) stops = (await Promise.all([0,1,2,3].map((i) => getJson(`stop-index-${i}.json`)))).flat();
  return stops;
}
const routeInfo = (id) => routeIndex.find((r) => r.id === id);
const routeHref = (id) => `#route/${encodeURIComponent(id)}`;
const stopHref = (id) => `#stop/${encodeURIComponent(id)}`;
async function routeData(id) {
  const r = routeInfo(id);
  if (!r) throw Error("No route with this ID in the measured week.");
  return getJson(r.path);
}
function stopInfo(id) {return stops?.find((s) => s.id === id);}
function splitStop(value) {
  const raw=stopInfo(value);
  const name=raw?.name || "Stop";
  const match=/^Stop ([A-Z0-9]+) (.+)$/.exec(name);
  return match ? {name:match[2],sub:`Stop ${match[1]}`} : {name,sub:raw?.platform ? `Platform ${raw.platform}` : ""};
}
function stopName(id) {return splitStop(id).name;}
function routeEnds(route) {return route?.directions?.[0]?.endpoints || route?.long_name || "Direction not established";}
function typeName(mode) {return {bus:"Bus",train:"Train",ferry:"Ferry",not_in_archived_timetable:"Not in archived timetable"}[mode] || mode;}
function setPage(title, body) {Q("#main").innerHTML=body;document.title=`${title} — Auckland Bus Reliability`;window.scrollTo(0,0);}
function activeNav(which) {QA(".masthead nav a").forEach((a)=>a.dataset.nav===which?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current"));}
function showError(error) {
  const title=error.message.startsWith("No route with")?"Route not found":error.message.startsWith("No stop with")?"Stop not found":"Data unavailable";
  setPage(title,`<h1>${title}</h1><p>${esc(error.message)}</p><p><a href="#routes">Routes &amp; stops</a></p>`);
}
function searchBox() {return `<form class="lookup" role="search" onsubmit="return false"><label for="q">Look up a route or stop</label><input id="q" type="search" placeholder="Route number or stop name" autocomplete="off" aria-controls="suggestions" aria-expanded="false"><ul id="suggestions" class="suggestions" role="listbox"></ul><p>Try a route number, station name or stop platform.</p></form>`;}
function bindSearch() {
  const input=Q("#q");if(!input)return;
  input.addEventListener("focus",()=>getStops().catch(()=>{}));
  input.addEventListener("input",async()=>{
    const query=input.value.trim().toLowerCase(), list=Q("#suggestions");
    if(query.length<2){list.innerHTML="";input.setAttribute("aria-expanded","false");return;}
    const all=await getStops();
    const found=routeIndex.filter((r)=>`${r.short_name} ${r.long_name} ${r.label}`.toLowerCase().includes(query)).slice(0,5).map((r)=>({name:r.label,sub:typeName(r.mode),href:routeHref(r.id)}));
    found.push(...all.filter((s)=>`${s.name} ${s.platform} ${s.id.split("-")[0]}`.toLowerCase().includes(query)).slice(0,5).map((s)=>({name:splitStop(s.id).name,sub:splitStop(s.id).sub || "Stop",href:stopHref(s.id)})));
    list.innerHTML=found.map((x)=>`<li role="option"><a href="${x.href}">${esc(x.name)} <span class="muted">· ${esc(x.sub)}</span></a></li>`).join("") || "<li>No match</li>";
    input.setAttribute("aria-expanded",String(found.length>0));
  });
  input.addEventListener("keydown",(event)=>{
    if(event.key==="ArrowDown"&&Q("#suggestions a")){event.preventDefault();Q("#suggestions a").focus();}
    if(event.key==="Escape"){Q("#suggestions").innerHTML="";input.setAttribute("aria-expanded","false");}
  });
}
function shareLabel(value,total) {return `${(100*value/total).toFixed(1)}%`;}
function tableDetails(label,headers,body) {return `<details class="table-view"><summary>${label}</summary><div class="table-scroll"><table><thead><tr>${headers.map((h)=>`<th>${esc(h)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div></details>`;}

function home() {
  const bus=summary.bus_story, mode=summary.modes.bus, distr=bus.distribution;
  const total=mode.observed_count, onTime=distr["on_time_-1_to_+5_minutes"];
  const early=bus.early_late.all.early, late=bus.early_late.all.late;
  const noTerminal=bus.early_late.excluding_final;
  const ratio=summary.hero.early_late_ratio_excluding_final;
  const worst=periodNames.reduce((a,b)=>bus.periods[a].on_time_percent<bus.periods[b].on_time_percent?a:b);
  const best=periodNames.reduce((a,b)=>bus.periods[a].on_time_percent>bus.periods[b].on_time_percent?a:b);
  const earlySentence=ratio>1 ? `Even after leaving out final stops, arrivals more than a minute early were ${ratio.toFixed(2)} times as common as arrivals more than five minutes late.` : `Excluding final stops, ${shareLabel(noTerminal.early,noTerminal.denominator)} were more than a minute early and ${shareLabel(noTerminal.late,noTerminal.denominator)} were more than five minutes late.`;
  const headline=`${summary.hero.number} ${summary.hero.sentence}`;
  const group=[early,onTime,late];
  const groupNames=["early","on time","late"];
  const groups=group.map((count,i)=>`<div style="flex:${Math.max(1,count)}"><b>${led(shareLabel(count,total))}</b>${groupNames[i]}</div>`).join("");
  const distBar=bins.map(([key,label,colour])=>`<span style="flex:${distr[key]};background:var(${colour})" title="${esc(label)}: ${shareLabel(distr[key],total)}"></span>`).join("");
  const distRows=bins.map(([key,label])=>`<tr><td>${esc(label)}</td><td class="n">${nz.format(distr[key])}</td><td class="n">${shareLabel(distr[key],total)}</td></tr>`).join("");
  const periodTable=periodNames.map((name,i)=>`<tr><td>${esc(name)} (${periodHours[i]})</td><td class="n">${nz.format(bus.periods[name].on_time)}</td><td class="n">${nz.format(bus.periods[name].observed)}</td><td class="n">${fmtPercent(bus.periods[name].on_time_percent)}</td></tr>`).join("");
  const ticks=[40,50,60,70,80,90,100].map((n)=>`<span style="left:${(n-40)/.6}%">${n}%</span>`).join("");
  const periodRows=`<div></div><div class="axis" aria-hidden="true">${ticks}</div><div></div>`+periodNames.map((name,i)=>{
    const value=bus.periods[name].on_time_percent, low=name===worst;
    return `<div class="label${low?" worst":""}">${esc(name)}<small>${periodHours[i]}</small></div><div class="stripline${low?" worst":""}" role="img" aria-label="${esc(name)} ${fmtPercent(value)} on time among ${nz.format(bus.periods[name].observed)} confirmed arrivals"><i style="left:${(value-40)/.6}%"></i></div><div class="value${low?" worst":""}">${led(fmtPercent(value))}</div>`;
  }).join("");
  const pos=bus.position_coverage;
  const positionPercent=(entry)=>entry.observed>0&&entry.percent<0.1?"under 0.1%":fmtPercent(entry.percent);
  const positions=[["first","First stop of the trip"],["intermediate","Intermediate stops"],["final","Final stop"],["all","All stops"]];
  const posBars=positions.map(([key,label])=>`<div>${label}</div><div class="track"><div class="fill" style="width:${pos[key].percent}%"></div></div><div class="value">${positionPercent(pos[key])}</div>`).join("");
  const posRows=positions.map(([key,label])=>`<tr><td>${label}</td><td class="n">${nz.format(pos[key].observed)}</td><td class="n">${nz.format(pos[key].eligible)}</td><td class="n">${positionPercent(pos[key])}</td></tr>`).join("");
  const rank=(rows)=>[...rows].sort((a,b)=>b.on_time_percent-a.on_time_percent).map((row)=>{
    const route=routeInfo(row.route_id);
    const ends=route?.endpoints || route?.long_name || route?.label;
    return `<tr><td class="route"><a href="${routeHref(row.route_id)}">${led(route?.short_name)}</a></td><td>${esc(ends)}</td><td class="n">${led(fmtPercent(row.on_time_percent))}</td><td><div class="strip" role="img" aria-label="${fmtPercent(row.on_time_percent)} on time"><i style="left:${row.on_time_percent}%"></i></div></td><td class="n" data-label="Confirmed">${nz.format(row.observed_count)}</td><td class="n" data-label="Coverage">${fmtPercent(100*row.coverage)}</td></tr>`;
  }).join("");
  setPage("The week",`<div class="head"><div class="head-main"><p class="dateline">Auckland · 20 Nov 11:12 pm – 27 Nov 11:12 pm NZDT</p><p class="led-hero" aria-hidden="true">${led(summary.hero.number)}</p><h1 aria-label="${esc(headline)}">${esc(summary.hero.sentence)}</h1><p class="dek">I checked one week of bus arrivals against the archived timetable. ${nz.format(mode.observed_count)} of ${nz.format(mode.eligible_count)} scheduled stop visits were confirmed (${percent(mode.observed_count,mode.eligible_count)}); ${percent(mode.insufficient_groups,mode.groups)} of route, stop and time-of-day groups had too few confirmed arrivals to show delay. These findings describe the arrivals I could see, not every bus.</p><p class="byline">Independent project, not affiliated with Auckland Transport · Data: Auckland Transport, CC BY 4.0 · <a href="#method">How this was measured</a></p></div><aside class="head-aside">${searchBox()}<nav class="toc" aria-label="On this page"><strong>On this page</strong><ol><li><a href="#home/s-dist">Confirmed arrivals and delay</a></li><li><a href="#home/s-periods">Time of day</a></li><li><a href="#home/s-seen">What I could confirm</a></li><li><a href="#home/s-routes">Routes compared</a></li></ol></nav></aside></div>
  <h2 id="s-dist">More buses arrived early than late, even away from the final stop</h2><figure><p class="fig-title">Bus arrivals by difference from the archived timetable</p><p class="fig-sub">${nz.format(total)} confirmed bus arrivals. On time means from 1 minute early through 5 minutes late.<sup class="fn"><a href="#n1">1</a></sup></p><div class="dist-groups">${groups}</div><div class="dist-bar" role="img" aria-label="Early ${shareLabel(early,total)}, on time ${shareLabel(onTime,total)}, late ${shareLabel(late,total)} of ${nz.format(total)} confirmed bus arrivals">${distBar}</div><div class="dist-axis"><span>← earlier than timetable</span><span>later than timetable →</span></div><div class="key">${bins.map(([,label,colour])=>`<span><i style="background:var(${colour})"></i>${esc(label)}</span>`).join("")}</div>${tableDetails("Show as a table",["Difference from timetable","Arrivals","Share"],distRows)}<figcaption class="source">Source: confirmed bus arrivals, fixed measurement week.</figcaption></figure><p class="prose">${esc(earlySentence)} Without excluding final stops, the shares were ${shareLabel(early,total)} early and ${shareLabel(late,total)} late. Final stops can include recovery time built into the timetable.<sup class="fn"><a href="#n2">2</a></sup></p>
  <h2 id="s-periods">The ${esc(worst)} was least punctual</h2><figure><p class="fig-title">Share of confirmed bus arrivals on time by time of day</p><p class="fig-sub">All seven days combined, Auckland local time. The scale starts at 40%.</p><div class="period-rows">${periodRows}</div>${tableDetails("Show as a table",["Time of day","On time","Confirmed","Share"],periodTable)}<figcaption class="source">Each point is labelled; period samples are in the table.</figcaption></figure><p class="prose">${fmtPercent(bus.periods[worst].on_time_percent)} of ${nz.format(bus.periods[worst].observed)} confirmed arrivals in the ${esc(worst.toLowerCase())} were on time, compared with ${fmtPercent(bus.periods[best].on_time_percent)} of ${nz.format(bus.periods[best].observed)} in ${esc(best.toLowerCase())}.</p>
  <h2 id="s-seen">What I could confirm depended on the stop's place in the trip</h2><div class="prose"><p>The collector received ${nz.format(summary.collection.received)} of ${nz.format(summary.collection.planned)} planned minute snapshots (${percent(summary.collection.received,summary.collection.planned)}). The main interruption was on 25 November, 4–7 pm NZDT.</p><p>Only ${nz.format(pos.first.observed)} of ${nz.format(pos.first.eligible)} first-stop visits (under 0.1%) were confirmed, compared with ${percent(pos.final.observed,pos.final.eligible)} of final-stop visits. The feed rarely gives a usable arrival time at the first stop.<sup class="fn"><a href="#n3">3</a></sup></p></div><figure><p class="fig-title">Scheduled bus stop visits that were confirmed</p><p class="fig-sub">Bus routes in the archived GTFS timetable only.</p><div class="hbars">${posBars}</div>${tableDetails("Show as a table",["Position","Confirmed","Scheduled","Coverage"],posRows)}<figcaption class="source">Coverage is confirmed arrivals divided by scheduled stop visits.</figcaption></figure>
  <h2 id="s-routes">${summary.ranking.bus_rows.length} bus routes had enough evidence to compare</h2><p class="prose">Each route below had at least 100 confirmed arrivals and at least 50% coverage of scheduled stop visits. This is the complete qualifying list, ordered by on-time share. CTY mainly ran early, not late: median delay shifted from about 1:12 early near stop 3 to 6:06 early at stop 20. <a href="#route/CTY-202">See CTY</a>.</p><figure><div class="table-scroll"><table class="rank-table"><thead><tr><th>Route</th><th>From → to</th><th>On time</th><th>On-time share</th><th class="n">Confirmed</th><th class="n">Coverage</th></tr></thead><tbody>${rank(summary.ranking.bus_rows)}</tbody></table></div><h3>For reference: trains</h3><div class="table-scroll"><table class="rank-table reference"><tbody>${rank(summary.ranking.train_rows)}</tbody></table></div><figcaption class="source">Trains and ferries are not part of bus figures. ${summary.modes.train.observed_count.toLocaleString("en-NZ")} of ${summary.modes.train.eligible_count.toLocaleString("en-NZ")} scheduled train visits were confirmed (${percent(summary.modes.train.observed_count,summary.modes.train.eligible_count)}); ferries ${percent(summary.modes.ferry.observed_count,summary.modes.ferry.eligible_count)}. Ferries did not meet the comparison threshold.</figcaption></figure>
  <section class="notes" aria-label="Notes"><strong>Notes</strong><ol><li id="n1">“On time” is this project's definition: a confirmed arrival from 1 minute early to 5 minutes late, inclusive.</li><li id="n2">Delay is confirmed arrival minus the archived timetabled arrival. Early arrivals at the final stop can reflect layover or recovery time.</li><li id="n3">Coverage is confirmed arrivals divided by scheduled stop visits. The 317 services absent from the archived timetable have no reliable denominator; they are separate. Train and ferry data are reference only.</li></ol></section>`);
  bindSearch();
}

const AXIS_MIN=-180, AXIS_MAX=420;
const xAxis=(seconds)=>100*(Math.max(AXIS_MIN,Math.min(AXIS_MAX,seconds))-AXIS_MIN)/(AXIS_MAX-AXIS_MIN);
function delayText(seconds) {
  if(seconds==null)return "—";
  const n=Math.round(Math.abs(seconds));
  if(n===0)return "on schedule";
  return `${Math.floor(n/60)}:${String(n%60).padStart(2,"0")} ${seconds<0?"early":"late"}`;
}
function coverageText(group, mode) {return mode==="not_in_archived_timetable"?"Cannot be calculated":group?.coverage==null?"—":fmtPercent(group.coverage*100);}
function cellStatus(group,mode,first) {
  if(first && (!group || group.status!=="Observed arrivals"))return "trip start — rarely reported";
  if(!group)return mode==="not_in_archived_timetable"?"no observations":"no scheduled service";
  if(group.status!=="Observed arrivals")return mode==="not_in_archived_timetable"?"too few seen":`too few seen (${Math.round((group.coverage||0)*100)}%)`;
  return null;
}
function cellAxis(group,mode,first,stop,period) {
  const status=cellStatus(group,mode,first);
  if(status)return `<span class="why">${esc(status)}</span>`;
  const median=group.median_delay_seconds,p90=group.p90_delay_seconds;
  if(median==null)return `<span class="why">too few seen</span>`;
  const colour=median<-60?"var(--dot-early)":median>300?"var(--dot-late)":"var(--dot-ontime)";
  const x=xAxis(median), x90=p90==null?x:xAxis(p90),edge=(median<AXIS_MIN||median>AXIS_MAX)?" ▸":"";
  const tip=`${stop} · ${period}. Median ${delayText(median)}; 90th percentile ${delayText(p90)}. ${nz.format(group.observed_count)} confirmed; coverage ${coverageText(group,mode)}. Typical gap ${group.median_headway_seconds==null?"unavailable":(group.median_headway_seconds/60).toFixed(1)+" minutes"}.`;
  return `<span class="cell-axis" aria-hidden="true"><svg viewBox="0 0 100 52" preserveAspectRatio="none"><rect x="${xAxis(-60)}" y="9" width="${xAxis(300)-xAxis(-60)}" height="33" fill="var(--band)"/><line x1="${xAxis(0)}" x2="${xAxis(0)}" y1="9" y2="42" stroke="var(--text-3)" stroke-width="1" vector-effect="non-scaling-stroke"/><line x1="${x}" x2="${x90}" y1="26" y2="26" stroke="${colour}" stroke-opacity=".55" stroke-width="2" vector-effect="non-scaling-stroke"/></svg><i class="point" style="left:${x}%;background:${colour}"></i></span><span class="val">${esc(delayText(median)+edge)}</span><span class="sr-only">${esc(tip)}</span>`;
}
function periodButton(name,i,selected) {return `<button type="button" data-period="${i}" aria-pressed="${i===selected}">${esc(name==="Evening/overnight"?"Evening":name)}</button>`;}
function orderedStops(route,direction) {
  const ordered=[...direction.stop_order.map((s)=>s.stop_id),...direction.unordered_stop_ids];
  const existing=new Set(ordered);
  for(const group of route.groups.filter((g)=>g.direction_id===direction.id))if(!existing.has(group.stop_id)){ordered.push(group.stop_id);existing.add(group.stop_id);}
  return ordered;
}
function directionDestination(route,direction) {
  const endpoints=direction.endpoints||"";
  return endpoints.includes("→")?endpoints.split("→").pop().trim():stopName(orderedStops(route,direction).at(-1));
}
function routeDetailsTable(route,direction,periodIndex) {
  const mode=route.mode, names=periodNames;
  const groups=new Map(route.groups.filter((g)=>g.direction_id===direction.id).map((g)=>[`${g.stop_id}|${g.time_period}`,g]));
  const rows=orderedStops(route,direction).flatMap((stop)=>names.map((period,i)=>{
    if(window.innerWidth<=760 && i!==periodIndex)return "";
    const group=groups.get(`${stop}|${period}`),status=cellStatus(group,mode,stop===orderedStops(route,direction)[0]);
    const fmt=(field)=>status||!group||group[field]==null?"—":field.includes("headway")?`${(group[field]/60).toFixed(1)} min`:delayText(group[field]);
    return `<tr><td>${esc(stopName(stop))}</td><td>${esc(period)}</td><td class="n">${group?nz.format(group.observed_count):"—"}</td><td class="n">${esc(coverageText(group,mode))}</td><td class="n">${esc(fmt("median_delay_seconds"))}</td><td class="n">${esc(fmt("p90_delay_seconds"))}</td><td class="n">${esc(fmt("median_headway_seconds"))}</td><td class="n">${esc(status||"Observed arrivals")}</td></tr>`;
  })).join("");
  return `<div class="table-scroll"><table class="route-table"><thead><tr><th>Stop</th><th>Period</th><th class="n">Confirmed</th><th class="n">Coverage</th><th class="n">Median</th><th class="n">P90</th><th class="n">Gap between buses</th><th>Status</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
async function routePage(id) {
  await getStops();
  const route=await routeData(id);
  const short=route.short_name, mode=route.mode;
  let direction=route.directions[0], periodIndex=0;
  const controls=route.directions.map((d,i)=>{
    const destination=directionDestination(route,d);
    return `<button type="button" data-direction="${d.id}" aria-pressed="${i===0}">${short==="CTY"?"Loop":`To ${esc(destination)}`}</button>`;
  }).join("");
  const headway=route.groups.filter((g)=>g.status==="Observed arrivals"&&g.median_headway_seconds!=null).map((g)=>g.median_headway_seconds).sort((a,b)=>a-b);
  const medianHeadway=headway.length?headway[Math.floor(headway.length/2)]:null;
  const frequent=mode==="bus"&&medianHeadway!=null&&medianHeadway<600;
  setPage(`${short} route`,`<p class="crumbs"><a href="#routes">Routes &amp; stops</a> / ${esc(typeName(mode))}</p><div class="route-head"><span class="route-no"><span class="sign-no">${led(short)}</span><span class="sign-dest" aria-hidden="true"></span></span><span class="route-ends"></span></div><p class="route-meta"></p>${mode==="not_in_archived_timetable"?"<p class=\"route-note\">This service is not in the archived timetable. Coverage cannot be calculated; its observed stop order is approximate.</p>":""}${short==="CTY"?"<p class=\"route-note\">CTY frequently ran ahead of its timetable throughout the loop, including intermediate stops. Its median gap between confirmed buses was about nine minutes. For a frequent service, the gap between buses can be more useful to passengers than timetable deviation.</p>":frequent?"<p class=\"route-note\">This is a frequent service. The gap between confirmed buses may matter more to passengers than its timetable difference.</p>":""}<div class="tabs dir-tabs" role="group" aria-label="Direction"><span class="tabs-label">Direction</span>${controls}</div><div class="tabs period-tabs" role="group" aria-label="Time of day">${periodNames.map((n,i)=>periodButton(n,i,0)).join("")}</div><figure><p class="fig-title">Delay at each stop, by time of day</p><p class="fig-sub">Dot: median confirmed arrival. Line: 90th percentile. Shaded: this project's on-time window (1 min early to 5 min late). Groups with too few confirmed arrivals never show delay or gap values.</p><div class="key"><span><i class="dot" style="background:var(--dot-early)"></i>More than 1 min early</span><span><i class="dot" style="background:var(--dot-ontime)"></i>On time</span><span><i class="dot" style="background:var(--dot-late)"></i>More than 5 min late</span></div><div class="ld" style="margin-top:1rem"></div><details class="table-view"><summary>Show the numbers</summary><div id="route-table"></div></details></figure><section class="notes"><strong>Notes</strong><ol><li>Stop order: ${esc(route.directions[0].order_source)}. A representative trip can differ from other trip patterns.</li><li>The feed rarely gives an arrival time at the first stop. Some first-stop cells say “trip start — rarely reported.”</li><li>Gap between buses is the interval between confirmed arrivals on the same route, direction and stop, on the same day. Early terminal arrivals may reflect recovery time.</li></ol></section>`);
  const draw=()=>{
    const groups=new Map(route.groups.filter((g)=>g.direction_id===direction.id).map((g)=>[`${g.stop_id}|${g.time_period}`,g]));
    const ordered=orderedStops(route,direction);
    Q(".route-ends").textContent=direction.endpoints||direction.label;
    Q(".sign-dest").textContent=directionDestination(route,direction).replace(/\s*\([^)]*\)/g, "");
    const observed=route.groups.filter((g)=>g.direction_id===direction.id).reduce((n,g)=>n+g.observed_count,0);
    const eligible=route.groups.filter((g)=>g.direction_id===direction.id).reduce((n,g)=>n+(g.eligible_count||0),0);
    Q(".route-meta").textContent=`${typeName(mode)} · ${ordered.length} stops · ${nz.format(observed)} confirmed arrivals this week · ${mode==="not_in_archived_timetable"?"coverage cannot be calculated":`${percent(observed,eligible)} of scheduled stop visits confirmed`}`;
    QA(".dir-tabs button").forEach((button)=>button.setAttribute("aria-pressed",String(Number(button.dataset.direction)===direction.id)));
    QA(".period-tabs button").forEach((button)=>button.setAttribute("aria-pressed",String(Number(button.dataset.period)===periodIndex)));
    const header="<div></div>"+periodNames.map((name,i)=>`<div class="colhead${i===periodIndex?" on":""}" data-col="${i}">${esc(name==="Evening/overnight"?"Evening":name)}<small>${periodHours[i]}</small></div>`).join("");
    const ticks=`<div class="ticks">min vs timetable</div>`+periodNames.map((_,i)=>`<div class="ticks${i===periodIndex?" on":""}" data-col="${i}"><span style="left:${xAxis(-60)}%">−1</span><span style="left:${xAxis(0)}%">0</span><span style="left:${xAxis(300)}%">+5</span></div>`).join("");
    const rows=ordered.map((stop,index)=>{
      const label=splitStop(stop),first=index===0,last=index===ordered.length-1;
      const role=first?"trip start":last?"end of trip":"";
      const suffix=[label.sub,role].filter(Boolean).join(" · ");
      return `<div class="stop ${first?"first":last?"last":""}"><a href="${stopHref(stop)}">${esc(label.name)}</a>${suffix?`<small>${esc(suffix)}</small>`:""}</div>`+periodNames.map((name,i)=>{
        const group=groups.get(`${stop}|${name}`);
        return `<div class="cell${i===periodIndex?" on":""}" data-col="${i}" ${group?.status==="Observed arrivals"?`tabindex="0" title="${esc(`${label.name} · ${name}. Median ${delayText(group.median_delay_seconds)}; P90 ${delayText(group.p90_delay_seconds)}; ${group.observed_count} confirmed; ${coverageText(group,mode)} coverage; gap ${group.median_headway_seconds==null?"unavailable":(group.median_headway_seconds/60).toFixed(1)+" min"}`)}"`:""}>${cellAxis(group,mode,first,label.name,name)}</div>`;
      }).join("");
    }).join("");
    Q(".ld").innerHTML=header+ticks+rows;
    Q("#route-table").innerHTML=routeDetailsTable(route,direction,periodIndex);
  };
  Q(".dir-tabs").addEventListener("click",(event)=>{if(event.target.matches("button")){direction=route.directions.find((d)=>d.id===Number(event.target.dataset.direction));draw();}});
  Q(".period-tabs").addEventListener("click",(event)=>{if(event.target.matches("button")){periodIndex=Number(event.target.dataset.period);draw();}});
  draw();
}

function routesPage() {
  setPage("Routes & stops",`<p class="dateline">One observed week · 20–27 November 2026, NZDT</p><h1>Find a route or stop in the measured week</h1><p class="dek prose">Search a name or number. Bus, train and ferry routes have separate archived timetables. Services missing from the archive have no reliable coverage denominator.</p>${searchBox()}<div class="tabs filter-tabs" role="group" aria-label="Transport mode"><button data-mode="bus" aria-pressed="true">Bus</button><button data-mode="train" aria-pressed="false">Train</button><button data-mode="ferry" aria-pressed="false">Ferry</button><button data-mode="not_in_archived_timetable" aria-pressed="false">Not in archived timetable</button></div><p id="route-filter-count" class="muted"></p><div class="table-scroll"><table class="mode-table"><thead><tr><th>Route</th><th>From → to</th><th class="n">Confirmed arrivals</th><th class="n">Coverage</th></tr></thead><tbody id="route-list"></tbody></table></div><p class="reference-note">Coverage for services absent from the archived timetable is “—” because no reliable scheduled denominator exists.</p>`);
  bindSearch();
  const draw=(mode)=>{
    const found=routeIndex.filter((r)=>r.mode===mode).sort((a,b)=>a.short_name.localeCompare(b.short_name,undefined,{numeric:true}));
    Q("#route-filter-count").textContent=`${found.length} ${typeName(mode).toLowerCase()} routes or services`;
    Q("#route-list").innerHTML=found.map((r)=>`<tr><td><a href="${routeHref(r.id)}">${led(r.short_name)}</a></td><td>${esc(r.endpoints||r.long_name||r.label)}</td><td class="n">${nz.format(r.observed_count)}</td><td class="n">${r.eligible_count==null?"—":percent(r.observed_count,r.eligible_count)}</td></tr>`).join("");
    QA(".filter-tabs button").forEach((b)=>b.setAttribute("aria-pressed",String(b.dataset.mode===mode)));
  };
  Q(".filter-tabs").addEventListener("click",(e)=>{if(e.target.matches("button"))draw(e.target.dataset.mode);});
  draw("bus");
}

async function stopPage(id) {
  await getStops();
  const stop=stopInfo(id);
  if(!stop)throw Error("No stop with this ID in the measured week.");
  const label=splitStop(id);
  const routes=await Promise.all(stop.routes.map((route)=>routeData(route)));
  const rows=routes.flatMap((route)=>route.directions.filter((direction)=>
    route.groups.some((group)=>group.stop_id===id&&group.direction_id===direction.id)
  ).map((direction)=>({
    route,direction,first:orderedStops(route,direction)[0]===id,
    groups:new Map(route.groups.filter((group)=>group.stop_id===id&&group.direction_id===direction.id).map((group)=>[group.time_period,group])),
  }))).sort((a,b)=>a.route.short_name.localeCompare(b.route.short_name,undefined,{numeric:true})||a.direction.id-b.direction.id);
  let periodIndex=0;
  setPage(label.name,`<p class="crumbs"><a href="#routes">Routes &amp; stops</a> / Stop</p><h1>${esc(label.name)}</h1><p class="stop-meta">${esc(label.sub||"Stop")} · ${Number(stop.lat).toFixed(5)}, ${Number(stop.lon).toFixed(5)} · <a href="#map">View on map</a></p><p class="prose">${rows.length} route directions pass this stop in the measured data. Only confirmed arrivals enter delay. Bus routes are listed first; train, ferry and unmatched services are reference.</p><div class="tabs period-tabs" role="group" aria-label="Time of day">${periodNames.map((name,i)=>periodButton(name,i,0)).join("")}</div><figure><p class="fig-title">Confirmed delay by route direction and time of day</p><p class="fig-sub">Dot: median; line: 90th percentile. The grey band spans 1 minute early to 5 minutes late.</p><div class="stop-grid" id="stop-grid"></div><details class="table-view"><summary>Show the numbers</summary><div id="stop-table" class="table-scroll"></div></details></figure>`);
  const draw=()=>{
    Q("#stop-grid").innerHTML=`<div></div>${periodNames.map((name,i)=>`<div class="colhead${i===periodIndex?" on":""}" data-col="${i}">${esc(name)}</div>`).join("")}`+rows.map(({route,direction,first,groups})=>`<div class="route-label"><a href="${routeHref(route.id)}">${led(route.short_name)}</a><small class="muted">${esc(direction.endpoints||direction.label)}</small></div>${periodNames.map((name,i)=>`<div class="cell${i===periodIndex?" on":""}" data-col="${i}" ${groups.get(name)?.status==="Observed arrivals"?"tabindex=\"0\"":""}>${cellAxis(groups.get(name),route.mode,first,label.name,name)}</div>`).join("")}`).join("");
    Q("#stop-table").innerHTML=`<table><thead><tr><th>Route and direction</th><th>Period</th><th class="n">Confirmed</th><th class="n">Coverage</th><th class="n">Median delay</th><th class="n">P90 delay</th><th class="n">Gap</th><th>Status</th></tr></thead><tbody>`+rows.flatMap(({route,direction,first,groups})=>periodNames.map((name,i)=>{
      if(window.innerWidth<=760&&i!==periodIndex)return "";
      const group=groups.get(name),status=cellStatus(group,route.mode,first);
      const value=(field)=>status||group?.[field]==null?"—":field.includes("headway")?`${(group[field]/60).toFixed(1)} min`:delayText(group[field]);
      return `<tr><td><a href="${routeHref(route.id)}">${led(route.short_name)}</a> · ${esc(direction.endpoints||direction.label)}</td><td>${esc(name)}</td><td class="n">${group?nz.format(group.observed_count):"—"}</td><td class="n">${esc(coverageText(group,route.mode))}</td><td class="n">${esc(value("median_delay_seconds"))}</td><td class="n">${esc(value("p90_delay_seconds"))}</td><td class="n">${esc(value("median_headway_seconds"))}</td><td>${esc(status||"Observed arrivals")}</td></tr>`;
    })).join("")+"</tbody></table>";
    QA(".period-tabs button").forEach((button)=>button.setAttribute("aria-pressed",String(Number(button.dataset.period)===periodIndex)));
  };
  Q(".period-tabs").addEventListener("click",(event)=>{if(event.target.matches("button")){periodIndex=Number(event.target.dataset.period);draw();}});
  draw();
}

function loadLeaflet() {
  if(window.L)return Promise.resolve();
  return new Promise((resolve,reject)=>{
    const css=document.createElement("link");css.rel="stylesheet";css.href="/vendor/leaflet-1.9.4/leaflet.css";document.head.append(css);
    const script=document.createElement("script");script.src="/vendor/leaflet-1.9.4/leaflet.js";script.onload=resolve;script.onerror=reject;document.head.append(script);
  });
}
async function mapPage() {
  await getStops();
  const buses=routeIndex.filter((route)=>route.mode==="bus").sort((a,b)=>a.short_name.localeCompare(b.short_name,undefined,{numeric:true}));
  const defaultRoute=buses.find((route)=>route.short_name==="NX1")||buses[0];
  setPage("Map",`<p class="dateline">Archived stop positions · one observed week</p><h1>Early, on time or late at each stop</h1><p class="dek prose">Choose one bus route, one direction and one time of day. Each filled point shows the confirmed median for that group; a hollow point means too few arrivals were confirmed there.</p><div class="map-controls"><label for="map-route">Bus route</label><select id="map-route">${buses.map((route)=>`<option value="${esc(route.id)}" ${route.id===defaultRoute.id?"selected":""}>${esc(route.short_name)}</option>`).join("")}</select><label for="map-direction">Direction</label><select id="map-direction"></select><label for="map-period">Time of day</label><select id="map-period">${periodNames.map((name,i)=>`<option value="${i}">${esc(name)}</option>`).join("")}</select></div><figure><div class="map-frame" id="map-frame" role="img" aria-label="Bus stop map"></div><figcaption class="source">Map tiles are shown in dark grey; only the points carry data. Map data © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>.</figcaption></figure><div class="key map-legend"><span><i class="dot" style="background:var(--dot-early)"></i>More than 1 min early</span><span><i class="dot" style="background:var(--dot-ontime)"></i>On time</span><span><i class="dot" style="background:var(--dot-late)"></i>More than 5 min late</span><span><i class="hollow"></i>Too few seen</span></div><h2>Stops on the selected route</h2><ol class="map-list" id="map-list"></ol><p class="reference-note">Trains, ferries and unmatched services are listed on <a href="#routes">Routes &amp; stops</a>; they do not colour this bus map.</p>`);
  let map,layer,selectedRoute;
  try {
    await loadLeaflet();
    map=window.L.map("map-frame",{scrollWheelZoom:false}).setView([-36.85,174.76],12);
    const tiles=window.L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{maxZoom:18,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'});
    tiles.on("tileerror",()=>{Q("#map-fallback")?.remove();Q("#map-frame").insertAdjacentHTML("afterend",'<p id="map-fallback">Base map tiles could not load. <a href="#routes">Use route and stop lists</a>.</p>');});
    tiles.addTo(map);
  } catch {Q("#map-frame").textContent="Map unavailable. Use the route and stop lists below.";}
  const css=getComputedStyle(document.documentElement);
  const token=(name)=>css.getPropertyValue(name).trim();
  async function draw() {
    const direction=selectedRoute.directions.find((item)=>item.id===Number(Q("#map-direction").value));
    const period=periodNames[Number(Q("#map-period").value)];
    const ordered=orderedStops(selectedRoute,direction);
    Q("#map-list").innerHTML=ordered.map((stop)=>`<li><a href="${stopHref(stop)}">${esc(stopName(stop))}</a></li>`).join("");
    if(!map)return;
    if(layer)map.removeLayer(layer);
    layer=window.L.layerGroup().addTo(map);
    const bounds=[];
    for(const id of ordered){
      const stop=stopInfo(id);if(!stop?.lat||!stop?.lon)continue;
      const group=selectedRoute.groups.find((item)=>item.stop_id===id&&item.direction_id===direction.id&&item.time_period===period);
      const median=group?.status==="Observed arrivals"?group.median_delay_seconds:null;
      const colour=median==null?token("--dot-none"):median<-60?token("--dot-early"):median>300?token("--dot-late"):token("--dot-ontime");
      window.L.circleMarker([stop.lat,stop.lon],{radius:7,color:colour,fillColor:median==null?token("--panel"):colour,fillOpacity:1,weight:median==null?2:1}).addTo(layer).bindPopup(`<strong>${esc(stopName(id))}</strong><br>${median==null?"too few seen":`Median ${esc(delayText(median))}; ${group.observed_count} confirmed (${esc(coverageText(group,selectedRoute.mode))})`}<br><a href="${stopHref(id)}">Stop details</a>`);
      bounds.push([stop.lat,stop.lon]);
    }
    if(bounds.length)map.fitBounds(bounds,{padding:[24,24],maxZoom:14});
  }
  async function selectRoute(id) {
    selectedRoute=await routeData(id);
    Q("#map-direction").innerHTML=selectedRoute.directions.map((direction)=>`<option value="${direction.id}">${esc(selectedRoute.short_name==="CTY"?"Loop":`To ${directionDestination(selectedRoute,direction)}`)}</option>`).join("");
    await draw();
  }
  Q("#map-route").addEventListener("change",(event)=>selectRoute(event.target.value));
  Q("#map-direction").addEventListener("change",draw);
  Q("#map-period").addEventListener("change",draw);
  await selectRoute(defaultRoute.id);
}

function methodPage() {
  const bus=summary.modes.bus, stat=summary.bus_story;
  setPage("Method",`<p class="dateline">How the measurement was made</p><h1>What a confirmed arrival can—and cannot—tell us</h1><p class="dek prose">I compared one week of public real-time trip updates with the archived timetable. This is a measurement of the events I could verify, not a census of every bus or a live service score.</p><h2>The path from a snapshot to this page</h2><ol class="flow-line" aria-label="Data pipeline"><li>Public feed</li><li>AWS Lambda and S3</li><li>Hourly arrival events</li><li>Databricks or local processing</li><li>Fixed results</li><li>Static website</li></ol><div class="method-body"><h2>A confirmed arrival is already behind the bus</h2><p>An arrival is confirmed only when the vehicle has passed it: the stop disappears from a trip update after later stops appear, or the arrival timestamp precedes the source feed timestamp. An upcoming time is a prediction and does not enter delay. The high-confidence filter also excludes implausible delays outside −30 to +120 minutes.</p><p>The fixed window runs from 20 November 2026 11:12 pm to 27 November 2026 11:12 pm NZDT (20 November 10:12 to 27 November 10:12 UTC). It contains ${nz.format(summary.collection.received)} raw minute objects from ${nz.format(summary.collection.planned)} planned slots.</p><h2>Definitions</h2><p><strong>Coverage:</strong> confirmed arrivals divided by scheduled stop visits in the archived timetable. For buses, ${nz.format(bus.observed_count)} of ${nz.format(bus.eligible_count)} visits were confirmed (${percent(bus.observed_count,bus.eligible_count)}). Groups need at least two confirmed arrivals and 50% coverage to reveal delay and gap values.</p><p><strong>On time:</strong> this project's window from 1 minute early through 5 minutes late, inclusive. <strong>Delay:</strong> confirmed arrival time minus scheduled arrival time. <strong>Gap between buses:</strong> time between confirmed arrivals on the same route, direction, stop and day. These definitions are independent adaptations, not a service-level policy measure.</p><p><strong>Time of day:</strong> AM peak 6–9 am; Interpeak 9 am–3 pm; PM peak 3–7 pm; Evening 7 pm–6 am, all NZDT.</p><h2>Limits that matter</h2><ol><li>Only ${percent(bus.observed_count,bus.eligible_count)} of expected bus stop visits were confirmed. Missing observations may bias on-time and delay.</li><li>${percent(bus.insufficient_groups,bus.groups)} of bus route × direction × stop × period groups have too little evidence; their delay and gap values are not published.</li><li>First stops are rarely reported; final stops may include timetable recovery time. Final-stop early arrival does not prove a bus departed a passenger stop early.</li><li>317 S-prefixed source services are absent from archived and current GTFS. Their coverage cannot be calculated; their stop order is approximate. Trains (${percent(summary.modes.train.observed_count,summary.modes.train.eligible_count)} coverage) and ferries (${percent(summary.modes.ferry.observed_count,summary.modes.ferry.eligible_count)}) appear only as reference.</li><li>Archived GTFS coordinates support the map; it is neither live tracking nor a route-shape claim. Map tiles may be unavailable without affecting lists.</li></ol><h2>Source and license</h2><p>Transit data came from Auckland Transport's public real-time developer feed and archived GTFS. <a href="https://at.govt.nz/about-us/at-data-sources">The data-sources page</a> and <a href="https://at.govt.nz/about-us/at-data-sources/general-transit-feed-specification/">GTFS page</a> state: “This work is licensed under a Creative Commons Attribution 4.0 International License.” Map tiles come from OpenStreetMap contributors under their <a href="https://operations.osmfoundation.org/policies/tiles/">tile usage policy</a>. Independent project, not affiliated with Auckland Transport.</p><h2>Why I changed the pipeline</h2><p>The initial free Databricks workflow processed every minute's predictions and exhausted its compute allowance. I moved confirmed-arrival tracking into hourly event files, cutting row volume by about 92%. Fifteen replay segments matched their local equivalents by SHA-256. The measurement-week AWS bill was approximately US$0.07.</p><p>The free Databricks workspace was disabled from 26 November, so this fixed report was calculated locally from 169 verified hourly event files. The planned cloud cross-check did not run. The website uses the same fixed results (${nz.format(summary.source_gold_groups)} groups); no ongoing collection is enabled.</p></div>`);
}

async function render() {
  try {
    if(!summary)[summary,routeIndex]=await Promise.all([getJson("summary.json"),getJson("route-index.json")]);
    const hash=decodeURIComponent(location.hash.slice(1)||"home");
    if(hash==="how"){location.replace("#method");return;}
    if(["s-dist","s-periods","s-seen","s-routes"].includes(hash)){location.replace(`#home/${hash}`);return;}
    if(hash==="charts"){location.replace("#home/s-dist");return;}
    if(hash==="ranking"){location.replace("#home/s-routes");return;}
    const [page,arg]=hash.split("/");
    activeNav(["route","stop","stops"].includes(page)?"routes":page);
    if(page==="home"){home();if(arg)Q(`#${CSS.escape(arg)}`)?.scrollIntoView();}
    else if(page==="routes"||page==="stops")routesPage();
    else if(page==="route")await routePage(arg);
    else if(page==="stop")await stopPage(arg);
    else if(page==="map")await mapPage();
    else if(page==="method")methodPage();
    else home();
  } catch(error){showError(error);}
}
window.addEventListener("hashchange",render);
render();
