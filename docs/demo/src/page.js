// 시연 쪽의 화면: 두 숫자를 받아 탐색을 조금씩 돌리고, 배선과 시도한 자리와 답을 그림
"use strict";
{
  const $ = id => document.getElementById(id), W = $("w"), STRIP = $("s");
  const EXPECT = [1, 0, 1, 0];                                // the first four bits of the reply
  let width = 0, X0 = 0, X1 = 0;                              // of the drawing in pixels, and the plot's left and right
  const slow = !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const board = makeBoard(makeChip());
  let host = { bit: 1250, read: 700 }, hidden = false, job = null, hold = 0, view = null, views = [], tried = [], range = null;

  // ---- the wires: four bits of the reply ----
  function drawWires() {
    const small = width < 560, fs = small ? 14 : 17;
    const T = host.bit, ta = 7.62 * T, tb = 12.02 * T, x = t => X0 + (t - ta) / (tb - ta) * (X1 - X0);
    const row = (y, name, color) => `<text x="0" y="${y + 6}" font-size="${fs}" font-weight="700" fill="${color}">${name}</text>`;
    let g = row(52, "Your clock", "var(--hostline)") + row(142, "Chip's reply", "var(--chipline)");
    let d = `M${X0} 32`;
    for (let i = 8; i <= 12; i++) d += `H${x(i * T)}V72` + (i < 12 ? `H${x((i + .5) * T)}V32` : `H${X1}`);
    g += `<path d="${d}" fill="none" stroke="var(--hostline)" stroke-width="3"/>`;
    if (view) {
      const at = view.reply.seen;
      let level = 1;
      for (const [t, v] of at) if (t <= ta) level = v;
      const y = v => v ? 122 : 162;
      let p = `M${X0} ${y(level)}`;
      for (const [t, v] of at) if (t > ta && t < tb) p += `H${x(t)}V${y(v)}`;
      g += `<path d="${p}H${X1}" fill="none" stroke="var(--chipline)" stroke-width="3"/>`;
      const f = x(9 * T), c = x(9 * T + view.off * 20);        // how far the change is from the fall of the clock
      if (Math.abs(c - f) > 10) g += `<path d="M${f} 78V104M${c} 90V112" stroke="var(--ink)" stroke-width="1.5" stroke-dasharray="4 3"/><path d="M${f} 97H${c}" stroke="var(--ink)" stroke-width="2"/><path d="M${c} 97l${c > f ? "-9 -5v10z" : "9 -5v10z"}" fill="var(--ink)"/>`;
    } else g += `<path d="M${X0} 142H${X1}" stroke="var(--none)" stroke-width="3" stroke-dasharray="9 7"/>`;
    g += row(222, "You read", "var(--hostline)");
    if (hidden && !range) g += `<text x="${X0}" y="228" font-size="${fs}" fill="var(--soft)">hidden until the chip has answered</text>`;
    else for (let i = 8; i < 12; i++) {
      const c = x(i * T + host.read), v = view ? view.reply.bits[i] : null, ok = v === EXPECT[i - 8];
      const col = v === null || ok ? "var(--hostline)" : "var(--badline)";
      g += `<path d="M${c} 26V204" stroke="${col}" stroke-width="2" stroke-dasharray="2 4"/>`;
      if (v !== null) g += `<circle cx="${c}" cy="222" r="${small ? 14 : 17}" fill="${ok ? "var(--host)" : "var(--bad)"}" stroke="${col}" stroke-width="2"/><text x="${c}" y="228" font-size="18" font-weight="700" text-anchor="middle" fill="var(--ink)">${v}</text><text x="${c}" y="262" font-size="15" text-anchor="middle" fill="${ok ? "var(--soft)" : "var(--badline)"}">${ok ? "right" : "wrong"}</text>`;
      else g += `<circle cx="${c}" cy="222" r="7" fill="var(--hostline)"/>`;
    }
    W.innerHTML = g;
  }

  // ---- the positions tried so far ----
  function drawStrip() {
    const x = o => 8 + (o + 64) * (width - 16) / 128, bw = Math.max(1.8, width / 180), fs = width < 560 ? 13 : 15;
    let g = `<path d="M2 62H${width - 2}" stroke="var(--line)" stroke-width="1.5"/><path d="M${x(0)} 62V70" stroke="var(--line)" stroke-width="1.5"/>`;
    g += `<text x="${x(0)}" y="86" font-size="${fs}" text-anchor="middle" fill="var(--soft)">your clock falls</text><text x="2" y="86" font-size="${fs}" fill="var(--soft)">64 steps earlier</text><text x="${width - 2}" y="86" font-size="${fs}" text-anchor="end" fill="var(--soft)">63 steps later</text>`;
    for (const [o, ok] of tried) g += ok ? `<rect x="${x(o) - bw / 2}" y="30" width="${bw}" height="32" fill="var(--chipline)"/>` : `<rect x="${x(o) - bw / 2}" y="50" width="${bw}" height="12" fill="var(--badline)"/>`;
    if (range) {
      const a = x(range[0]) - 3, b = x(range[1]) + 3;
      g += `<path d="M${a} 26V19H${b}V26" fill="none" stroke="var(--ink)" stroke-width="2"/><text x="${(a + b) / 2}" y="13" font-size="16" font-weight="700" text-anchor="middle" fill="var(--ink)">read right: step ${range[0]} to ${range[1]}</text>`;
    } else if (!tried.length) g += `<text x="${width / 2}" y="40" font-size="${fs}" text-anchor="middle" fill="var(--soft)">Each try puts the change of the reply at one step.</text>`;
    STRIP.innerHTML = g;
  }

  function resize() {                                          // both drawings are made for the width that they have
    const w = Math.round(W.clientWidth);
    if (!w || w === width) return;
    width = w; X0 = w < 560 ? 92 : 150; X1 = w - 4;
    W.setAttribute("viewBox", `0 0 ${w} 286`); STRIP.setAttribute("viewBox", `0 0 ${w} 104`);
    drawWires(); drawStrip();
  }

  // ---- the two numbers ----
  function limits() {                                          // the values for which the whole range lies inside the 128 steps
    const lo = Math.max(340, host.bit - 1180), hi = Math.min(host.bit - 110, 1280);
    host.read = Math.min(hi, Math.max(lo, host.read));
    $("read").min = lo; $("read").max = hi; $("read").value = host.read;
  }
  function show() {
    $("bitv").innerHTML = hidden ? "hidden" : `${host.bit} ns <small>(${(1000 / host.bit).toFixed(2)} MHz)</small>`;
    $("readv").innerHTML = hidden ? "hidden" : `${host.read} ns <small>after your clock falls</small>`;
    for (const id of ["bit", "read"]) $(id).style.visibility = hidden ? "hidden" : "";      // the sliders still stand at the numbers before these
  }
  function clear() {
    view = range = null; tried = []; views = [];
    for (const id of ["a0", "a1", "b0", "b1", "c0", "c1"]) $(id).textContent = "-";
  }
  function moved() {
    if (job) return;
    hidden = false; host = { bit: +$("bit").value, read: +$("read").value };
    limits(); clear(); show(); drawWires(); drawStrip();
    $("say").textContent = "The dots mark when you read. Start the search when your numbers are set.";
  }

  // ---- the search, a few milliseconds per frame ----
  const steps = n => `${Math.abs(n)} step${Math.abs(n) === 1 ? "" : "s"}`;
  let low = 0, high = 0;
  function offset(k) {                                         // the same plan as in the program: 32 coarse tries, then 8 at each end
    if (k < 32) return (k - 16) * 4;
    if (k === 32) {
      let best = [16, 16], from = -1;
      for (let i = 0; i <= 32; i++) {
        const ok = i < 32 && tried[i][1];
        if (ok && from < 0) from = i;
        if (!ok && from >= 0) { if (i - from > best[1] - best[0] + 1 || !tried[best[0]][1]) best = [from, i - 1]; from = -1; }
      }
      low = (best[0] - 16) * 4 - 4; high = (best[1] - 16) * 4 - 3;
    }
    return k < 40 ? low + k - 32 : high + k - 40;
  }
  function round(k, ok, reply) {
    const off = offset(k);
    view = { reply, off }; tried.push([off, ok]); views.push(view);
    const where = off ? `${steps(off)} ${off < 0 ? "before" : "after"} your clock falls` : "as your clock falls";
    $("say").textContent = `Try ${k + 1} of 48: the reply changes ${where}. ${ok ? "All four bytes read right." : "Read wrong."}`;
    drawWires(); drawStrip();
    hold = performance.now() + (slow ? 115 : 0);
  }
  function done(r) {
    hidden = false; range = [r.first, r.last];
    const middle = (r.first + r.last) / 2;                     // the program replies there from now on: show the try closest to it
    view = views.reduce((a, b) => Math.abs(b.off - middle) < Math.abs(a.off - middle) ? b : a);
    const put = (i, a, b) => { $("a" + i).textContent = a.toFixed(0) + " ns"; $("b" + i).textContent = b + " ns"; $("c" + i).textContent = Math.abs(a - b).toFixed(0) + " ns"; };
    put(0, r.bit, host.bit); put(1, r.read, host.read);
    $("bit").value = host.bit; limits(); show(); drawWires(); drawStrip();
    $("say").textContent = "Done. The chip kept only the first and the last step that you read right. From now on it replies in the middle of the two, as shown here.";
    lock(false);
  }
  const lock = on => { for (const id of ["go", "blind", "bit", "read"]) $(id).disabled = on; };
  function frame(now) {
    if (!job) return;
    if (now >= hold) {
      const end = performance.now() + 12, n = tried.length;
      let r;
      do r = job.next(); while (!r.done && tried.length === n && performance.now() < end);
      if (r.done) { const f = job.end; job = null; f(r.value); return; }
    }
    requestAnimationFrame(frame);
  }
  function run(gen, end) { job = gen; job.end = end; lock(true); requestAnimationFrame(frame); }
  function start() {
    clear(); show(); drawWires(); drawStrip();
    $("say").textContent = "The chip listens to your clock first.";
    const c0 = board.clocks;
    run(search(board, host, round), r => { $("clk").textContent = (Math.round((board.clocks - c0) / 1e4) * 1e4).toLocaleString("en"); done(r); });
  }
  $("host").addEventListener("submit", e => { e.preventDefault(); if (!job) { hidden = false; start(); } });
  $("blind").addEventListener("click", () => {
    if (job) return;
    const bit = 900 + 10 * Math.floor(Math.random() * 81), lo = Math.max(340, bit - 1180), hi = Math.min(bit - 110, 1280);
    host = { bit, read: 10 * Math.round((lo + Math.random() * (hi - lo)) / 10) };
    hidden = true; start();
  });
  $("bit").addEventListener("input", moved); $("read").addEventListener("input", moved);
  limits(); show(); resize();
  new ResizeObserver(resize).observe(W);
  run(board.start(PROGRAM), () => { lock(false); moved(); });
}
