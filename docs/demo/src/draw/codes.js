// 준비된 그림 넷, 아무거나 뽑기, 그림을 담은 링크, 그리고 칩에 프로그램을 싣고 글자를 보내 핀을 기록하는 한 번의 실행
"use strict";
const levels = s => [...s].map(Number);
// same: the table of the repository with the same fields, so that the program has the same words
const EXAMPLES = [
  { id: "own", name: "A made-up code", text: "Hello", zero: levels("110100"), one: levels("101110"), preamble: levels("11110000"), postamble: levels("1"), idle: 0, slot_ticks: 10, order: "msb", gap_ticks: 0,
    note: "Made up for this page. Flip a step, and the chip gets another program." },
  { id: "ws2812", name: "LED strip", text: "Hello", zero: levels("1000"), one: levels("1100"), preamble: [], postamble: [], idle: 0, slot_ticks: 8, order: "msb", gap_ticks: 7500, same: "firmware/gen/ws2812",
    note: "The code of WS2812B LEDs: a short pulse is a 0, a long one a 1." },
  { id: "nec", name: "TV remote", text: "A", zero: levels("10"), one: levels("1000"), preamble: levels("111111111111111100000000"), postamble: levels("1"), idle: 0, slot_ticks: 14062, order: "lsb", gap_ticks: 250000, same: "firmware/gen/nec_ir",
    note: "The NEC code of infrared remotes, without its carrier: the pause after a pulse is the bit." },
  { id: "dali", name: "Room lights", text: "Hi", zero: levels("10"), one: levels("01"), preamble: levels("01"), postamble: levels("1111"), idle: 1, slot_ticks: 10417, order: "msb", gap_ticks: 229174, same: "firmware/gen/dali_tx",
    note: "DALI, the bus of the lamps in a building: the line goes up in the middle of a 1 and down in the middle of a 0." },
];
const MOST = { bit: 16, mark: 32, text: 12, step: 0xFFFF, gap: 1 << 24 };
const specOf = (d, name) => ({ name, pin: 0, drive: "push", slot_ticks: d.slot_ticks, idle: d.idle, order: d.order, zero: d.zero, one: d.one, preamble: d.preamble, postamble: d.postamble, gap_ticks: d.gap_ticks });

// ---- a drawing in a link: #zero=1000&one=1100&start=&end=&step=8&rest=0&first=msb&gap=0&text=Hello ----
function toLink(d) {
  return "#" + [["zero", d.zero.join("")], ["one", d.one.join("")], ["start", d.preamble.join("")], ["end", d.postamble.join("")], ["step", d.slot_ticks], ["rest", d.idle], ["first", d.order], ["gap", d.gap_ticks], ["text", d.text]]
    .map(([k, v]) => k + "=" + encodeURIComponent(v)).join("&");
}
function fromLink(hash) {                                      // null: not a drawing
  let q;
  try { q = Object.fromEntries(hash.replace(/^#/, "").split("&").map(x => { const i = x.indexOf("="); return [x.slice(0, i), decodeURIComponent(x.slice(i + 1))]; })); } catch (e) { return null; }
  const shape = (s, lo, hi) => typeof s === "string" && /^[01]*$/.test(s) && s.length >= lo && s.length <= hi ? levels(s) : null;
  const number = (s, lo, hi) => /^\d{1,8}$/.test(s || "") && +s >= lo && +s <= hi ? +s : null;
  const d = {
    zero: shape(q.zero, 1, MOST.bit), one: shape(q.one, 1, MOST.bit), preamble: shape(q.start, 0, MOST.mark), postamble: shape(q.end, 0, MOST.mark),
    slot_ticks: number(q.step, 7, MOST.step), idle: number(q.rest, 0, 1), order: ["msb", "lsb"].includes(q.first) ? q.first : null, gap_ticks: number(q.gap, 0, MOST.gap),
    text: /^[ -~]{0,12}$/.test(q.text ?? "?".repeat(99)) ? q.text : null,
  };
  return Object.values(d).includes(null) ? null : d;
}

// ---- a drawing by chance that can be read: a start and an end that are not at rest, and two shapes that cannot be mixed up ----
function surprise(random, text) {
  const n = (lo, hi) => lo + Math.floor(random() * (hi - lo + 1)), some = k => Array.from({ length: k }, () => n(0, 1)), lively = a => a.some((v, i) => i && v !== a[i - 1]);
  const idle = n(0, 1), d = { idle, order: n(0, 1) ? "msb" : "lsb", gap_ticks: 0, preamble: [1 - idle, ...some(n(1, 7))], postamble: [...some(n(0, 2)), 1 - idle], text };
  do { d.zero = some(n(2, 7)); d.one = some(n(2, 7)); } while (!lively(d.zero) || !lively(d.one) || [...d.zero, ...d.one].join() === [...d.one, ...d.zero].join());
  d.slot_ticks = Math.max(shortest(d), n(8, 25));
  return d;
}

// ---- one run: load the program, wait until the line is at rest, record, give the text to the chip ----
function* sendText(bench, words, d, bytes) {
  yield* bench.load(words, 0);
  yield* bench.run(200);
  const last = bench.trace[bench.trace.length - 1];
  bench.t0 = bench.now(); bench.trace = [[bench.t0, ...last.slice(1)]];
  bench.send = [bytes.length, ...bytes];
  while (bench.send.length) yield* bench.serve();
  const end = bench.clocks + (levelsOf(d, bytes).length + 4) * d.slot_ticks * 2 + 600;                // as long as the message lasts in the drawing, and four steps
  while (bench.clocks < end) yield* bench.run(Math.min(400, end - bench.clocks));
}
const wireOf = (bench, pin) => bench.trace.map(e => [e[0], e[1] >> pin & 1]);
if (typeof module !== "undefined") module.exports = { EXAMPLES, MOST, specOf, toLink, fromLink, surprise, sendText, wireOf, levels };
