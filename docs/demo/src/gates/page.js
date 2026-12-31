// 배치를 돌리는 시연의 화면: 실행 속도와 한 clock 씩 가기, 배선과 상대가 읽은 것, 원본 모형과의 대조, 셀 하나의 고장과 수리
"use strict";
{
  const $ = id => document.getElementById(id), W = $("w"), T = TABLES, F = T.first;
  const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const num = v => v.toLocaleString("en-US");
  const BLOCK = { core0: "Core 0 (processors 0 and 1)", pblock0: "Protocol Block 0", core1: "Core 1 (processors 2 and 3)", pblock1: "Protocol Block 1", delay: "Delay lines at the pins", capture: "Capture", launcher: "Edge launcher", rest: "Host link, self test, queues", clock: "Clock tree" };
  const ONE = "Its output is ";
  const KIND = {                                              // what a cell does, in words
    inv: "Inverter. " + ONE + "the opposite of its input.", buf: "Buffer. It passes its input on, stronger.", dlygate4sd3: "Delay cell. It passes its input on, a little later.",
    and2: "AND", and3: "AND", and4: "AND", or2: "OR", or3: "OR", or4: "OR", nand2: "NAND", nand3: "NAND", nand4: "NAND", nor2: "NOR", nor3: "NOR", nor4: "NOR",
    nand2b: "NAND with one input inverted.", nand3b: "NAND with one input inverted.", nor2b: "NOR with one input inverted.",
    xor2: "XOR. " + ONE + "1 when its two inputs differ.", xnor2: "XNOR. " + ONE + "1 when its two inputs are the same.",
    a21o: "AND-OR. " + ONE + "(A1 and A2) or B1.", a21oi: "AND-OR-invert. " + ONE + "the opposite of (A1 and A2) or B1.", o21ai: "OR-AND-invert. " + ONE + "the opposite of (A1 or A2) and B1.",
    a22oi: "AND-OR-invert. " + ONE + "the opposite of (A1 and A2) or (B1 and B2).", a221oi: "AND-OR-invert. " + ONE + "the opposite of (A1 and A2) or (B1 and B2) or C1.",
    mux2: "Switch. S picks one of its two inputs.", mux4: "Switch. S0 and S1 pick one of its four inputs.", dfrbpq: "Flip-flop. It stores one bit and takes a new one at the clock edge.",
  };
  const GATE = { AND: "1 only when all its inputs are 1.", OR: "0 only when all its inputs are 0.", NAND: "0 only when all its inputs are 1.", NOR: "1 only when all its inputs are 0." };
  const what = k => { const s = KIND[k.replace(/_\d+$/, "")]; return GATE[s] ? `${s} gate. ${ONE}${GATE[s]}` : s; };
  const NAME = { uart: "UART", i2c: "I2C sensor", spi: "SPI flash", leds: "LED strip" }, OTHER = { uart: "terminal", i2c: "computer", spi: "computer", leds: "LED strip" };
  const RATES = [1, 5, 20, 100, 300, 1000, 3000, 10000, 20000, Infinity];
  let id = "uart", run = null, work = null, playing = false, last = 0, credit = 0, reached = null, chosen = null, broken = null, drawn = 0, timer = 0, ticket = 0, from = [0, 0];

  // ---- the wires ----
  let width = 0;
  function wires() {
    if (!width) return;
    const { pins, span, view } = CASES[id], names = PROGRAMS.find(p => p.id === id).pins, ROW = 66, height = pins.length * ROW + 20, b = run && run.phase !== "load" ? run.bench : null;
    // from t0 on, len ns. view: the bits are too fine to see all at once, so the last ones, and after the run the first ones
    const start = b ? b.t0 : 0, len = view || (b ? Math.max(span, b.trace[b.trace.length - 1][0] - start + 2000) : span), done = b && run.phase === "done", first = done && view && b.device.marks[0];
    const t0 = !b || !view ? start : first ? first[1] - 500 : Math.max(start, b.now() - len), x = t => Math.max(2, Math.min(width - 2, 2 + (t - t0) / len * (width - 4)));
    let g = "";
    pins.forEach((p, k) => {
      const top = k * ROW, y = v => top + (v ? 38 : 58), path = {};
      g += `<text x="2" y="${top + 13}" font-size="14" font-weight="700" fill="var(--ink)">${names[k]}${first ? ", its 24 bits" : ""}</text>`;
      if (!b) { g += `<path d="M2 ${y(1)}H${width - 2}" stroke="var(--none)" stroke-width="2" stroke-dasharray="4 5"/>`; return; }
      let was = null;
      b.trace.forEach(([t, bus, chip, other], i) => {
        const till = i + 1 < b.trace.length ? b.trace[i + 1][0] : b.now();
        if (till < t0 || t > t0 + len) return;
        const v = bus >> p & 1, who = chip >> p & 1 ? "chipline" : other >> p & 1 ? "hostline" : "none";
        path[who] = (path[who] || "") + `M${x(t).toFixed(1)} ${y(was === null ? v : was)}V${y(v)}H${x(till).toFixed(1)}`;
        was = v;
      });
      for (const who in path) g += `<path d="${path[who]}" fill="none" stroke="var(--${who})" stroke-width="2"/>`;
      if (b.device) for (const [pin, m0, m1, text, ok] of b.device.marks) if (pin === p && m1 > t0 && m0 < t0 + len) {
        const w = x(m1) - x(m0), s = String(text), fits = (ok ? [s, s.split(" ")[0], s.replace("0x", "")] : [s, s.replace(" bit", ""), "?"]).find(q => w > 7.6 * q.length + 2);
        if (fits) g += `<text x="${(x(m0) + x(m1)) / 2}" y="${top + 32}" font-size="13" font-weight="700" text-anchor="middle" fill="var(--${ok ? "ink" : "badline"})">${fits.replace(/[&<>]/g, c => `&#${c.charCodeAt(0)};`)}</text>`;
      }
    });
    const unit = [2, 5, 10, 20, 50, 100, 200, 500].find(u => len / 1000 / u <= width / 70) || 1000, from = Math.ceil((t0 - start) / 1000 / unit) * unit;
    for (let u = from; start + u * 1000 < t0 + len * .93; u += unit) g += `<text x="${x(start + u * 1000)}" y="${height - 4}" font-size="12" fill="var(--soft)">${u}${u === from ? " us" : ""}</text>`;
    W.setAttribute("viewBox", `0 0 ${width} ${height}`);
    W.innerHTML = g;
  }

  // ---- what the other side read, and the comparison ----
  function result() {
    const box = $("dev"), done = run && run.phase === "done", [read, want, ok, back] = run && run.phase !== "load" ? verdict(run) : ["", "", true, ""], no = done && !ok, word = read === want;
    const big = t => make("p", { className: no ? "big no" : "big", textContent: t || "\u00a0" }), fine = t => make("p", { className: "fine", textContent: t, style: "margin:2px 0 0" });
    if (id === "uart") box.replaceChildren(make("h3", { textContent: "The terminal reads" }), big(read || (done ? "nothing" : "")), fine("The computer gave the chip the word Hello. The terminal answers in capitals."), fine(`The computer got back: ${back || (done ? "nothing" : "")}`), fine(/0x/.test(read + back) ? "0x and two digits: a byte that is not a character." : ""));
    if (id === "i2c") box.replaceChildren(make("h3", { textContent: "The computer reads" }), big(run && run.bench.got.length > 3 || done ? read || "nothing" : ""), fine("The sensor at the other end is at 23.5 \u00b0C."));
    if (id === "spi") box.replaceChildren(make("h3", { textContent: "The computer reads" }), big(read || (done ? "nothing" : "")), fine("Right is FF EF 40 18: one byte while it asks, then the name of the flash."));
    if (id === "leds") {
      const c = run && run.bench.device ? run.bench.device.colors : [];
      box.replaceChildren(make("h3", { textContent: "The LEDs show" }), make("div", { className: "row", role: "img", ariaLabel: read || "dark" }, ...COLORS.map((_, i) => make("i", { style: c[i] ? `background:rgb(${c[i]})` : "" }))), fine("The computer sent"), make("div", { className: "row" }, ...COLORS.map(v => make("i", { style: `background:rgb(${v})` }))));
    }
    $("eq").textContent = !run ? "The page also runs the Verilog source with the same inputs and compares the 24 outputs."
      : run.same === run.half ? `At all ${num(run.half)} half clocks so far the 24 outputs were the same.`
      : `The 24 outputs were the same at ${num(run.same)} of ${num(run.half)} half clocks. The first difference came at clock ${num(run.first + 1 >> 1)}.`;
    if (done) {
      say(no ? { uart: word ? "The terminal read the word, but the computer got something else back." : "The terminal read something else.", leds: "The strip shows other colors." }[id] || "The computer read something else." : { uart: "The terminal read the word, and the computer got the answer.", i2c: "The computer read the temperature.", spi: "The flash gave its name.", leds: "The strip shows the right colors." }[id], no);
      if (run.same === run.half) $("eq").textContent = `The 24 outputs were the same at all ${num(run.half)} half clocks.`;
    }
    effect(done, read, want, ok, back);
  }
  const called = c => { const s = T.nets[c] || T.names[c], n = T.names[c]; return s === n || s.length > 40 ? n : `${n} (${s})`; };
  function effect(done, read, want, ok, back) {
    if (!broken) { $("effect").textContent = ""; return; }
    const it = `With the cell ${called(broken[0])} held at ${broken[1]}`;
    put($("effect"), !run || !done ? run && run.first ? `${it}, the outputs left those of the source at clock ${num(run.first + 1 >> 1)}.` : ""
      : !run.first ? `${it}, nothing at the pins changed in this run. Try the other value, another program, or a cell that lights up: most cells belong to parts that one program does not use.`
      : `${it}, ${id === "leds" ? read : ok ? `the ${OTHER[id]} still read the right thing` : id === "uart" && read === want ? `the terminal still read the word, but the computer got back \u201c${back || "nothing"}\u201d instead of \u201cHELLO\u201d` : `the ${OTHER[id]} read ${read ? "\u201c" + read + "\u201d" : "nothing"} instead of \u201c${want}\u201d`}. The outputs first differed from those of the source at clock ${num(run.first + 1 >> 1)}.`);
  }
  const put = (e, t) => { if (e.textContent !== t) e.textContent = t; };      // a screen reader hears only what is new
  const say = (t, no) => { put($("say"), t); $("say").className = no ? "no" : ""; };

  // ---- a run ----
  function start() {
    run = makeRun(T, id, broken); work = run.work(); DIE.dark(); DIE.bright = false; credit = 0; drawn = 0;
    $("spot").textContent = ""; $("effect").textContent = "";
  }
  function go(on) {
    playing = on; last = performance.now(); from = [last, 0];      // since when it plays, and the clocks since then
    $("go").textContent = on ? "Pause" : run && run.phase !== "done" ? "Go on" : run ? "Run again" : "Run";
    cancelAnimationFrame(ticket);
    if (on) ticket = requestAnimationFrame(frame);
  }
  const phase = () => run.phase === "load" ? `The computer loads the program (${run.words} words) through the pins.` : "The program runs.";
  function clocks(n, until) {                                 // n clocks, or as many as fit until that moment
    const b = run.bench, c0 = b.clocks;
    b.every = n - 64 > 0 ? 127 : 1;
    while (b.clocks - c0 < n && performance.now() < until) {
      if (b.clocks - c0 + 64 > n) b.every = 1;
      if (work.next().done) { work = null; break; }
    }
    return b.clocks - c0;
  }
  function show(done, fade) {                                 // after some clocks: the light, the wires, the numbers
    const [cells, sum] = DIE.light(run.gates, done, fade);
    DIE.paint();
    if (done === 1) $("spot").textContent = `Clock ${num(run.bench.clocks)}: ${num(cells)} cells switched in this clock, and the clock tree.`;
    else $("spot").textContent = `Clock ${num(run.bench.clocks)}: about ${num(Math.round(sum / done))} outputs change in every clock, and the clock tree.`;
    if (chosen !== null) facts();
  }
  function frame(now) {
    if (!playing) return;
    const rate = RATES[+$("speed").value], dt = Math.min(100, now - last);
    last = now;
    credit = rate === Infinity ? Infinity : Math.min(credit + rate * dt / 1000, rate / 5 + 1);
    if (credit >= 1) {
      const at = performance.now(), done = clocks(rate === Infinity ? 1e9 : Math.floor(credit), at + (rate === Infinity ? 45 : 14));
      from[1] += done;
      credit -= done;
      if (done) show(done, rate < 30 ? 0 : .8);
      if (now - drawn > 90 || !work) { drawn = now; if (work) say(phase()); wires(); result(); }
      if (!work) { reached = rate === Infinity ? from[1] / (performance.now() - from[0]) * 1000 : null; rated(); go(false); settle(); return; }
    }
    ticket = requestAnimationFrame(frame);
  }
  function settle() {                                         // the end of a run: the light goes out slowly
    clearTimeout(timer);
    let k = 0;
    const out = () => { if (playing || work) return; if (++k > 40) { DIE.dark(); DIE.bright = true; DIE.paint(); return; } for (let c = 0; c < T.n; c++) DIE.heat[c] *= .88; DIE.paint(); requestAnimationFrame(out); };
    timer = setTimeout(out, 500);
  }
  $("go").onclick = () => { if (playing) return go(false); if (!work) start(); go(true); };
  $("step").onclick = () => {
    if (playing) go(false);
    if (!work) start();
    show(clocks(1, Infinity) || 1, 0);
    if (work) say(phase());
    wires(); result(); go(false);
  };
  const rated = () => { const r = RATES[+$("speed").value]; $("rate").textContent = r === Infinity ? "as fast as possible" + (reached ? `: ${num(Math.round(reached / 1000) * 1000)} clocks a second` : "") : `${num(r)} clock${r > 1 ? "s" : ""} a second`; $("speed").setAttribute("aria-valuetext", $("rate").textContent); };
  $("speed").oninput = () => { credit = 0; reached = null; from = [performance.now(), 0]; rated(); };
  function choose(v) {
    const was = broken;
    id = v; broken = null; DIE.broken = null; run = work = null; playing = false;
    for (const e of $("pick").children) e.setAttribute("aria-pressed", e.value === v);
    $("tries").replaceChildren(...CASES[v].breaks.map(b => {
      const e = make("button", { type: "button", textContent: b.label });
      e.onclick = () => { pick(T.names.indexOf(b.cell)); hold(b.value, e); };
      return e;
    }));
    DIE.dark(); DIE.bright = true; say(was ? "The chip is whole again." : ""); $("spot").textContent = ""; pick(null); go(false); wires(); result();
  }

  // ---- one cell ----
  function facts() {
    const c = chosen, k = T.kinds[T.kind[c]], tree = c >= F.tree, inputs = k[1].split(" "), rows = [];
    const add = (a, b) => rows.push(make("dt", { textContent: a }), make("dd", {}, b));
    add("Kind", `${k[0]}. ${what(k[0])}`);
    const tip = CASES[id].breaks.find(b => b.cell === T.names[c]);
    if (tip) add("Here", tip.note);
    add("Name", make("code", { textContent: T.names[c] }));
    if (T.nets[c]) add(T.isFF[c] ? "Stores" : "Drives", make("code", { textContent: T.nets[c] }));
    add("Block", BLOCK[T.blocks[T.block[c]]]);
    if (broken && broken[0] === c) add("Now", `held at ${broken[1]}`);
    else if (run) {
      add("Switched", `${num(run.gates.changes(c))} times in ${num(run.bench.clocks)} clocks`);
      if (!tree) add("Now", (T.isFF[c] ? "" : inputs.map((p, i) => `${p} = ${run.gates.now[T.read[T.pin[c] + i]]}`).join(", ") + ", ") + `output = ${run.gates.now[c]}`);
    }
    $("facts").replaceChildren(...rows);
  }
  function pick(c) {
    chosen = c; DIE.chosen = c;
    $("card").hidden = c === null;
    $("quick").hidden = c === null;
    if (c !== null) { facts(); DIE.show(c); $("to").textContent = `${T.isFF[c] ? "Flip-flop" : T.kinds[T.kind[c]][0]} ${T.nets[c] || T.names[c]}`; }
    buttons(); DIE.paint();
  }
  function buttons() {
    const mine = broken && broken[0] === chosen;
    $("h0").setAttribute("aria-pressed", !!mine && broken[1] === 0); $("h1").setAttribute("aria-pressed", !!mine && broken[1] === 1);
    for (const p of "hq") for (const v of [0, 1]) $(p + v).disabled = !!mine && broken[1] === v;
    $("fix").hidden = !broken;
    if (!broken) for (const e of $("tries").children) e.setAttribute("aria-pressed", false);
  }
  function hold(v, from) {
    broken = [chosen, v]; DIE.broken = broken;
    for (const e of $("tries").children) e.setAttribute("aria-pressed", e === from);
    buttons(); start(); go(true);
  }
  $("h0").onclick = $("q0").onclick = () => hold(0); $("h1").onclick = $("q1").onclick = () => hold(1);
  $("fix").onclick = () => { broken = null; DIE.broken = null; buttons(); start(); go(true); };
  $("near").onclick = () => DIE.show(chosen, 14);

  // ---- the picture: press, drag, zoom, keys ----
  const D = $("die"), points = new Map();
  let moved = 0, gap = 0;
  const part = e => { const r = D.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; };
  D.addEventListener("pointerdown", e => { points.set(e.pointerId, part(e)); moved = points.size > 1 ? 1 : 0; gap = 0; D.setPointerCapture(e.pointerId); });
  D.addEventListener("pointermove", e => {
    const p = part(e), q = points.get(e.pointerId);
    if (!q) return;
    moved += Math.hypot(p[0] - q[0], p[1] - q[1]);
    points.set(e.pointerId, p);
    if (points.size === 2) {
      const [a, b] = [...points.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
      if (gap) DIE.zoom(d / gap, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      gap = d;
    } else if (DIE.zoomed > 1) DIE.pan(p[0] - q[0], p[1] - q[1]);
  });
  const up = e => { const p = points.get(e.pointerId); points.delete(e.pointerId); if (p && e.type === "pointerup" && moved < .012) { const c = DIE.at(...p), m = c === null && DIE.memory(...p); if (c !== null) pick(c); else if (m) $("spot").textContent = `${m}. The page computes it as a whole; only logic cells can be broken.`; } };
  D.addEventListener("pointerup", up); D.addEventListener("pointercancel", up);
  D.addEventListener("dblclick", e => DIE.zoom(2.5, ...part(e)));
  D.addEventListener("wheel", e => { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); DIE.zoom(Math.exp(-e.deltaY * .004), ...part(e)); }, { passive: false });
  D.addEventListener("keydown", e => {
    const go = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (go) { const c = DIE.neighbor(chosen, ...go); if (c !== null) { pick(c); $("spot").textContent = BLOCK[T.blocks[T.block[c]]]; } }
    else if (e.key === "+" || e.key === "=") $("in").click(); else if (e.key === "-") $("out").click(); else if (e.key === "0") $("all").click(); else return;
    e.preventDefault();
  });
  const middle = f => { if (chosen !== null && f > 1) DIE.show(chosen, Math.min(40, DIE.zoomed * f)); else DIE.zoom(f); };
  $("in").onclick = () => middle(2); $("out").onclick = () => middle(.5); $("all").onclick = () => DIE.all();

  // ---- the page ----
  const total = T.blocks.map((_, b) => T.block.reduce((a, v, c) => a + (v === b && DIE.width[c] > 0), 0)), cells = total.reduce((a, v, b) => a + (T.blocks[b] !== "none" ? v : 0), 0);
  const flops = T.isFF.reduce((a, v) => a + v, 0);
  $("n1").textContent = num(cells);
  $("n2").textContent = `It has ${num(cells)} cells that do logic, ${num(flops)} of them flip-flops, and five memories. Each cell is computed from its truth table, and again only when an input has changed. The ${num(total[T.blocks.indexOf("clock")])} buffers and inverters of the clock tree change at every edge of the clock; the page follows them only once. The memories do what the simulation model of the PDK says.`;
  $("legend").append(...T.blocks.filter(b => BLOCK[b]).map(b => {
    const e = make("button", { type: "button" }, make("i", { style: `background:rgb(${COLOR[b]})` }), BLOCK[b] + " ", make("span", { textContent: num(total[T.blocks.indexOf(b)]) }));
    e.setAttribute("aria-pressed", false);
    e.onclick = () => { const on = e.getAttribute("aria-pressed") !== "true"; for (const x of $("legend").children) x.setAttribute("aria-pressed", x === e && on); DIE.only = on ? T.blocks.indexOf(b) : null; };
    return e;
  }));
  $("pick").append(...Object.keys(CASES).map(v => { const e = make("button", { type: "button", value: v, textContent: NAME[v] }); e.onclick = () => choose(v); return e; }));
  $("speed").value = 6; rated();
  new ResizeObserver(() => DIE.size()).observe(D);
  new ResizeObserver(() => { const w = Math.round(W.clientWidth); if (w && w !== width) { width = w; wires(); } }).observe(W);
  choose("uart");
}
