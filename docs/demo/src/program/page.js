// 프로그램 시연의 화면: 프로그램을 번역해 칩에서 조금씩 돌리고, 배선과 상대 장치와 컴퓨터가 받은 것을 그림
"use strict";
{
  const $ = id => document.getElementById(id), W = $("w"), TEXT = $("text");
  const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const hex = v => v.toString(16).padStart(2, "0").toUpperCase();
  const time = ns => ns >= 1e6 ? (ns / 1e6).toFixed(2) + " ms" : ns >= 1000 ? (ns / 1000).toFixed(2) + " us" : ns + " ns";
  const bench = makeBench(makeChip());
  const PINS = { uart: [0, 1], leds: [0], i2c: [0, 1], spi: [0, 1, 2, 3], wave: [0, 1] };
  const set = { text: "Hello", bit: 2000, temp: 23.5, colors: ["#ff0000", "#ff6000", "#ffdc00", "#00c800", "#00a0c8", "#003cff", "#7800ff", "#ff0078"] };
  let prog = PROGRAMS[0], job = null, view = [0, 1e5], width = 0, shown = null;

  // ---- the wires ----
  function lanes(a, b) {                                       // per pin: [from, to, level, who drives it] inside a..b
    const T = bench.trace, out = PINS[prog.id].map(() => []);
    let i = 0;
    while (i + 1 < T.length && T[i + 1][0] <= a) i++;
    for (; i < T.length && T[i][0] < b; i++) {
      const [t, bus, chip, other] = T[i], end = i + 1 < T.length ? T[i + 1][0] : Math.max(b, bench.now());
      PINS[prog.id].forEach((p, k) => {
        const v = bus >> p & 1, who = chip >> p & 1 ? "chipline" : other >> p & 1 ? "hostline" : "none", last = out[k][out[k].length - 1];
        if (last && last[2] === v && last[3] === who) last[1] = end; else out[k].push([t, end, v, who]);
      });
    }
    return out;
  }
  const ROW = 92, LEFT = 6;
  function draw() {
    if (!width) return;
    const [a, b] = view, n = PINS[prog.id].length, H = n * ROW + 34, X = t => LEFT + (t - a) / (b - a) * (width - 2 * LEFT);
    const cut = t => Math.min(width - LEFT, Math.max(LEFT, X(t)));
    let g = "";
    const step = [1, 2, 5].flatMap(m => [10, 100, 1000, 1e4, 1e5, 1e6].map(e => m * e)).sort((x, y) => x - y).find(s => (b - a) / s <= width / 90) || 1e7;
    for (let t = Math.ceil((a - bench.t0) / step) * step + bench.t0; t <= b; t += step) {
      const x = X(t), label = step >= 1000 ? (t - bench.t0) / 1000 + " us" : t - bench.t0 + " ns";
      g += `<path d="M${x} 20V${H - 24}" stroke="var(--line)" stroke-width="1" opacity=".18"/>` + (x > 24 && x < width - 24 ? `<text x="${x}" y="${H - 6}" font-size="13" text-anchor="middle" fill="var(--soft)">${label}</text>` : "");
    }
    shown = lanes(a, b);
    shown.forEach((segs, k) => {
      const top = k * ROW, hi = top + 50, lo = top + 82, y = v => v ? hi : lo, paths = {};
      g += `<text x="${LEFT}" y="${top + 16}" font-size="15" font-weight="700" fill="var(--ink)">${prog.pins[k]}</text>`;
      let was = null;
      for (const [t0, t1, v, who] of segs) {
        paths[who] = (paths[who] || "") + `M${cut(t0)} ${was === null ? y(v) : y(was)}V${y(v)}H${cut(t1)}`;
        was = v;
      }
      for (const who in paths) g += `<path d="${paths[who]}" fill="none" stroke="var(--${who})" stroke-width="2.5" stroke-linejoin="round"/>`;
      if (bench.device) for (const [pin, t0, t1, text, ok] of bench.device.marks) {
        if (pin !== PINS[prog.id][k] || t1 < a || t0 > b) continue;
        const x0 = cut(t0), x1 = cut(t1), w = x1 - x0, m = top + 32, s = Math.min(6, w / 3);
        if (w < 3) continue;
        g += `<path d="M${x0} ${m}L${x0 + s} ${m - 10}H${x1 - s}L${x1} ${m}L${x1 - s} ${m + 10}H${x0 + s}Z" fill="var(--${ok ? "page" : "bad"})" stroke="var(--${ok ? "soft" : "badline"})" stroke-width="1.2"/>`;
        const fits = (ok ? [String(text), String(text).split(" ")[0], String(text).replace("0x", "")] : [String(text), String(text).replace(" bit", ""), "?"]).find(s => w > 8.5 * s.length + 6), label = (fits || "").replace(/[&<>]/g, c => `&#${c.charCodeAt(0)};`);
        if (fits) g += `<text x="${(x0 + x1) / 2}" y="${m + 5}" font-size="14" font-weight="700" text-anchor="middle" fill="var(--ink)">${label}</text>`;
      }
    });
    W.setAttribute("viewBox", `0 0 ${width} ${H}`);
    W.innerHTML = g;
  }
  function fit(ns) {                                           // from the first byte on the wires: ns, or all
    const T = bench.trace, m = bench.device && bench.device.marks[0], a = (m ? m[1] : T.length > 1 ? T[1][0] : bench.t0) - prog.lead;
    view = [a, a + Math.max(ns || (T[T.length - 1][0] - a) * 1.02, 400)];
  }
  function zoom(f, mid = (view[0] + view[1]) / 2) { const w = Math.min(4e6, Math.max(400, (view[1] - view[0]) * f)), r = (mid - view[0]) / (view[1] - view[0]); view = [mid - w * r, mid + w * (1 - r)]; draw(); }
  const HOW = "Each button changes a few lines and runs the program. Or change it yourself and press Run.";
  const HINT = "Point at a wire to measure it. Drag it to move along.";
  $("at").textContent = HINT;
  $("in").onclick = () => zoom(.5); $("out").onclick = () => zoom(2); $("all").onclick = () => { fit(0); draw(); };
  let drag = null;
  W.addEventListener("pointerdown", e => { drag = { x: e.clientX, view }; W.setPointerCapture(e.pointerId); });
  W.addEventListener("pointerup", () => { drag = null; });
  W.addEventListener("pointercancel", () => { drag = null; });
  W.addEventListener("pointerleave", () => { if (!drag) $("at").textContent = HINT; });
  W.addEventListener("pointermove", e => {
    const box = W.getBoundingClientRect(), per = (view[1] - view[0]) / (width - 2 * LEFT) * width / box.width;
    if (drag) { const d = (drag.x - e.clientX) * per; view = [drag.view[0] + d, drag.view[1] + d]; draw(); return; }
    const t = view[0] + ((e.clientX - box.left) * width / box.width - LEFT) * per * box.width / width, k = Math.floor((e.clientY - box.top) * width / box.width / ROW);
    const segs = shown && shown[k];
    if (!segs) return;
    const i = segs.findIndex(s => s[0] <= t && t < s[1]);
    if (i < 0) return;
    let [t0, t1, v] = segs[i];
    for (let j = i - 1; j >= 0 && segs[j][2] === v; j--) t0 = segs[j][0];
    for (let j = i + 1; j < segs.length && segs[j][2] === v; j++) t1 = segs[j][1];
    $("at").textContent = `P${PINS[prog.id][k]} is ${v ? "high" : "low"} for ${t1 >= bench.now() ? "the rest" : time(t1 - t0)}`;
  });

  // ---- the two sides ----
  const say = (t, no) => { $("say").textContent = t; $("say").className = no ? "no" : ""; };
  const later = f => { let h; return () => { clearTimeout(h); h = setTimeout(f, 250); }; };
  const again = later(() => start());
  function sides() {                                           // the controls, once for each program
    const d = $("dev"), c = $("pc");
    d.replaceChildren(make("h3", { textContent: { terminal: "The terminal", leds: "The LED strip", sensor: "The sensor", flash: "The flash memory" }[prog.device] || "Nothing is connected" }));
    c.replaceChildren(make("h3", { textContent: "The computer" }));
    if (prog.id === "uart") {
      const speed = make("select", { id: "bit" }, ...[[1000, "1 us per bit"], [2000, "2 us per bit"], [4000, "4 us per bit"]].map(([v, t]) => make("option", { value: v, textContent: t, selected: v === set.bit })));
      speed.onchange = () => { set.bit = +speed.value; start(); };
      d.append(make("p", { className: "big", id: "r0" }), make("p", { id: "r2" }), make("label", {}, "It expects ", speed));
      const box = make("input", { type: "text", maxLength: 12, value: set.text, ariaLabel: "The computer sends" });
      box.oninput = () => { set.text = box.value = box.value.replace(/[^ -~]/g, ""); again(); };
      c.append(make("label", {}, "It sends (plain ASCII)", box), make("p", { textContent: "The terminal answers in capitals. The computer gets:", style: "margin:10px 0 0" }), make("p", { className: "big", id: "r1" }));
    } else if (prog.id === "leds") {
      d.append(make("div", { className: "row", id: "r0" }, ...set.colors.map(() => make("i", {}))), make("p", { id: "r2" }));
      c.append(make("p", { textContent: "It sends these colors. Pick others:", style: "margin:0" }), make("div", { className: "row" }, ...set.colors.map((v, i) => { const e = make("input", { type: "color", value: v, ariaLabel: `Color of LED ${i + 1}` }); e.oninput = () => { set.colors[i] = e.value; again(); }; return e; })), make("p", { id: "r1" }));
    } else if (prog.id === "i2c") {
      const s = make("input", { type: "range", min: -20, max: 60, step: .5, value: set.temp, ariaLabel: "Temperature at the sensor" });
      s.oninput = () => { set.temp = +s.value; $("r0").textContent = set.temp.toFixed(1) + " \u00b0C"; again(); };
      d.append(make("p", { className: "big", id: "r0", textContent: set.temp.toFixed(1) + " \u00b0C" }), s, make("p", { textContent: "It answers at address 48 (hexadecimal)." }));
      c.append(make("p", { textContent: "It sends 90 01 00 (one byte to the sensor: register 0), then 91 02 (read two bytes). It gets:", style: "margin:0" }), make("p", { className: "big", id: "r1" }), make("p", { id: "r2" }));
    } else if (prog.id === "spi") {
      d.append(make("p", { textContent: "To the command 9F it answers with its maker and its type." }));
      c.append(make("p", { className: "big", id: "r1" }), make("p", { id: "r2" }));
    } else {
      d.append(make("p", { textContent: "Two pins, two waves. Measure them: point at a wire." }));
      c.append(make("p", { textContent: "It has loaded the program and started both harts." }));
    }
    c.append(make("p", { id: "late" }));
  }
  function result(done) {                                      // what came out so far
    const d = bench.device, got = bench.got, put = (id, t) => { const e = $(id); if (e) e.textContent = t; };
    let head = "", no = false;
    if (prog.id === "uart") {
      put("r0", d.text || (done ? "nothing" : "\u00a0"));
      put("r1", asText(got) || (done ? "nothing" : "\u00a0"));
      const right = d.text === set.text && !d.wrong, back = asText(got) === set.text.toUpperCase(), speed = done && !right && set.text ? speedOf(bench.trace, set.text) : 0;
      put("r2", (d.wrong ? `${d.wrong} byte${d.wrong > 1 ? "s" : ""} without a stop bit, red in the drawing. ` : "") + (!right && d.text.includes("0x") ? "0x and two digits: a byte that is not a character." : ""));
      no = !!set.text && !(right && back);
      head = !set.text ? "Nothing to send." : speed ? `Two speeds: the chip sends ${speed / 1000} us per bit, the terminal expects ${set.bit / 1000} us.` : !d.text && !d.wrong ? "The terminal got nothing." : right ? `The terminal read \u201c${d.text}\u201d` + (back ? "." : ", but the computer did not get its answer.") : d.wrong ? "The terminal cannot read this: no stop bit where it looks for one." : "The terminal read something else than the computer sent.";
    } else if (prog.id === "leds") {
      [...$("r0").children].forEach((e, i) => { const c = d.colors[i]; e.style.background = c ? `rgb(${c})` : ""; });
      const same = d.colors.every((c, i) => c && "#" + c.map(v => v.toString(16).padStart(2, "0")).join("") === set.colors[i]);
      if (done) {
        const some = d.colors.some(Boolean);
        put("r2", d.odd ? `A pulse of ${d.odd} ns is neither a 0 (220 to 380 ns) nor a 1 (580 to 1000 ns).` : "A pulse of 220 to 380 ns is a 0, one of 580 to 1000 ns a 1 (data sheet of the WS2812B-V5).");
        put("r1", got.length ? `The chip reports ${got[0]} bytes sent.` : "The chip has not answered.");
        no = !same;
        head = same ? "The strip shows the colors that the computer sent." : some ? "The strip shows other colors than the computer sent." : d.odd ? "The LEDs do not understand the pulses and stay dark." : "The strip stays dark: it did not get a whole color.";
      }
    } else if (prog.id === "i2c") {
      put("r1", got.map(hex).join(" ") || "\u00a0");
      if (done) {
        const ok = got.length === 4 && got[0] === 0xA0 && got[1] === 0xA0, raw = got[2] << 8 | got[3], v = (raw > 32767 ? raw - 65536 : raw) / 256;
        put("r2", ok ? `A0 and A0: both transfers were acknowledged. ${hex(got[2])} ${hex(got[3])} is ${v.toFixed(2)} \u00b0C.` : got.includes(0xEE) ? "EE: nobody acknowledged." : "The answer is not complete.");
        no = !(ok && v === set.temp);
        head = !no ? `The computer reads ${v.toFixed(1)} \u00b0C, as set at the sensor.` : ok ? `The computer reads ${v.toFixed(2)} \u00b0C, but the sensor has ${set.temp.toFixed(1)} \u00b0C.` : "The computer did not get a temperature.";
      }
    } else if (prog.id === "spi") {
      put("r1", got.map(hex).join(" ") || "\u00a0");
      if (done) {
        const ok = got.length === 4 && got[1] === 0xEF && got[2] === 0x40 && got[3] === 0x18;
        const silent = got.slice(1).every(v => v === 0xFF);
        put("r2", "It sent 9F 00 00 00" + (got.length === 4 ? " and got one byte back for each. " : ". ") + (ok ? "EF stands for the maker Winbond, 40 18 for a 16 MB memory of the W25Q family." : got.length && silent ? "FF means that nobody drove the wire." : "The name would be EF 40 18."));
        no = !ok;
        head = ok ? "The flash gave its name: EF 40 18." + (bench.late[0] ? " But the chip was late: its clock is uneven." : "") : silent ? "The flash did not answer." : "The computer did not get the name of the flash.";
      }
    } else if (done) {
      const every = PINS.wave.map(p => { const at = bench.trace.filter((e, i, T) => i && (e[1] ^ T[i - 1][1]) >> p & 1).slice(1).map(e => e[0]), gaps = at.slice(1).map((t, i) => t - at[i]).sort((a, b) => a - b); return gaps.length ? "changes every " + time(gaps[gaps.length >> 1]) : `changes fewer than three times in ${time((bench.clocks - bench.c0) * 20)}`; });
      head = `Pin 0 ${every[0]}, pin 1 ${every[1]}.`;
    }
    if (!done) return;
    if (bench.end === "still") { head = "No wire moves any more, and the program has not taken all the bytes from the computer."; no = true; }
    else if (no && bench.end === "cut") head = `Stopped after ${time(prog.limit * 20)}: the program was not done. Try shorter times.`;
    say(head, no);
    if (prog.late) put("late", bench.late[0] || bench.late[1] ? "The chip's late flag is set: a hart reached a twait after the period had ended." : "The chip's late flag is clear: every period was kept.");
  }

  // ---- one run ----
  const sent = () => ({
    uart: () => [...set.text].map(c => c.charCodeAt(0)).filter(v => v < 128),
    leds: () => [24].concat(...set.colors.map(c => [3, 1, 5].map(i => parseInt(c.slice(i, i + 2), 16)))),
    i2c: () => [0x90, 1, 0, 0x91, 2], spi: () => [4, 0x9F, 0, 0, 0], wave: () => [],
  })[prog.id]();
  const STILL = 80000;                                        // clocks without an edge while bytes wait: longer than nine bits of the longest period
  function* work(a) {
    yield* bench.load(a.words, a.labels.hart1);
    bench.device = prog.device ? DEVICES[prog.device](bench, { ...prog.set, ...set }) : null;
    bench.send = sent();
    const c0 = bench.c0 = bench.clocks;
    let quiet = c0, n = bench.trace.length;
    while (bench.clocks - c0 < prog.limit && bench.clocks - quiet < (bench.send.length ? STILL : prog.quiet)) {
      yield* bench.serve();
      if (bench.trace.length !== n) { n = bench.trace.length; quiet = bench.clocks; }
    }
    bench.end = bench.clocks - c0 >= prog.limit ? "cut" : bench.send.length ? "still" : "done";
    yield* bench.status();
  }
  function mark(from, to) {                                    // show a part of the program
    const line = TEXT.value.slice(0, from).split("\n").length, h = parseFloat(getComputedStyle(TEXT).lineHeight);
    if (matchMedia("(pointer: fine)").matches) TEXT.focus({ preventScroll: true });
    TEXT.setSelectionRange(from, to);
    TEXT.scrollTop = Math.max(0, (line - 5) * h);
  }
  function start(keep) {
    let a;
    try { a = assemble(TEXT.value); } catch (e) {
      if (!(e instanceof AsmError)) throw e;
      say(e.message[0].toUpperCase() + e.message.slice(1), true);
      if (e.line) { const L = TEXT.value.split("\n"), from = L.slice(0, e.line - 1).join("\n").length + (e.line > 1 ? 1 : 0); mark(from, from + L[e.line - 1].length); }
      return;
    }
    if (!a.words.length) return say("The program is empty.", true);
    job = work(a); say("The chip is running ..."); $("late").textContent = "";
    const mine = job;
    const frame = () => {
      if (job !== mine) return;
      const end = performance.now() + 14;
      let r;
      do r = job.next(); while (!r.done && performance.now() < end);
      if (r.done) { job = null; if (!keep) fit(prog.view); draw(); result(true); return; }
      if (bench.device || prog.id === "wave") { if (!keep && bench.trace.length > 1) fit(prog.view); draw(); if (bench.device) result(false); }
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }
  function choose(p) {
    prog = p; TEXT.value = p.text; TEXT.scrollTo(0, 0); $("title").textContent = p.title; $("note").textContent = HOW;
    for (const e of $("pick").children) e.setAttribute("aria-pressed", e.value === p.id);
    $("tries").replaceChildren("Try: ", ...p.tries.map(([name, edits, note]) => {
      const e = make("button", { type: "button", textContent: name });
      e.onclick = () => {
        let t = p.text, from = Infinity, to = 0;
        for (const [x, y] of edits) { const i = t.indexOf(x); t = t.slice(0, i) + y + t.slice(i + x.length); if (i < from) { from = i; to = i + y.length; } }
        TEXT.value = t; press(e); mark(from, to || from); $("note").textContent = note; usual(); start(); look();
      };
      return e;
    }));
    usual(); sides(); start();
  }
  const usual = () => { set.bit = 2000; if ($("bit")) $("bit").value = "2000"; };          // the terminal as it was at first
  const press = e => { for (const x of $("tries").children) x.setAttribute("aria-pressed", x === e); };
  const look = () => { if ($("say").getBoundingClientRect().top > innerHeight * .8) $("say").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); };
  $("pick").append(...PROGRAMS.map(p => { const e = make("button", { type: "button", value: p.id, textContent: p.name }); e.onclick = () => { location.replace("#" + p.id); choose(p); }; return e; }));
  $("go").onclick = () => { start(); look(); };
  $("undo").onclick = () => { TEXT.value = prog.text; TEXT.scrollTo(0, 0); press(null); $("note").textContent = HOW; usual(); start(); };
  TEXT.addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); start(); } });
  TEXT.addEventListener("input", () => { press(null); $("note").textContent = HOW; });
  new ResizeObserver(() => { const w = Math.round(W.clientWidth); if (w && w !== width) { width = w; draw(); } }).observe(W);
  choose(PROGRAMS.find(p => "#" + p.id === location.hash) || PROGRAMS[0]);
}
