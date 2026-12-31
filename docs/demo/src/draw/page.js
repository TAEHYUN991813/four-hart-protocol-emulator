// 그려 보기 시연의 화면: 칸을 누를 때마다 프로그램을 다시 만들고 칩에서 돌려, 파형과 읽개가 읽은 글자를 그림
"use strict";
{
  const $ = id => document.getElementById(id), W = $("w"), LEFT = 6, HOME = "https://taehyun991813.github.io/four-hart-protocol-emulator/demo/draw.html";
  const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const time = ns => ns >= 1e6 ? +(ns / 1e6).toPrecision(4) + " ms" : ns >= 1000 ? +(ns / 1000).toPrecision(4) + " us" : ns + " ns";
  const bench = makeBench(makeChip());
  const ALL = [...Array.from({ length: 19 }, (_, i) => i + 7), 30, 35, 40, 50, 60, 75, 100, 125, 150, 200, 250, 375, 500, 750, 1000, 1500, 2500, 5000, 7500, 10417, 14062, 25000, 40000, 65535];
  let d = null, job = null, STEPS = ALL, words = null, source = "", found = null, view = [0, 1e4], width = 0;

  // ---- the drawing ----
  const PARTS = { zero: [1, MOST.bit], one: [1, MOST.bit], preamble: [0, MOST.mark], postamble: [0, MOST.mark] }, NAMES = { zero: "0", one: "1", preamble: "start", postamble: "end" };
  function cells(id) {
    const box = $(id), a = d[id], other = d[{ zero: "one", one: "zero", preamble: "postamble", postamble: "preamble" }[id]], had = [...box.children].indexOf(document.activeElement);
    box.style.setProperty("--n", Math.max(a.length, other.length, PARTS[id][0] ? 5 : 8));
    box.replaceChildren(...a.map((v, i) => {
      const e = make("button", { type: "button", className: (v ? "hi" : "") + (i && v !== a[i - 1] ? " up" : ""), ariaLabel: `Step ${i + 1} of the ${NAMES[id]}: ${v ? "high" : "low"}` });
      e.onclick = () => change({ [id]: a.map((x, k) => k === i ? 1 - x : x) });
      return e;
    }), ...a.length ? [] : [make("span", { textContent: "none" })]);
    if (had >= 0 && box.children[had]) box.children[had].focus();
    const [less, more] = $(id + "_n").children;
    less.disabled = a.length <= PARTS[id][0]; more.disabled = a.length >= PARTS[id][1];
  }
  for (const id in PARTS) $(id + "_n").append(
    make("button", { type: "button", textContent: "\u2212", ariaLabel: `One step less in the ${NAMES[id]}`, onclick: () => change({ [id]: d[id].slice(0, -1) }) }),
    make("button", { type: "button", textContent: "+", ariaLabel: `One step more in the ${NAMES[id]}`, onclick: () => change({ [id]: [...d[id], d[id].length ? d[id][d[id].length - 1] : 1 - d.idle] }) }));
  const same = but => EXAMPLES.find(e => toLink({ ...e, text: d.text, ...but }) === toLink(d));      // the example with this drawing, the text left aside
  function controls() {
    for (const id in PARTS) cells(id);
    for (const id of ["idle", "order"]) for (const e of $(id).children) e.setAttribute("aria-pressed", e.value === String(d[id]));
    STEPS = ALL.filter(v => v >= shortest(d));
    $("step").max = STEPS.length - 1;
    $("least").textContent = `at least ${shortest(d) * 40} ns for this drawing`;
    $("step").value = STEPS.reduce((b, v, i) => Math.abs(v - d.slot_ticks) < Math.abs(STEPS[b] - d.slot_ticks) ? i : b, 0);
    $("stepv").textContent = time(d.slot_ticks * 40);
    $("step").ariaValueText = $("stepv").textContent;
    if ($("text").value !== d.text) $("text").value = d.text;
    const like = same({ slot_ticks: d.slot_ticks, gap_ticks: d.gap_ticks });
    for (const e of $("pick").children) e.setAttribute("aria-pressed", !!like && e.value === like.id);
    $("note").textContent = !like ? "Your drawing." : like.note + (like.slot_ticks !== d.slot_ticks ? ` Its own step lasts ${time(like.slot_ticks * 40)}.` : "");
  }
  const take = x => { d = { ...x, slot_ticks: Math.max(x.slot_ticks, shortest(x)) }; controls(); };       // the chip needs a shortest step to fetch the next bit
  let wait;
  function change(what, later) {                               // a new drawing: show it, keep it in the address, run it
    take({ ...d, ...what });
    try { history.replaceState(null, "", toLink(d)); } catch (e) { /* a browser that does not allow it for a file */ }
    clearTimeout(wait); wait = setTimeout(start, later ? 250 : 0);
  }
  $("pick").append(...EXAMPLES.map(e => make("button", { type: "button", value: e.id, textContent: e.name, onclick: () => change(e) })),
    make("button", { type: "button", className: "go", textContent: "Surprise me", onclick: () => change(surprise(Math.random, d.text || "Hello")) }));
  $("step").oninput = () => change({ slot_ticks: STEPS[$("step").value] }, true);
  $("text").oninput = () => change({ text: $("text").value.replace(/[^ -~]/g, "") }, true);
  for (const id of ["idle", "order"]) for (const e of $(id).children) e.onclick = () => change({ [id]: id === "idle" ? +e.value : e.value });

  // ---- one run ----
  function say(text, no, why, fix) {
    $("say").textContent = text; $("say").className = no ? "no" : ""; $("why").textContent = why || "";
    $("fix").hidden = !fix;
    $("fix").replaceChildren(...fix ? [make("button", { type: "button", className: "go", textContent: fix[0], onclick: () => change(fix[1]) })] : []);
  }
  const quote = m => `\u201c${asText(m.bytes)}\u201d`;
  function stop([text, why, ...fix]) {                         // nothing to run
    job = found = words = null; source = ""; $("result").ariaBusy = "false";
    say(text, true, why, fix); $("tiles").replaceChildren(); $("wires").className = "old"; $("size").textContent = "No program"; $("asm").textContent = "";
    for (const id of ["copy", "save"]) $(id).disabled = true;
  }
  function start() {
    const twins = d.zero.join() === d.one.join() && explain(d, null), like = same();
    if (twins) return stop(twins);
    source = generate(specOf(d, like ? `${like.name}, from the page "Draw your own protocol"` : 'From the page "Draw your own protocol"'));
    words = assemble(source).words;
    $("asm").textContent = source; $("size").textContent = `The program for it: ${words.length} instructions`;
    for (const id of ["copy", "save"]) $(id).disabled = false;
    if (!d.text) { job = found = null; $("result").ariaBusy = "false"; $("tiles").replaceChildren(); $("wires").className = "old"; return say("Type a text to send.", true); }
    $("result").ariaBusy = "true";
    run();
  }
  function run() {
    const bytes = [...d.text].map(c => c.charCodeAt(0)), total = levelsOf(d, bytes).length * d.slot_ticks * 2, slow = total > 5e5, mine = job = sendText(bench, words, d, bytes), what = d;
    const c0 = bench.clocks;
    let begun = false;
    const fast = ["Send it 100 times faster", { slot_ticks: Math.round(d.slot_ticks / 100), gap_ticks: Math.round(d.gap_ticks / 100) }];
    const frame = () => {
      if (job !== mine) return;
      const end = performance.now() + 14;
      let r;
      do r = job.next(); while (!r.done && performance.now() < end);
      if (r.done) { job = null; result(what); return; }
      if (slow) {                                              // a slow code: the wire grows on the screen
        if (!begun) { begun = true; found = null; $("tiles").replaceChildren(); $("wires").className = ""; say("", false, `At its real speed the message lasts ${time(total * 20)}. The page computes every clock of it.`, fast); }
        const part = Math.min(99, Math.floor(100 * (bench.clocks - c0) / (total + 2e4)));
        const now = `The chip is sending: ${part} %`;
        if ($("say").textContent !== now) $("say").textContent = now;
        view = [bench.t0 - 2 * d.slot_ticks * 40, bench.t0 + total * 20 + 4 * d.slot_ticks * 40]; draw();
      }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }
  function result(what) {
    const r = readWire(wireOf(bench, 0), what), reason = explain(what, r), sent = what.text;
    $("wires").className = ""; $("result").ariaBusy = "false";
    found = r.why ? null : r.messages[0];
    if (found) {
      const right = asText(found.bytes) === sent;
      say(right ? `The reader got ${quote(found)}.` : `The reader got ${quote(found)}, but the text was \u201c${sent}\u201d.`, !right, "It saw only the wire below and your drawing.");
      const bits = found.parts.filter(x => typeof x[0] === "number");
      $("tiles").replaceChildren(...found.bytes.map((v, i) => make("button", { type: "button", onclick: () => { look(bits[8 * i][1], bits[8 * i + 7][2]); draw(); } }, asText([v]) === " " ? "\u2423" : asText([v]), make("small", { textContent: bits.slice(8 * i, 8 * i + 8).map(x => x[0]).join("") }))));
      look(found.parts[0][1], bits[7][2]);
    } else {
      $("tiles").replaceChildren();
      const two = r.messages.slice(0, 2).map(quote);
      say(reason && reason[0] ? reason[0] : two.length > 1 ? `This wire could mean ${two[0]} or ${two[1]}.` : "The reader finds no message on this wire.", true, (reason ? reason[1] : "The wire does not fit the drawing.") + (!(reason && reason[0]) && two.some(t => t.includes("0x")) ? " (0x and two digits: a byte that is not a letter.)" : ""), reason && reason.slice(2));
      const T = bench.trace, a = T.length > 1 ? T[1][0] : bench.t0;
      look(a, Math.min(T[T.length - 1][0], a + 60 * what.slot_ticks * 40));
    }
    draw();
  }

  // ---- the wire ----
  function look(a, b) { const m = 2 * d.slot_ticks * 40; view = [a - m, Math.max(b, a + 10 * m) + m]; }
  function draw() {
    if (!width) return;
    const [a, b] = view, H = 142, X = t => LEFT + (t - a) / (b - a) * (width - 2 * LEFT), cut = t => Math.min(width - LEFT, Math.max(LEFT, X(t))), hi = 58, lo = 106, one = d.slot_ticks * 40;
    let g = "";
    const text = (x, y, s, more) => { g += `<text x="${x}" y="${y}" text-anchor="middle" fill="var(--ink)" ${more}>${String(s).replace(/[&<>]/g, c => `&#${c.charCodeAt(0)};`)}</text>`; };
    if (found) {
      for (const [kind, t0, t1] of found.parts) {
        if (t1 < a || t0 > b) continue;
        const x0 = cut(t0), x1 = cut(t1), w = x1 - x0, mark = typeof kind === "string";
        g += `<rect x="${x0}" y="${hi - 8}" width="${w}" height="${lo - hi + 14}" fill="var(--${mark ? "mark" : kind ? "one" : "host"})"/><path d="M${x0} ${hi - 8}V${lo + 6}" stroke="var(--bg)" stroke-width="${w > 5 ? 2 : .5}"/>`;
        if (w > (mark ? 8 * kind.length + 4 : 9)) text((x0 + x1) / 2, 44, kind, `font-size="${mark ? 14 : 15}" font-weight="${mark ? 400 : 700}"`);
      }
      const bits = found.parts.filter(x => typeof x[0] === "number");
      found.bytes.forEach((v, i) => {
        const t0 = bits[8 * i][1], t1 = bits[8 * i + 7][2], x0 = cut(t0), x1 = cut(t1), w = x1 - x0, s = Math.min(6, w / 3), name = asText([v]);
        if (t1 < a || t0 > b || w < 4) return;
        g += `<path d="M${x0} 16L${x0 + s} 5H${x1 - s}L${x1} 16L${x1 - s} 27H${x0 + s}Z" fill="var(--page)" stroke="var(--soft)" stroke-width="1.2"/>`;
        if (w > 9 * name.length + 6) text((x0 + x1) / 2, 21.5, name === " " ? "\u2423" : name, 'font-size="16" font-weight="700"');
      });
    }
    const tick = [1, 2, 5].flatMap(m => [10, 100, 1000, 1e4, 1e5, 1e6, 1e7, 1e8].map(e => m * e)).sort((x, y) => x - y).find(s => (b - a) / s <= width / 90) || 1e9, zero = found ? found.parts[0][1] : bench.trace.length > 1 ? bench.trace[1][0] : bench.t0;
    if (X(a + one) - X(a) >= 6) for (let t = zero + Math.ceil((a - zero) / one) * one; t <= b; t += one) g += `<path d="M${X(t)} ${hi - 8}V${lo + 6}" stroke="var(--ink)" stroke-width="1" opacity=".16"/>`;
    for (let t = Math.ceil((a - zero) / tick) * tick; t + zero <= b; t += tick) {
      const x = X(t + zero);
      g += `<path d="M${x} ${lo + 8}v7" stroke="var(--soft)"/>`;
      if (x > 26 && x < width - 26) g += `<text x="${x}" y="${H - 8}" font-size="13" text-anchor="middle" fill="var(--soft)">${t ? time(t) : "0"}</text>`;
    }
    const T = bench.trace, end = bench.now();
    let i = 0, path = "", was = null;
    while (i + 1 < T.length && T[i + 1][0] <= a) i++;
    for (; i < T.length && T[i][0] < b; i++) {
      const v = T[i][1] & 1, x = cut(T[i][0]);
      if (v !== was) path += was === null ? `M${x} ${v ? hi : lo}` : `H${x}V${v ? hi : lo}`;
      was = v;
    }
    if (path) g += `<path d="${path}H${job ? cut(end) : cut(Math.max(b, end))}" fill="none" stroke="var(--chipline)" stroke-width="${Math.min(3, Math.max(1.2, (X(one) - X(0)) / 2))}" stroke-linejoin="round"/>`;
    W.setAttribute("viewBox", `0 0 ${width} ${H}`);
    W.innerHTML = g;
  }
  const HINT = "Point at the wire to measure it. Drag it to move along.";
  $("at").textContent = HINT;
  function zoom(f) { const mid = (view[0] + view[1]) / 2, w = Math.min(4e9, Math.max(6 * d.slot_ticks * 40, (view[1] - view[0]) * f)) / 2; view = [mid - w, mid + w]; draw(); }
  $("in").onclick = () => zoom(.5); $("out").onclick = () => zoom(2);
  $("all").onclick = () => { const T = bench.trace; if (T.length > 1) { look(found ? found.parts[0][1] : T[1][0], T[T.length - 1][0]); draw(); } };
  let drag = null;
  W.addEventListener("pointerdown", e => { drag = { x: e.clientX, view }; W.setPointerCapture(e.pointerId); });
  for (const e of ["pointerup", "pointercancel"]) W.addEventListener(e, () => { drag = null; });
  W.addEventListener("pointerleave", () => { if (!drag) $("at").textContent = HINT; });
  W.addEventListener("pointermove", e => {
    const box = W.getBoundingClientRect(), per = (view[1] - view[0]) / (width - 2 * LEFT) * width / box.width;
    if (drag) { const m = (drag.x - e.clientX) * per; view = [drag.view[0] + m, drag.view[1] + m]; draw(); return; }
    const t = view[0] + (e.clientX - box.left - LEFT) * per, moves = wireOf(bench, 0).filter((x, i, all) => !i || x[1] !== all[i - 1][1]), i = moves.findIndex((x, k) => x[0] <= t && (k + 1 === moves.length || t < moves[k + 1][0]));
    if (i < 0) return;
    const rest = !i || i + 1 === moves.length, long = rest ? 0 : moves[i + 1][0] - moves[i][0], n = Math.round(long / d.slot_ticks / 40);
    $("at").textContent = rest ? `At rest: ${moves[i][1] ? "high" : "low"}` : `${moves[i][1] ? "High" : "Low"} for ${time(long)}: ${n} step${n > 1 ? "s" : ""}`;
  });

  // ---- take it away ----
  async function copy(e, text) {
    const old = e.dataset.name ||= e.textContent;
    let ok = true;
    try { await navigator.clipboard.writeText(text); } catch (x) {
      const t = make("textarea", { value: text }); document.body.append(t); t.select(); ok = document.execCommand("copy"); t.remove(); e.focus();
    }
    e.textContent = ok ? "Copied" : "This browser did not allow it"; clearTimeout(+e.dataset.wait);
    e.dataset.wait = setTimeout(() => { e.textContent = old; }, 1600);
  }
  $("link").onclick = () => copy($("link"), (location.protocol === "file:" ? HOME : location.href.split("#")[0]) + toLink(d));
  $("copy").onclick = () => copy($("copy"), source);
  $("save").onclick = () => { const url = URL.createObjectURL(new Blob([source], { type: "text/plain" })); make("a", { href: url, download: "my_protocol.pe" }).click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };
  new ResizeObserver(() => { const w = Math.round(W.clientWidth); if (w && w !== width) { width = w; draw(); } }).observe(W);
  addEventListener("hashchange", () => { const e = fromLink(location.hash); if (e) { take(e); change({}); } });
  take(fromLink(location.hash) || EXAMPLES[0]); start();
}
