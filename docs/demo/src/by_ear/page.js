// 듣고 배우기 시연의 화면: 규칙 고르기, 칩이 들은 신호와 찾은 규칙과 칩이 말한 신호의 그림, 네 단계를 잇는 버튼
// SPDX-License-Identifier: Apache-2.0
"use strict";
{
  const $ = id => document.getElementById(id), HL = ["low", "high"], CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const make = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
  const hex = b => b.toString(16).padStart(2, "0").toUpperCase(), us = ns => +(ns / 1000).toPrecision(3) + " us";
  const pause = ms => new Promise(done => setTimeout(done, ms));

  // ---- the drawing of a signal ----
  const waves = new Map();                                    // element: how to draw it, for a change of the width
  const seen = new ResizeObserver(all => { for (const { target } of all) if (target.clientWidth !== +target.dataset.w) waves.get(target)?.(); });
  // sig: { levels, changes: [[t, pin, level]] }; o: sheet for pins and slot, at: its layout (labels), names of the wires, letters, swing, long: slots in view when all share one scale
  function wave(box, sig, o) {
    const draw = () => {
      const W = box.clientWidth; box.dataset.w = W;
      if (!W) return;
      const { sheet, at, swing = 46 } = o, pins = o.pins || sheet.pins, slot = sheet.slot_ns, names = o.names, left = names ? 52 : 2, right = 4;
      const t0 = sig.changes.length ? sig.changes[0][0] - (o.first ?? at?.first ?? 0) * slot : 0;
      const total = (o.long || at?.slots || 1) + 5, least = W < 600 ? 3 : 4.2;
      const n = o.long ? 1 : Math.min(4, Math.max(1, Math.ceil(total * least / (W - left - right))));
      let view = o.long ? Math.min(total, (W - left - right) / 2.6) : total / n;
      const ends = at?.bytes ? at.bytes.map(x => x.b) : [];
      let cuts = [-2];
      while (n > 1) {                                         // a long message takes n lines, cut between two bytes
        const a = cuts[cuts.length - 1];
        if (a + view >= total - 2) break;
        if (cuts.length === n) { view *= 1.04; cuts = [-2]; } else cuts.push(ends.filter(s => s > a && s <= a + view).pop() ?? a + view);
      }
      const labels = at && !o.plain, room = labels || o.room, wide = (W - left - right) / view, digits = labels && at.bits.every(b => (b[2] - b[1]) * wide > 10.5);
      const top = room ? digits || o.room ? 42 : 24 : 5, lane = swing + (pins.length > 1 ? 14 : 0), low = room ? 24 : 5, H = top + lane * pins.length - (pins.length > 1 ? 14 : 0) + low;
      let g = "";
      const text = (x, y, s, size, more = "") => { g += `<text x="${x.toFixed(1)}" y="${y.toFixed(1)}" text-anchor="middle" font-size="${size}" fill="var(--ink)" ${more}>${String(s).replace(/[&<>]/g, c => `&#${c.charCodeAt(0)};`)}</text>`; };
      for (let k = 0; k < cuts.length; k++) {
        const a = cuts[k], b = cuts[k + 1] ?? a + view, y0 = k * (H + 8), X = s => left + (Math.min(b, Math.max(a, s)) - a) * wide, inside = x => x.b > a && x.a < b;
        const y1 = y0 + top, y2 = y0 + H - low;
        if (labels) {
          for (const [v, p, q] of at.bits) {
            if (q <= a || p >= b) continue;
            if (v) g += `<rect x="${X(p).toFixed(1)}" y="${y1 - 5}" width="${(X(q) - X(p)).toFixed(1)}" height="${y2 - y1 + 10}" fill="var(--bit)"/>`;
            if (digits && q <= b && p >= a) text((X(p) + X(q)) / 2, y1 - 9, v, 13);
          }
          const all = [...at.marks, ...at.bytes].filter(inside), edges = new Set(all.flatMap(x => [x.a, x.b]).filter(s => s > a && s < b));
          for (const s of edges) g += `<path d="M${X(s).toFixed(1)} ${y0 + 4}V${y2 + 20}" stroke="var(--ink)" stroke-width="1" stroke-dasharray="3 3" opacity=".55"/>`;
          let shown = "";
          for (const x of all) {
            const w = X(x.b) - X(x.a), mid = (X(x.a) + X(x.b)) / 2, letter = x.text !== null && x.text !== undefined;
            const name = letter && o.letters && x.text > 32 && x.text < 127 ? String.fromCharCode(x.text) : x.name;
            if (letter && name === "data") {                  // one word over all bytes of the data
              if (shown !== "data") { const last = all.filter(z => z.name === "data").pop(); if (X(last.b) - X(x.a) > 34) text((X(x.a) + X(last.b)) / 2, y0 + 16, "data", 16, 'font-weight="700"'); }
            } else if (w > 8.6 * name.length + 2) text(mid, y0 + 16, name, letter ? 19 : 16, 'font-weight="700"');
            shown = name;
            if (x.value === undefined) continue;
            const h = letter ? x.value ^ sheet.mask : x.value, red = letter && h !== x.text ? 'style="fill:var(--badline)" font-weight="700"' : "";      // data without the XOR of the rules
            if (w > 36) text(mid, y2 + 19, "0x" + hex(h), 14, red); else if (w > 17) text(mid, y2 + 19, hex(h), 13, red);
          }
          if (at.wrong && at.wrong[2] > a && at.wrong[1] < b) g += `<rect x="${X(at.wrong[1]).toFixed(1)}" y="${y1 - 6}" width="${Math.max(4, X(at.wrong[2]) - X(at.wrong[1])).toFixed(1)}" height="${y2 - y1 + 12}" fill="var(--badline)" fill-opacity=".35" stroke="var(--badline)" stroke-width="2.5"/>`;
        }
        const id = `c${wave.count = (wave.count || 0) + 1}`, thick = Math.min(3, Math.max(1.2, wide / 1.8)).toFixed(1);
        if (labels) g += `<clipPath id="${id}">${at.bits.filter(([, p, q]) => q > a && p < b).map(([, p, q]) => `<rect x="${(X(p) - .8).toFixed(1)}" y="${y0}" width="${(X(q) - X(p) + 1.6).toFixed(1)}" height="${H}"/>`).join("")}</clipPath>`;
        pins.forEach((pin, i) => {
          const hi = y1 + i * lane, lo = hi + swing, Y = v => v ? hi : lo;
          let v = sig.levels >> pin & 1, d = "";
          for (const [t, p, level] of sig.changes) {
            if (p !== pin) continue;
            const s = (t - t0) / slot;
            if (s >= b) break;
            if (s > a) d += `H${X(s).toFixed(1)}V${Y(level)}`; else v = level;
          }
          d = `M${left} ${Y(v)}${d}H${X(b).toFixed(1)}`;
          g += `<path d="${d}" fill="none" stroke="var(--${labels ? "plain" : "ink"})" stroke-width="${thick}"/>` + (labels ? `<path d="${d}" fill="none" stroke="var(--ink)" stroke-width="${thick}" clip-path="url(#${id})"/>` : "");
          if (names) g += `<text x="0" y="${(hi + lo) / 2 + 5}" font-size="15" font-weight="700" fill="var(--ink)">${names[i]}</text>`;
        });
      }
      box.innerHTML = `<svg viewBox="0 0 ${W} ${cuts.length * (H + 8) - 8}" height="${cuts.length * (H + 8) - 8}" role="img" aria-label="${o.label || "The signal on the wire over time"}">${g}</svg>`;
    };
    waves.set(box, draw); seen.observe(box); draw();
  }
  const SMALL = s => s.pins.length > 1 ? 13 : 26;
  const NAMES = ["data", "clock", "select"], wires = s => s.pins.length > 1 ? NAMES.slice(0, s.pins.length) : null;
  const levels = s => Object.entries(Device.rest(s)).reduce((v, [pin, level]) => level ? v : v & ~(1 << pin), 255);
  const ideal = (s, payload) => ({ levels: levels(s), changes: Device.message(s, payload).changes.map(([slot, pin, level]) => [slot * s.slot_ns, pin, level]) });

  // ---- 1. the protocol ----
  const SHAPES = {                                            // the plainest sheet of each shape, for its button and as a start
    word: { code: "word", idle: 1, one: 1, stop: 2 }, level: { code: "level", one: 1, stuff: { after: 5, of: "equal" } }, toggle: { code: "toggle", on: 1, stuff: { after: 5, of: "equal" } },
    halves: { code: "halves", one: "10" }, edges: { code: "edges", on: 1 }, pulse: { code: "pulse", zero: [1, 2], one: [3, 2] }, pairs: { code: "pairs" },
    clock2: { code: "clocked", one: 1, clock: { idle: 0, edge: "late" }, select: "none" }, clock3: { code: "clocked", one: 1, clock: { idle: 0, edge: "late" }, select: { active: 0, lead: 2, trail: 2 } },
  };
  const PLAIN = { pins: [0, 1, 2], idle: 0, slot_ns: 1000, head: [], length: "none", mask: 0, check: "none", order: "msb", parity: "none", stuff: "none", start: [], tail: 0 };
  const cut = s => { const n = s.code !== "clocked" ? 1 : s.select === "none" ? 2 : 3; return { ...s, pins: s.pins.slice(0, n) }; };
  const shapeOf = s => s.code !== "clocked" ? s.code : s.select === "none" ? "clock2" : "clock3";
  const STARTS = { word: ["none"], clock2: ["none"], clock3: ["none"], edges: ["none", "burst", "sync"], pulse: ["none", "burst", "sync"] }, startsOf = s => STARTS[shapeOf(s)] || ["burst", "sync"];
  const startOf = s => !s.start?.length ? "none" : s.start.length === 2 ? "burst" : "sync";
  const SLOTS = Array.from({ length: 101 }, (_, i) => +(600 * (5000 / 600) ** (i / 100)).toPrecision(3));
  const random = n => Math.floor(Math.random() * n);
  let { sheet, lesson, seed } = FIRST;
  const drawn = () => Array.from({ length: 8 }, () => Array.from({ length: 1 + random(10) }, () => random(256)));

  for (const [name, own] of Object.entries(SHAPES)) {
    const s = cut({ ...PLAIN, ...own }), box = make("div", {}), at = layout(s, [0xB2]);
    const e = make("button", { type: "button", value: name, onclick: () => change(shaped(name)) }, box, name);
    $("shapes").append(e);
    wave(box, ideal(s, [0xB2]), { sheet: s, at, plain: true, swing: s.pins.length > 1 ? [0, 0, 13, 4][s.pins.length] : 26, long: at.bits[4][2] - 4 });
  }
  function shaped(name) {                                     // the protocol of now with another shape; what the shape cannot have goes away
    const free = [0, 1, 2, 3, 4, 5, 6, 7].filter(p => p !== sheet.pins[0]), pins = [sheet.pins[0], free.splice(random(7), 1)[0], free[random(6)]];
    const { idle, slot_ns, head, length, mask, check, order, parity, start } = { ...PLAIN, ...sheet };       // the clocked shapes have no start
    const s = cut({ ...PLAIN, pins, idle, slot_ns, head, length, mask, check, order, parity: name === "pairs" ? "none" : parity, ...SHAPES[name] });
    if (s.code !== "clocked" && s.code !== "word") { s.tail = 2; s.start = start.length ? start : [1, 1, 1, 1, 1, 1, 3, 2]; }
    return s;
  }
  function controls() {
    for (const e of $("shapes").children) e.setAttribute("aria-pressed", e.value === shapeOf(sheet));
    $("slot").value = SLOTS.reduce((b, v, i) => Math.abs(v - sheet.slot_ns) < Math.abs(SLOTS[b] - sheet.slot_ns) ? i : b, 0);
    $("slotv").textContent = $("slot").ariaValueText = us(sheet.slot_ns);
    for (const e of $("order").children) e.setAttribute("aria-pressed", e.value === sheet.order);
    if (document.activeElement !== $("mask")) $("mask").value = "0x" + hex(sheet.mask);
    $("check").value = sheet.check === "none" ? "none" : sheet.check.kind;
    for (const e of $("start").children) { e.setAttribute("aria-pressed", e.value === startOf(sheet)); e.disabled = !startsOf(sheet).includes(e.value); }
    const hi = [72, 105];
    wave($("mine"), ideal(sheet, hi), { sheet, at: layout(sheet, hi), names: wires(sheet), letters: true, label: "The word Hi in this protocol" });
  }
  function change(what) {
    sheet = { ...sheet, ...what };
    lesson = drawn(); seed = random(2 ** 31);
    controls(); clear();
  }
  $("slot").oninput = () => change({ slot_ns: SLOTS[$("slot").value] });
  for (const e of $("order").children) e.onclick = () => change({ order: e.value });
  for (const e of $("start").children) e.onclick = () => change({ start: { none: [], burst: [4 + random(13), 2 + random(7)], sync: [...Array(4 + 2 * random(5)).fill(1), 2 + random(3), 2 + random(3)] }[e.value] });
  $("mask").oninput = () => { const m = /^(?:0x)?([0-9a-f]{1,2})$/i.exec($("mask").value.trim()); if (m) change({ mask: parseInt(m[1], 16) }); };
  $("mask").onblur = controls;
  $("check").onchange = () => {
    const kind = $("check").value, top = kind === "crc16" ? 65536 : 256, cover = "all";
    change({ check: kind === "none" ? "none" : kind.startsWith("crc") ? { kind, cover, poly: 1 + 2 * random(top / 2), init: random(top), mirror: !!random(2), xorout: 0, ...kind === "crc16" && { first: "high" } } : { kind, cover, start: random(256) } });
  };
  const surprise = () => {
    let s;
    do s = Draw.sheet(Math.random); while (shapeOf(s) === shapeOf(sheet));            // another shape each time
    sheet = {};
    change({ ...s, slot_ns: SLOTS[random(76)] });             // up to 3 us, so that the chip has heard all in a few seconds
  };
  $("dice").onclick = surprise;

  // ---- the four steps ----
  let turn = 0, worker = null, inbox = [], wake = null, found = null, follow = true;
  const steps = [...document.querySelectorAll(".steps a")];
  const mark = (i, what) => { steps[i].className = what; };
  for (const e of steps) e.addEventListener("click", () => { follow = false; });
  for (const type of ["wheel", "touchmove", "keydown"]) addEventListener(type, e => { if (e.type !== "keydown" || /^(Page|Arrow|Home|End| )/.test(e.key)) follow = false; }, { passive: true });
  function show(id) {                                         // scrolls to a step, unless the reader has scrolled
    if (!follow) return;
    const r = $(id).getBoundingClientRect(), bar = document.querySelector(".steps").offsetHeight;
    if (r.top >= bar && r.bottom <= innerHeight) return;
    $(id).scrollIntoView({ behavior: CALM ? "auto" : "smooth", block: r.top < bar || r.height > innerHeight - bar - 24 ? "start" : "end" });
  }
  function result(id, text, kind = "", small = "") { $(id).className = "result " + kind; $(id).replaceChildren(text, ...small ? [make("small", { textContent: small })] : []); }
  const order = () => lesson.map((_, i) => i).sort((a, b) => lesson[b].length - lesson[a].length);     // as the learner asks for them
  const quiet = s => ({ levels: levels(s), changes: [] });
  const quote = bytes => bytes.every(b => b > 31 && b < 127) ? `\u201c${String.fromCharCode(...bytes)}\u201d` : bytes.map(b => "0x" + hex(b)).join(" ");
  const PARTS = { stuff: "the extra bits after a run of equal bits", length: "what the length byte counts", check: "the check at the end", tail: "how a message ends", stop: "how a byte ends", parity: "the parity bit" };
  const reason = why => {                                     // two rules explain all messages: stuff {...} or {...}; length ...
    const two = /^two rules explain all messages: (.*)$/.exec(why);
    return two ? `Two different rules fit all eight messages. They differ in ${two[1].split("; ").map(x => PARTS[x.split(" ")[0]] || x.split(" ")[0]).join(" and ")}.` : `${why[0].toUpperCase()}${why.slice(1)}.`;
  };
  function busy(on) { for (const e of document.querySelectorAll("#speak input, #speak button")) e.disabled = on; $("damage").disabled = on || sheet.check === "none"; }
  function clear() {                                          // nothing heard yet
    turn++; worker?.terminate(); worker = null; inbox = []; found = null;
    steps.forEach((_, i) => mark(i, i ? "" : "done"));
    $("go").textContent = "Try it"; $("go").disabled = false;
    const s = sheet, long = Math.max(...lesson.map(x => Device.message(s, x).slots));
    $("rows").replaceChildren(make("div", { className: "top", textContent: "The bytes" }), make("div", { className: "top", textContent: `What the chip hears: an unknown signal on P${s.pins.join(", P").replace(/, (P\d)$/, " and $1")}` }),
      ...order().flatMap(i => [make("code", { textContent: lesson[i].map(hex).join(" "), className: "wait" }), make("div", { id: "row" + i, className: "wait" })]));
    for (const i of order()) wave($("row" + i), quiet(s), { sheet: s, long, swing: SMALL(s) });
    const k = example();
    result("heard", "Not heard yet."); result("found", "Not known yet."); result("read", ""); result("got", ""); result("refused", "");
    $("which").textContent = `One of the eight: ${lesson[k].map(b => "0x" + hex(b)).join(" ")}`;
    $("same").replaceChildren();
    for (const id of ["known", "said", "sent", "hurt"]) wave($(id), quiet(s), { sheet: s, at: { slots: 60 }, plain: true, room: true });
    $("broken").hidden = s.check === "none";
    busy(true);
  }
  const example = () => lesson.reduce((b, x, i) => Math.abs(x.length - 3) < Math.abs(lesson[b].length - 3) ? i : b, 0);

  function ask(job, ...args) {                                // the chip and the learner work in a worker, so that the page stays alive
    if (!worker) {
      const code = [...document.scripts].slice(0, -1).map(e => e.textContent).join("\n"), url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
      worker = new Worker(url); URL.revokeObjectURL(url);
      worker.onmessage = e => { inbox.push(e.data); wake?.(); };
      worker.onerror = e => { inbox.push({ step: "failed", why: e.message }); wake?.(); };
    }
    worker.postMessage({ job, args });
  }
  async function answer(mine) {                               // the next message of the worker; stops the caller for good when another turn has begun
    while (!inbox.length) await new Promise(done => { wake = done; });
    if (mine !== turn) await new Promise(() => {});
    const m = inbox.shift();
    if (m.step === "failed") throw new Error(m.why);
    return m;
  }

  async function go() {
    clear(); follow = true;
    const mine = turn, wait = async ms => { await pause(ms); if (mine !== turn) await new Promise(() => {}); }, s = sheet, long = Math.max(...lesson.map(x => Device.message(s, x).slots)), had = new Map();
    $("go").disabled = true;
    for (const id of ["say", "send"]) if (!bytesOf($(id).value)) $(id).value = $(id).defaultValue;
    $("hint").textContent = HINT;
    // 2. listen
    mark(1, "now"); show("listen");
    ask("lesson", s, lesson, { seed, jitter: .02, gap: 45 });
    result("heard", "Listening ...");
    let m;
    while ((m = await answer(mine)).step === "heard") {
      if (had.has(m.i)) continue;                             // the learner may ask to hear a message again
      had.set(m.i, m);
      const row = $("row" + m.i);
      row.className = "fresh"; row.previousSibling.className = "fresh";
      wave(row, m, { sheet: s, long, first: Device.message(s, lesson[m.i]).changes[0][0], swing: SMALL(s) });
      result("heard", `Heard ${had.size} of 8 ...`);
      await wait(280);
    }
    result("heard", "The chip heard all 8.", "chip"); mark(1, "done");
    await wait(500);
    // 3. learn
    const k = example(), one = had.get(k);
    mark(2, "now"); show("learn");
    wave($("known"), one, { sheet: s, at: { slots: Device.message(s, lesson[k]).slots, first: Device.message(s, lesson[k]).changes[0][0] }, plain: true, room: true });
    result("found", "Looking for the rules ...");
    await wait(700);
    if (!m.sheet) {
      result("found", "Not sure.", "", `${reason(m.notes)} The learner does not guess.`); mark(2, "not");
      $("go").disabled = false; $("go").textContent = "Eight other messages";
      return;
    }
    found = m.sheet;
    wave($("known"), one, { sheet: found, at: layout(found, lesson[k]), names: wires(found), label: "One of the eight messages with its parts" });
    const alike = await compare(m, wait);
    if (alike) result("found", "It found your protocol.", "chip", Math.abs(found.slot_ns / s.slot_ns - 1) < .01 ? `One step: you set ${s.slot_ns} ns, it measured ${found.slot_ns} ns.` : `It counts in steps of ${found.slot_ns} ns. The signal is the same.`);
    else result("found", "It found other rules.", "bad");
    mark(2, alike ? "done" : "not");
    await wait(1100);
    // 4. speak and understand
    mark(3, "now"); show("speak");
    await say($("say").value, mine); await wait(600);
    let right = await send($("send").value, false, mine);
    if (s.check !== "none") { await wait(600); right = await send($("send").value, true, mine) && right; }
    mark(3, right ? "done" : "not");
    busy(false); $("go").disabled = false; $("go").textContent = "Try another";
  }
  // both lists of rules side by side; what was set is uncovered at the end. Returns whether the two sheets give the same signal
  async function compare(m, wait) {
    const mine = Learn.describe(sheet), box = $("same"), plain = t => t.replace(/[\d.]+ us/g, "us"), near = (a, b) => a === b || plain(a) === plain(b);
    const lines = Math.max(mine.length, m.notes.length);
    box.className = "hide";
    box.replaceChildren(make("div", { className: "top", textContent: "The program found" }), make("i", { className: "top" }), make("div", { className: "top mine", textContent: "You had set" }));
    for (let i = 0; i < lines; i++) {
      const a = m.notes[i] || "", b = mine[i] || "";
      box.append(make("div", { textContent: a, className: "fresh" }), make("i", {}), make("div", { textContent: b, className: "mine" + (near(a, b) ? "" : " other") }));
      if (!CALM) await wait(90);
    }
    await wait(500);
    box.className = "";
    [...box.querySelectorAll("i")].slice(1).forEach((e, i) => { e.textContent = near(m.notes[i] || "", mine[i] || "") ? "=" : ""; e.className = "fresh"; });
    const tests = [[0], [255], [1, 2, 3], ...lesson, ...drawn()];
    return sameSignal(found, sheet, tests);
  }
  function bytesOf(text) {                                    // letters, or bytes like 0x5F 0x21; null if there are not 1 to 10
    const parts = text.trim().split(/[\s,]+/), all = parts.every(p => /^0x[0-9a-f]{1,2}$/i.test(p)) ? parts.map(p => parseInt(p, 16)) : [...new TextEncoder().encode(text)];
    return all.length && all.length < 11 ? all : null;
  }
  const HINT = $("hint").textContent;
  function payloadOf(text) { const b = bytesOf(text); $("hint").textContent = b ? HINT : "That is too long or empty: a message carries 1 to 10 bytes."; return b; }
  async function say(text, mine = turn) {
    const bytes = payloadOf(text);
    if (!bytes) return;
    ask("speak", bytes);
    show("said_");
    const m = await answer(mine);
    wave($("said"), m, { sheet, at: layout(sheet, bytes), names: wires(sheet), letters: true, label: "What the chip said" });
    show("said_");
    if (m.ok) result("read", `The device read ${quote(m.read)}.`, "device", `Largest timing error: ${(100 * m.off).toFixed(1)} % of a step.`);
    else result("read", m.read ? `The device read ${quote(m.read)}.` : "The device could not read it.", "bad", m.why);
  }
  async function send(text, hurt, mine = turn) {
    const bytes = payloadOf(text);
    if (!bytes) return false;
    const damage = hurt ? 8 * random(bytes.length) + random(8) : undefined, id = hurt ? "refused" : "got";
    ask("understand", bytes, damage); show(hurt ? "broken" : "sent_");
    const m = await answer(mine), [status, , ...rest] = m.said, right = hurt ? status === 1 : status === 0 && rest.join() === bytes.join();
    wave($(hurt ? "hurt" : "sent"), m, { sheet, at: layout(sheet, bytes, damage), names: wires(sheet), letters: true, label: "What the device said" });
    show(hurt ? "broken" : "sent_");
    if (status === 0) result(id, `The chip read ${quote(rest)}.`, right ? "chip" : "bad");
    else result(id, status === 1 ? "The chip refused it: the check does not fit." : "The chip did not take it for a message.", "bad");
    return right;
  }
  const stopped = e => { result("found", "The page stopped.", "bad", e.message); $("go").disabled = false; };
  const by = (form, job) => { $(form).onsubmit = async e => { e.preventDefault(); if (!found) return; busy(true); try { await job(); } catch (e) { stopped(e); } busy(false); }; };
  by("sayit", () => say($("say").value));
  by("sendit", () => send($("send").value, $("damage").checked));
  $("go").onclick = async () => {
    const text = $("go").textContent;
    if (text === "Try another") { surprise(); follow = true; show("make"); $("go").disabled = true; await pause(1500); } else if (text !== "Try it") { lesson = drawn(); seed = random(2 ** 31); }
    go().catch(stopped);
  };
  controls(); clear();
}
