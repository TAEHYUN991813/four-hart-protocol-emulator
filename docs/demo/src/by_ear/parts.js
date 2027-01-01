// 메시지 한 장의 이상 신호에서 시작, 머리, 길이, 내용, 검사 바이트와 비트 하나하나가 놓인 자리를 찾고, 두 규칙이 같은 신호를 내는지 견주는 도구
// SPDX-License-Identifier: Apache-2.0
"use strict";
// Where the parts of a message are, for the labels of the drawings. Everything is read from the ideal signal of a sheet; places are in slots.
//   layout(sheet, payload, damage)   { slots, first: slot of the first change, bytes: [{ name, value, text, a, b }], bits: [[bit, a, b]],
//                                    marks: start and end, wrong: the damaged bit }; value is the byte on the wire, text the byte before the XOR
//   sameSignal(one, other, payloads) do the two sheets make the same signal for these payloads?
function layout(sheet, payload, damage) {
  const { changes, slots } = Device.message(sheet, payload, damage), rest = Device.rest(sheet), [data] = sheet.pins, s = sheet, active = 1 - s.idle;
  const line = Array(slots).fill(rest[data]), start = s.start || [], size = 8 + (s.parity !== "none"), raw = [];
  for (const [slot, pin, level] of changes) if (pin === data) line.fill(level, slot);
  const from = s.code === "clocked" && s.select !== "none" ? s.select.lead : start.reduce((a, b) => a + b, 0);
  const to = slots - (s.code === "clocked" ? s.select === "none" ? 0 : s.select.trail : s.tail);
  const run = (at, level) => { let n = 0; while (at + n < to && line[at + n] === level) n++; return n; };
  const at = i => i < 0 ? s.idle : line[i];
  for (let p = from; p < to;) {                             // [bit, its slots from, to]
    if (s.code === "word") { for (let i = 0; i < size; i++) raw.push([+(line[p + 1 + i] === s.one), p + 1 + i, p + 2 + i]); p += 1 + size + s.stop; }
    else if (s.code === "level") raw.push([+(line[p] === s.one), p, ++p]);
    else if (s.code === "toggle") raw.push([line[p] !== at(p - 1) ? s.on : 1 - s.on, p, ++p]);
    else if (s.code === "clocked") { raw.push([+(line[p] === s.one), p, p + 2]); p += 2; }
    else if (s.code === "halves") { raw.push([+(line[p] === +s.one[0]), p, p + 2]); p += 2; }
    else if (s.code === "edges") { raw.push([line[p] !== line[p + 1] ? s.on : 1 - s.on, p, p + 2]); p += 2; }
    else if (s.code === "pairs") { const k = line.indexOf(active, p) - p; raw.push([k >> 1, p, p + 2], [k & 1, p + 2, p + 4]); p += 4; }
    else {
      const a = run(p, active), b = run(p + a, s.idle), fits = [s.zero, s.one].map(([x, y]) => x === a && (y === b || p + a + b === to)), one = s.zero[0] === s.one[0] ? s.one[1] === b : fits[1];
      raw.push([+one, p, p += one ? s.one[0] + s.one[1] : s.zero[0] + s.zero[1]]);
    }
  }
  const kept = [], stuff = s.stuff || "none";
  for (let i = 0, n = 0, last = null; i < raw.length; i++) {        // without the bits that were put in
    const b = raw[i][0];
    if (stuff !== "none" && n === stuff.after) { n = stuff.of === "equal" ? 1 : 0; last = b; continue; }
    kept.push(raw[i]);
    n = stuff.of === "ones" ? b ? n + 1 : 0 : b === last ? n + 1 : 1; last = b;
  }
  const bytes = [], bits = [];
  for (let i = 0; i < kept.length; i += size) {
    const eight = kept.slice(i, i + 8), frame = s.code === "word";
    bits.push(...eight);
    bytes.push({ value: eight.reduce((v, [b], k) => v | b << (s.order === "msb" ? 7 - k : k), 0), a: eight[0][1] - (frame ? 1 : 0), b: kept[i + size - 1][2] + (frame ? s.stop : 0) });
  }
  bytes.forEach((x, i) => { x.b = i + 1 < bytes.length ? bytes[i + 1].a : x.b; });
  const front = s.head.length + (s.length !== "none"), n = payload.length;
  bytes.forEach((x, i) => { x.name = i < s.head.length ? "head" : i < front ? "length" : i < front + n ? "data" : "check"; x.text = x.name === "data" ? payload[i - front] : null; });
  const marks = from && s.code !== "clocked" ? [{ name: "start", a: 0, b: from }] : [];
  if (s.tail) marks.push({ name: "end", a: to, b: slots });
  const wrong = damage === undefined ? null : bits[8 * (front + (damage >> 3)) + (s.order === "msb" ? damage & 7 : 7 - (damage & 7))];
  return { slots, bytes, bits, marks, wrong, first: changes[0][0] };
}
function sameSignal(one, other, payloads) {                    // the rule for a speaker in rules.md: every change within a quarter of a slot, counted from the first one
  return payloads.every(x => {
    const [a, b] = [one, other].map(s => { const c = Device.message(s, x).changes; return c.map(([slot, pin, level]) => [(slot - c[0][0]) * s.slot_ns, pin, level]); });
    return a.length === b.length && a.every(([t, pin, level], i) => pin === b[i][1] && level === b[i][2] && Math.abs(t - b[i][0]) <= other.slot_ns / 4);
  });
}
