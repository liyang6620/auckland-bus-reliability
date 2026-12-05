/* Preview-only DOM tweaks (PM). They show the target markup; app.js must render it directly.
   In the real build, app.js renders this structure directly (see docs/design/m3-board/DESIGN.md). */
(function () {
  const hero = () => {
    const h1 = document.querySelector("main .head-main h1");
    if (!h1 || h1.dataset.led) return;
    const m = /^\s*(\d[\d.,]*%)\s*(.*)$/s.exec(h1.textContent);
    if (!m) return;
    h1.dataset.led = "1";
    const big = document.createElement("div");
    big.className = "led-hero";
    big.setAttribute("aria-hidden", "true");
    big.innerHTML = m[1].replace(".", '<span class="dp">.</span>');
    h1.before(big);
    h1.textContent = m[2];
    h1.setAttribute("aria-label", `${m[1]} ${m[2]}`);
  };
  const dots = () => {
    document.querySelectorAll(".dist-groups b, .period-rows .value, .rank-table td:nth-child(3)").forEach((el) => {
      if (el.dataset.dp || !el.textContent.includes(".")) return;
      el.dataset.dp = "1";
      el.innerHTML = el.textContent.replace(".", '<span class="dp">.</span>');
    });
  };
  // Route header = the front sign of a bus: number, then the destination of the selected direction
  const sign = () => {
    const no = document.querySelector(".route-head .route-no");
    if (!no) return;
    const on = document.querySelector('.dir-tabs button[aria-pressed="true"]');
    const dest = on ? on.textContent.replace(/^To\s+/, "").replace(/\s*\(.*\)\s*$/, "") : "";
    let d = no.querySelector(".sign-dest");
    if (!no.querySelector(".sign-no")) { no.innerHTML = `<span class="sign-no">${no.textContent}</span><span class="sign-dest" aria-hidden="true"></span>`; d = no.querySelector(".sign-dest"); }
    if (d.textContent !== dest) d.textContent = dest;
  };
  // Method pipeline drawn as a route line: each processing step is a stop
  const flow = () => {
    const p = document.querySelector("p.method-flow");
    if (!p) return;
    const steps = p.textContent.split("→").map((s) => s.trim()).filter(Boolean);
    const ol = document.createElement("ol");
    ol.className = "flow-line";
    ol.setAttribute("aria-label", "Data pipeline");
    ol.innerHTML = steps.map((s) => `<li>${s.replace(/^fixed gold$/, "fixed results")}</li>`).join("");
    p.replaceWith(ol);
  };
  document.addEventListener("DOMContentLoaded", () => {
    hero(); dots(); sign(); flow();
    new MutationObserver(() => { hero(); dots(); sign(); flow(); }).observe(document.getElementById("main"), { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-pressed"] });
  });
})();
