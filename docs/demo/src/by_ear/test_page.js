// 듣고 배우기 시연의 시험: 완성된 쪽의 프로그램들로 첫 프로토콜과 아무 규칙이나 뽑은 프로토콜을 칩에 들려주고, 배운 것과 말한 것과 알아들은 것을 봄
// SPDX-License-Identifier: Apache-2.0
"use strict";
// node docs/demo/src/by_ear/test_page.js [N]     takes the scripts out of docs/demo/by_ear.html; N drawn protocols (default 18), 1 to 10 s each
// A second argument is another file to test. Exits with 1 if something is wrong. "not sure" is an answer of the learner, not an error.
const fs = require("fs"), path = require("path");
const page = fs.readFileSync(process.argv[3] || path.join(__dirname, "..", "..", "by_ear.html"), "utf8"), N = +(process.argv[2] || 18);
const part = [...page.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map(m => m[1]);
const { makeChip, assemble, Device, Draw, Program, makeRun, layout, sameSignal, FIRST } = new Function(part.slice(0, -1).join("\n") + ";return { makeChip, assemble, Device, Draw, Program, makeRun, layout, sameSignal, FIRST };")();
let bad = 0;
const check = (name, ok, got) => { bad += !ok; console.log(ok ? "ok   " : "WRONG", name, got); };
let state = 20270101;                                          // the same draws every time
const random = () => { state = state + 0x6D2B79F5 | 0; let t = Math.imul(state ^ state >>> 15, 1 | state); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 2 ** 32; };
const below = n => Math.floor(random() * n), payload = () => Array.from({ length: 1 + below(10) }, () => below(256));
const text = t => [...t].map(c => c.charCodeAt(0)), shape = s => s.code !== "clocked" ? s.code : s.select === "none" ? "clock2" : "clock3";

// 1. the file: one file, no network, readable everywhere
check("file", !/<(script|link|img)[^>]*(src|href)=/.test(page) && !/\b(fetch|XMLHttpRequest|WebSocket|importScripts)\(/.test(part.slice(3).join("")) && page.includes('<meta charset="utf-8">'), `${page.length >> 10} KB, nothing to load`);

// 2. the labels of the drawings: the bytes found in the ideal signal are those of the message
let fits = 0;
for (let i = 0; i < 900; i++) {
  const s = Draw.sheet(random), x = payload(), hurt = below(8 * x.length), at = layout(s, x), broken = layout(s, x, hurt), data = at.bytes.filter(b => b.name === "data");
  const body = data.map(b => b.value ^ s.mask), turned = broken.bytes.filter(b => b.name === "data").map(b => b.value ^ s.mask);
  const length = at.bytes.find(b => b.name === "length"), checks = s.check === "none" ? 0 : s.check.kind === "crc16" ? 2 : 1;
  fits += body.join() === x.join() && data.map(b => b.text).join() === x.join()
    && at.bytes.filter(b => b.name === "head").map(b => b.value).join() === s.head.join()
    && (s.length === "none" ? !length : length.value === x.length + (s.length === "rest" ? checks : 0))
    && at.bytes.filter(b => b.name === "check").length === checks && at.bytes.every((b, k) => b.b > b.a && (!k || b.a === at.bytes[k - 1].b)) && at.bytes.at(-1).b <= at.slots
    && turned.every((b, k) => b === (k === hurt >> 3 ? x[k] ^ 128 >> (hurt & 7) : x[k])) && broken.bits.filter((b, k) => b[0] !== at.bits[k][0]).length >= 1 && at.bits.every((b, k) => b[0] === broken.bits[k][0] || broken.bits[k] === broken.wrong || k >= at.bits.length - 8 * checks);
}
check("labels", fits === 900, `${fits} of 900 drawn messages taken apart`);

// 3. the whole way: hear, learn, speak, understand, refuse
function whole(s, lesson, seed) {
  const t0 = Date.now(), heard = [], run = makeRun(makeChip(), assemble, m => { if (m.step === "heard") heard.push(m.i); else if (m.step === "learned") whole.notes = m.notes; });
  const found = run.lesson(s, lesson, { seed, jitter: .02, gap: 45 }), r = { found, heard: heard.length, wrong: [] };
  if (found) {
    if (!sameSignal(found, s, [[0], [255], ...lesson, payload(), payload()])) r.wrong.push("other rules");
    for (const x of [text("Hello"), payload()]) { const m = run.speak(x); if (!m.ok || m.read.join() !== x.join()) r.wrong.push("speak: " + m.why); }
    for (const x of [text("World"), payload()]) if (run.understand(x).said.join() !== [0, x.length, ...x].join()) r.wrong.push("understand");
    if (s.check !== "none") for (let i = 0; i < 2; i++) { const x = payload(); if (run.understand(x, below(8 * x.length)).said[0] !== 1) r.wrong.push("a damaged message was not refused"); }
  }
  r.s = (Date.now() - t0) / 1000; r.clocks = run.chip.clocks;
  return r;
}
const first = whole(FIRST.sheet, FIRST.lesson, FIRST.seed);
check("the first protocol", first.found && !first.wrong.length, `learned from ${first.heard} recordings, ${first.s} s, ${first.wrong.join(", ")}`);
const count = { learned: 0, "not sure": 0, wrong: 0 };
let slowest = 0;
for (let i = 0; i < N; i++) {
  const s = Draw.sheet(random);
  s.slot_ns = +(600 * (5000 / 600) ** random()).toPrecision(3);                       // the range of the page
  const r = whole(s, Array.from({ length: 8 }, payload), i), what = r.wrong.length ? "wrong" : r.found ? "learned" : "not sure";
  count[what]++; slowest = Math.max(slowest, r.s);
  check(what, !r.wrong.length, `${shape(s)}, step ${s.slot_ns} ns, ${r.heard} recordings, ${r.clocks} clocks, ${r.s} s ${r.found ? r.wrong.join(", ") : whole.notes}`);
}
console.log(`${N} drawn protocols: ${Object.entries(count).map(([k, n]) => `${k} ${n}`).join(", ")}; the slowest took ${slowest} s`);

// 4. controls: a rule that is a little wrong must show
const tell = () => {}, x = text("Hello");
for (const [name, but] of [["mask", { mask: 0xAF }], ["order", { order: "msb" }], ["step", { slot_ns: 1040 }], ["check", { check: { ...FIRST.sheet.check, init: 0xC7 } }], ["tail", { tail: 3 }]]) {
  const other = { ...FIRST.sheet, ...but }, run = makeRun(makeChip(), assemble, tell);
  run.lesson(FIRST.sheet, FIRST.lesson, { seed: 1, jitter: .02, gap: 45 });
  run.chip.load(Program.speak(other), Program.understand(other), 0);
  const said = run.speak(x), got = run.understand(x).said.join() === [0, 5, ...x].join();
  check(`control: another ${name}`, !sameSignal(other, FIRST.sheet, [x]) && !(said.ok && got), `the device ${said.ok ? "read it" : "did not accept it: " + said.why}; the chip ${got ? "read it" : "did not"}`);
}
console.log(bad ? `PAGE TEST FAIL: ${bad}` : "PAGE TEST PASS");
process.exit(bad ? 1 : 0);
