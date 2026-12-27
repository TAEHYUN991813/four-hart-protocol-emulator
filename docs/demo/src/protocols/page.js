// 프로토콜 48개 시연의 화면: 고른 기록을 칩에서 조금씩 돌리며 핀의 파형, sigrok 이 읽은 상자, 비교 결과를 그림
"use strict";
{
  const $ = id => document.getElementById(id), W = $("w");
  const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const num = n => n.toLocaleString("en-US");
  const time = k => k >= 1e5 ? (k / 1e5).toFixed(2) + " ms" : k >= 100 ? (k / 100).toFixed(2) + " us" : k * 10 + " ns";      // k: half clocks, 10 ns each
  const REPO = "https://github.com/TAEHYUN991813/four-hart-protocol-emulator/blob/submission/";
  const state = {}, button = {};                               // per protocol: "same" or "other" after a run
  let row = ROWS[0], rec = null, run = null, job = null, view = [0, 1], width = 0, shown = null, wrong = false;

  // ---- the wires and the boxes ----
  const LANE = 50, BOX = 28, LEFT = 6, pen = make("canvas").getContext("2d");
  pen.font = "14px " + getComputedStyle(W).fontFamily;
  const pins = () => row.pins.map((name, p) => name && [p, name]).filter(Boolean);
  function lanes(a, b) {                                       // per pin: [from, to, level, who drives it] inside a..b
    const T = run.tape, out = pins().map(() => []);
    let i = 0, j = T.length - 1;
    while (i < j) { const m = i + j + 1 >> 1; if (T[m][0] <= a) i = m; else j = m - 1; }
    for (; i < T.length && T[i][0] < b; i++) {
      const [t, now] = T[i], end = i + 1 < T.length ? T[i + 1][0] : run.k;
      pins().forEach(([p], k) => {
        const v = now >> p & 1, who = now >> p + 8 & 1 ? "chipline" : now >> p + 16 & 1 ? "hostline" : "none", last = out[k][out[k].length - 1];
        if (last && last[2] === v && last[3] === who) last[1] = end; else out[k].push([t, end, v, who]);
      });
    }
    return out;
  }
  function draw() {
    if (!width || !run) return;
    const [a, b] = view, n = pins().length, boxes = run.diff ? [] : rec.read, under = n * LANE + 30, H = under + rec.read.length * BOX + 28;
    const X = t => LEFT + (t - a) / (b - a) * (width - 2 * LEFT), cut = t => Math.min(width - LEFT, Math.max(LEFT, X(t))).toFixed(1);
    let g = "";
    const step = [1, 10, 100, 1e3, 1e4, 1e5, 1e6, 1e7].flatMap(e => [e, 2 * e, 5 * e]).find(s => (b - a) / s <= width / 90);
    for (let t = Math.ceil(a / step) * step; t <= b; t += step) {
      const x = X(t).toFixed(1), label = step >= 1e5 ? t / 1e5 + " ms" : step >= 100 ? t / 100 + " us" : t * 10 + " ns";
      g += `<path d="M${x} 20V${H - 22}" stroke="var(--line)" opacity=".18"/>` + (x > 30 && x < width - 30 ? `<text x="${x}" y="${H - 5}" font-size="13" text-anchor="middle" fill="var(--soft)">${label}</text>` : "");
    }
    shown = lanes(a, b);
    shown.forEach((segs, k) => {
      const top = k * LANE, y = v => top + (v ? 22 : 43), paths = {};
      let was = null, dense = null;
      const blur = () => {                                     // edges closer than the pixels: a filled stretch
        if (dense) g += `<rect x="${dense[0]}" y="${top + 21}" width="${(dense[1] - dense[0]).toFixed(1)}" height="23" fill="var(--${dense[2]})" opacity=".55"/>`;
        dense = null;
      };
      segs.forEach(([t0, t1, v, who], i) => {
        const x0 = +cut(t0), x1 = +cut(t1);
        if (x1 - x0 < 1.6 && (dense || segs[i + 1] && cut(segs[i + 1][1]) - x1 < 1.6)) { if (dense) dense[1] = x1; else dense = [x0, x1, who]; was = null; return; }
        blur();
        paths[who] = (paths[who] || "") + `M${x0} ${y(was === null ? v : was)}V${y(v)}H${x1}`;
        was = v;
      });
      blur();
      for (const who in paths) g += `<path d="${paths[who]}" fill="none" stroke="var(--${who})" stroke-width="2.5" stroke-linejoin="round"/>`;
      const [p, name] = pins()[k];
      g += `<text x="${LEFT}" y="${top + 14}" font-size="14" font-weight="700" fill="var(--ink)">P${p} ${name}</text>`;
    });
    if (run.diff && run.diff.k > a && run.diff.k < b) g += `<path d="M${cut(run.diff.k)} 6V${under - 28}" stroke="var(--badline)" stroke-width="2" stroke-dasharray="5 3"/>`;
    g += `<text x="${LEFT}" y="${under - 9}" font-size="14" font-weight="700" fill="var(--ink)">${run.diff ? "No boxes: sigrok read other wires than these." : "What sigrok read"}</text>`;
    boxes.forEach((list, r) => {
      const m = under + r * BOX + 13;
      let end = -9;
      for (const [t0, t1, ...texts] of list) {
        if (t0 > b || t0 > run.k) break;
        if (t1 < a || t1 > run.k) continue;
        const x0 = +cut(t0), x1 = +cut(t1), w = x1 - x0, s = Math.min(6, w / 3);
        if (w < 3) { if (x0 - end >= 1.5) { g += `<path d="M${x0} ${m - 10}V${m + 10}" stroke="var(--soft)" stroke-width="2"/>`; end = x0; } continue; }
        g += `<path d="M${x0} ${m}L${x0 + s} ${m - 11}H${x1 - s}L${x1} ${m}L${x1 - s} ${m + 11}H${x0 + s}Z" fill="var(--page)" stroke="var(--soft)" stroke-width="1.2"/>`;
        const fits = texts.find(t => w > pen.measureText(t).width + 8);
        if (fits) g += `<text x="${(x0 + x1) / 2}" y="${m + 5}" font-size="14" text-anchor="middle" fill="var(--ink)">${fits.replace(/[&<>]/g, c => `&#${c.charCodeAt(0)};`)}</text>`;
      }
    });
    W.setAttribute("viewBox", `0 0 ${width} ${H}`);
    W.innerHTML = g;
  }
  const HINT = "Point at a wire or a box to read it. Drag to move along.";
  const first = () => { view = [row.view[0] * 100, (row.view[0] + row.view[1] * Math.max(width, 200) / 1180) * 100]; };
  const whole = () => { const t = run.tape.length > 1 ? run.tape[1][0] : 0; view = [t - (rec.end - t) * .01, rec.end]; };
  function zoom(f) { const w = Math.min(rec.end * 1.05, Math.max(40, (view[1] - view[0]) * f)), mid = (view[0] + view[1]) / 2; view = [mid - w / 2, mid + w / 2]; draw(); }
  $("in").onclick = () => zoom(.5); $("out").onclick = () => zoom(2);
  $("all").onclick = () => { whole(); draw(); }; $("first").onclick = () => { first(); draw(); };
  $("at").textContent = HINT;
  let drag = null;
  W.addEventListener("pointerdown", e => { drag = { x: e.clientX, view }; W.setPointerCapture(e.pointerId); });
  W.addEventListener("pointerup", () => { drag = null; });
  W.addEventListener("pointercancel", () => { drag = null; });
  W.addEventListener("pointerleave", () => { if (!drag) $("at").textContent = HINT; });
  W.addEventListener("pointermove", e => {
    if (!shown) return;
    const box = W.getBoundingClientRect(), per = (view[1] - view[0]) / (width - 2 * LEFT) * width / box.width;
    if (drag) { const d = (drag.x - e.clientX) * per; view = [drag.view[0] + d, drag.view[1] + d]; draw(); return; }
    const t = view[0] + (e.clientX - box.left - LEFT * box.width / width) * per, y = (e.clientY - box.top) * width / box.width, n = shown.length;
    if (y < n * LANE) {
      const k = Math.floor(y / LANE), segs = shown[k], i = segs.findIndex(s => s[0] <= t && t < s[1]);
      if (i < 0) return;
      let [t0, t1, v] = segs[i];
      for (let j = i - 1; j >= 0 && segs[j][2] === v; j--) t0 = segs[j][0];
      for (let j = i + 1; j < segs.length && segs[j][2] === v; j++) t1 = segs[j][1];
      $("at").textContent = `P${pins()[k][0]} is ${v ? "high" : "low"} for ${t1 >= run.k ? "the rest" : time(t1 - t0)}`;
    } else if (!run.diff) {
      const list = rec.read[Math.floor((y - n * LANE - 30) / BOX)], near = 4 * per, hit = list && list.find(([t0, t1]) => t0 - near <= t && t <= t1 + near && t1 <= run.k);
      if (hit) $("at").textContent = `sigrok: ${hit[2]}, ${hit[1] > hit[0] ? "for " + time(hit[1] - hit[0]) : "at " + time(hit[0])}`;
    }
  });

  // ---- one run ----
  function verdict(done) {
    const d = run.diff, say = $("say"), late = performance.now() - run.since;
    $("bar").firstChild.style.width = 100 * run.k / rec.end + "%";
    say.className = d ? "no" : done ? "same" : "";
    $("bar").className = d ? "no" : "";
    say.textContent = d ? "Different from the recording." : done ? "Every change the chip made here equals the recording." : "The chip is running ...";
    $("count").textContent = d ? wrong ? `We flipped the lowest bit of instruction ${row.flip}. So the page should find a difference, and it did: the first one is at ${time(d.k)}.`
        : `The first difference is at ${time(d.k)}. The boxes are taken away: sigrok read other wires than these.`
      : `${num(run.made)} changes on 24 outputs, in ${num(run.k >> 1)} clocks` + (done ? " from the reset on. Compared every 10 ns." : ` of ${num(rec.end >> 1)}` + (late > 1500 ? `, about ${Math.ceil(late * (rec.end / run.k - 1) / 1000)} s to go` : ""));
  }
  function score() {
    const n = ROWS.filter(r => state[r.id] === "same").length, bad = ROWS.filter(r => state[r.id] === "other").length;
    $("score").textContent = `${n} of ${ROWS.length} ran here and gave the recorded outputs.` + (bad ? ` ${bad} did not.` : "");
    for (const r of ROWS) { button[r.id].className = state[r.id] || ""; button[r.id].title = state[r.id] === "same" ? "ran here, equal to the recording" : state[r.id] ? "ran here, different from the recording" : ""; }
  }
  function start(flip) {
    wrong = flip; run = { since: performance.now() }; shown = null;
    $("spoil").setAttribute("aria-pressed", flip);
    const mine = job = play(makeChip(), flip ? spoil(rec, row.flip) : rec, run);
    let drawn = 0, found = false;
    job.next(); draw(); verdict(false);
    const frame = () => {
      if (job !== mine) return;
      const now = performance.now(), end = now + (now - run.since < 1000 ? 14 : 60);      // a long run gets more of the time
      let r;
      do r = job.next(); while (!r.done && performance.now() < end);
      if (run.diff && !found) {                                // bring the first difference into the picture
        const at = run.diff.k, w = view[1] - view[0];
        if (at < view[0] || at > view[1]) view = [at - .3 * w, at + .7 * w];
        found = true;
      }
      if (r.done || end - drawn > 90) { draw(); verdict(r.done); drawn = end; }
      if (!r.done) { requestAnimationFrame(frame); return; }
      job = null;
      if (!flip) { state[row.id] = run.diff ? "other" : "same"; score(); }
    };
    requestAnimationFrame(frame);
  }
  function choose(r) {
    row = r; rec = RECORDINGS[r.id];
    for (const id in button) button[id].setAttribute("aria-pressed", id === r.id);
    $("name").textContent = r.name; $("what").textContent = r.what;
    $("speed").replaceChildren(...(r.slow ? [make("b", { textContent: "Not at its own speed:" }), " " + r.slow] : [r.speed || ""]));
    const link = (path, text) => make("a", { href: REPO + path, textContent: text });
    const got = [r.from && `the pins from ${time(r.from * 100)} on`, r.every && `one sample every ${10 * r.every} ns`].filter(Boolean).join(", ");
    $("facts").replaceChildren(
      make("p", {}, "The program: ", link(r.pe, r.pe), `, ${program(rec).length} instructions${r.equ ? `, with ${r.equ} as in the test` : ""}. The recording: `, link(r.test[0], r.test[1]), `, ${time(rec.end)}.`),
      make("p", {}, "The boxes: ", make("code", { textContent: "sigrok-cli -P " + r.sigrok }), got && `, given ${got}.`),
      make("p", {}, r.note || ""));
    first(); start(false);
  }

  // ---- all of them ----
  // A few workers, each with a chip of its own. Half of them take the longest run that is left, the others the shortest.
  const parts = [...document.scripts].slice(-5, -1);           // chip, catalog, recordings, play: the scripts before this one
  let crew = [];
  function stop() { crew.forEach(w => w.terminate()); crew = []; $("every").textContent = "Run all 48"; }
  $("every").onclick = () => {
    if (crew.length) { stop(); return; }
    const left = ROWS.map(r => r.id).sort((a, b) => RECORDINGS[a].end - RECORDINGS[b].end), since = performance.now();
    const code = parts.map(s => s.textContent).join("\n") + `
      onmessage = ({ data }) => { const run = {}; for (const _ of play(makeChip(), RECORDINGS[data], run)); postMessage([data, !run.diff]); };`;
    const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
    $("every").textContent = "Stop";
    crew = Array.from({ length: Math.min(8, navigator.hardwareConcurrency || 4) }, (_, i) => {
      const w = new Worker(url), more = () => { const id = i & 1 ? left.pop() : left.shift(); if (id) w.postMessage(id); else { crew = crew.filter(c => c !== w); w.terminate(); } };
      w.onmessage = ({ data: [id, same] }) => {
        state[id] = same ? "same" : "other"; more(); score();
        if (!crew.length) { stop(); $("score").textContent += ` It took ${Math.round((performance.now() - since) / 1000)} s.`; }
      };
      w.onerror = () => { stop(); $("score").textContent = "This browser does not run them side by side. Press the buttons one by one."; };
      more();
      return w;
    });
  };
  $("spoil").onclick = () => { first(); start(!wrong); };
  const look = () => { if ($("bar").getBoundingClientRect().top > innerHeight * .7) $("about").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); };
  $("groups").append(...GROUPS.map((name, i) => make("div", {}, make("h3", { textContent: name }), ...ROWS.filter(r => r.group === i).map(r => {
    const e = button[r.id] = make("button", { type: "button", textContent: r.name });
    e.onclick = () => { history.replaceState(null, "", "#" + r.id); choose(r); look(); };
    return e;
  }))));
  score();
  new ResizeObserver(() => { const w = Math.round(W.clientWidth); if (w && w !== width) { const was = width; width = w; if (!was) first(); draw(); } }).observe(W);
  choose(ROWS.find(r => "#" + r.id === location.hash) || ROWS[0]);
}
