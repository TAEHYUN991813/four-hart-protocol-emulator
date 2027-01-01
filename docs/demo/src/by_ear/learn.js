// examples/by_ear/learn.py 를 옮긴 배우는 프로그램: 칩이 기록한 여덟 메시지와 그 내용만으로 처음 보는 프로토콜의 규칙(sheet)을 알아내며, test_port.js 가 원본과 글자 하나까지 견줌
// SPDX-License-Identifier: Apache-2.0
"use strict";
// The learner of examples/by_ear/learn.py in JavaScript, step by step the same. In a page this script makes the constant Learn, in
// Node it is a module.
//   Learn.learn(hear, payloads)   {sheet, notes}: the sheet and what was learned in words, a list of lines;
//                                 or {sheet: null, notes: reason} if it is not sure
//   Learn.describe(sheet)         the same lines for any sheet, also a drawn one
//   hear(i, prescale)             makes the device send message i again and returns the chip's record at once, not a promise:
//                                 {entries: [[pins, dt], ...], trigger, prescale, full}, trigger null if nothing changed
//   payloads                      the bytes of the eight messages
// Why each step is as it is, is told in learn.py.
const Learn = (() => {
  const TICK = 20;                                             // ns, one clock of the chip
  const ROOM = 440;                                            // entries of the record that a message may take
  const SKEW = 6;                                              // clocks: the changes of one instant can come 100 ns apart
  const SLOT = [600, 30000];                                   // ns, the range of the rules
  class Unsure extends Error {}                                // the reason why there is no sheet

  // --- Python in JavaScript ---
  const sum = a => { let s = 0; for (const v of a) s += v; return s; };
  const last = a => a[a.length - 1], range = (a, b) => Array.from({ length: Math.max(0, b - a) }, (_, i) => a + i);
  const equal = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
  const best = (a, key) => a.reduce((x, y) => key(y) > key(x) ? y : x);                        // max(a, key=key): the first one of equals
  const split = (s, n) => range(0, Math.ceil(s.length / n)).map(i => s.slice(i * n, i * n + n));
  const one = a => new Set(a).size === 1;                      // all the same
  function round(x) {                                          // a half goes to the even number
    const low = Math.floor(x), part = x - low;
    return part > 0.5 || part === 0.5 && low % 2 ? low + 1 : low;
  }
  function fixed(x, n) {                                       // f"{x:.nf}", x >= 0: also here a half goes to the even digit
    const y = x * 10 ** n;
    return Number.isInteger(x * 2 ** (n + 1)) && y % 1 === 0.5 ? (round(y) / 10 ** n).toFixed(n) : x.toFixed(n);
  }
  function general(x) {                                        // f"{x:.4g}" for 0.0001 <= x < 9999.5
    let n = 3;
    for (let p = 10; x >= p; p *= 10) n--;
    for (let p = 1; x < p; p /= 10) n++;
    return String(Number(fixed(x, n)));
  }
  function repr(v) {
    if (typeof v === "boolean") return v ? "True" : "False";
    if (typeof v === "string") return `'${v}'`;
    if (Array.isArray(v)) return `[${v.map(repr).join(", ")}]`;
    return typeof v === "object" ? `{${Object.entries(v).map(([k, x]) => `'${k}': ${repr(x)}`).join(", ")}}` : String(v);
  }
  const str = v => typeof v === "string" ? v : repr(v);
  const hex = (v, digits) => "0x" + v.toString(16).toUpperCase().padStart(digits, "0");
  function twister(seed) {                                     // random.Random(seed) for a small whole number: below(n) as randrange(n)
    const mt = [19650218];
    for (let i = 1; i < 624; i++) mt.push(Math.imul(1812433253, mt[i - 1] ^ mt[i - 1] >>> 30) + i >>> 0);
    let i = 1, at = 624;
    const mix = (factor, add) => {
      mt[i] = (mt[i] ^ Math.imul(mt[i - 1] ^ mt[i - 1] >>> 30, factor)) + add >>> 0;
      if (++i > 623) { mt[0] = mt[623]; i = 1; }
    };
    for (let k = 0; k < 624; k++) mix(1664525, seed);
    for (let k = 0; k < 623; k++) mix(1566083941, -i);
    mt[0] = 0x80000000;
    const word = () => {
      if (at === 624) {
        for (let k = 0; k < 624; k++) {
          const y = mt[k] & 0x80000000 | mt[(k + 1) % 624] & 0x7fffffff;
          mt[k] = (mt[(k + 397) % 624] ^ y >>> 1 ^ (y & 1 ? 0x9908b0df : 0)) >>> 0;
        }
        at = 0;
      }
      let y = mt[at++];
      y ^= y >>> 11; y ^= y << 7 & 0x9d2c5680; y ^= y << 15 & 0xefc60000;
      return (y ^ y >>> 18) >>> 0;
    };
    return n => { const spare = Math.clz32(n); let v = word() >>> spare; while (v >= n) v = word() >>> spare; return v; };
  }

  // --- 1. the record ---
  // The changes [[clock, pins], ...], the first pair is the rest before them; whether the end is in the record; and the entries
  // that one change takes. A tick of dt is 2**prescale clocks; a filler stands for 256 ticks (docs/capture.md).
  function heard(record) {
    const e = record.entries, step = 2 ** record.prescale, trigger = record.trigger;
    if (trigger === null) throw new Unsure("nothing changed on the wires");
    const rest = (trigger ? e[trigger - 1] : last(e))[0], alone = [];                          // alone: [[clock, wire], ...]
    let t = 0, before = rest, entries = 0;
    e.slice(trigger).forEach(([pins, dt], i) => {
      const filler = dt === 255 && pins === before;
      t += i === 0 ? 0 : filler ? 256 * step : dt * step + 1;
      if (!filler) {
        entries++;
        for (let w = 0; w < 8; w++) if ((pins ^ before) >> w & 1) alone.push([t, w]);
        before = pins;
      }
    });
    // changes of different wires that can be SKEW clocks apart belong to one instant
    const count = range(0, 8).map(v => alone.filter(([, w]) => w === v).length), instants = [];
    for (const [t0, w] of alone) {
      const now = last(instants);
      if (now && t0 - now[0][0] < SKEW + step && now.every(([, v]) => w !== v)) now.push([t0, w]);
      else instants.push([[t0, w]]);
    }
    if (instants.length < 3) throw new Unsure("too few changes on the wires");
    const out = [[0, rest]];
    for (const together of instants)                           // its time is that of the wire that changes most: the clock
      out.push([best(together, x => count[x[1]])[0], last(out)[1] ^ sum(together.map(([, w]) => 1 << w))]);
    const gaps = out.slice(2).map((b, i) => b[0] - out[i + 1][0]);
    return { changes: out, whole: !record.full || gaps.length > 0 && t - last(out)[0] >= 20 * Math.min(...gaps), each: entries / instants.length };
  }
  function steady(changes) {                                   // the places in changes[1:] where the wire that changes most often does
    const turns = changes.slice(1).map((b, i) => changes[i][1] ^ b[1]);
    const wire = best(range(0, 8), w => sum(turns.map(v => v >> w & 1)));
    return range(0, turns.length).filter(k => turns[k] >> wire & 1);
  }
  function fitting(gaps, crowd, prescale) {                    // how many of these gaps, in clocks, fit the record at a time step
    let used = 1;
    for (let k = 0; k < gaps.length; k++) {
      used += crowd + Math.floor(Math.trunc(gaps[k]) / (256 << prescale));
      if (used > ROOM) return k;
    }
    return gaps.length;
  }
  function listen(hear, payloads) {                            // all messages in full, all records, and the entries of one change
    const messages = Array(payloads.length).fill(null), records = [];
    let crowd = 1;
    const take = (i, prescale) => {
      const { changes, whole, each } = heard(hear(i, prescale));
      records.push([i, prescale, changes]);
      crowd = Math.max(crowd, each);
      if (whole) messages[i] = changes;
      return whole;
    };
    const order = range(0, payloads.length).sort((a, b) => payloads[b].length - payloads[a].length);
    const used = [2, 4, 6].find(p => take(order[0], p));       // the longest message sets the time step
    if (used === undefined) throw new Unsure("the longest message does not fit the record");
    const m = messages[order[0]], gaps = m.slice(2).map((b, i) => b[0] - m[i + 1][0]);
    gaps.push(20 * Math.min(...gaps));                         // and the silence that shows the end
    const fine = range(0, used).find(p => fitting(gaps, crowd, p) === gaps.length), step = fine === undefined ? used : fine;
    for (const i of order.slice(1)) if (![step, step + 1, step + 2].some(p => take(i, p))) throw new Unsure(`message ${i} does not fit the record`);
    return { messages, records, crowd };
  }

  // --- 2. the slot ---
  function grids(gaps) {                                       // slots, in clocks and longest first, of which all gaps [[clocks, time step], ...] are whole multiples
    const low = gaps.reduce((x, y) => y[0] < x[0] || y[0] === x[0] && y[1] < x[1] ? y : x), found = [];
    for (let parts = 1; parts < 7; parts++) {                  // the shortest gap is this many slots
      const near = gaps.filter(([g, step]) => g <= low[0] * (1 + 0.2 / parts) + low[1] + step).map(([g]) => g);
      let slot = sum(near) / near.length / parts, k;
      for (let n = 0; n < 5; n++) {
        k = gaps.map(([g]) => Math.max(1, round(g / slot)));
        slot = sum(gaps.map(([g], i) => k[i] * g)) / sum(k.map(a => a * a));
      }
      let fits = SLOT[0] * 0.99 <= slot * TICK && slot * TICK <= SLOT[1] * 1.01 && found.every(s => Math.abs(slot / s - 1) > 0.01);
      for (const a of new Set(k)) {                            // all gaps of a slots, each alone and their mean
        const mine = gaps.filter((_, i) => k[i] === a), off = mine.map(([g]) => g - a * slot);
        const bound = 0.1 * slot + Math.max(...mine.map(([, step]) => step));
        fits = fits && Math.max(...off.map(Math.abs)) <= bound + 0.02 * slot;
        fits = fits && Math.abs(sum(off)) / off.length <= 2 * bound / Math.sqrt(off.length) + 0.01 * slot;
      }
      if (fits) found.push(slot);
    }
    return found;
  }
  function doubt(x, crowd, slot, prescale, [low, high]) {      // the variance of the slot, as a part of itself, from one record with changes at the slots x
    const n = x.length, step = 2 ** prescale, square = v => v * v;
    if (n < 3) return Infinity;
    const noise = 4 * square(high) + square(step / slot), walk = 1.2 * n * crowd * (step - 1) / square(slot);
    const ticks = step / Math.max(1, 2 * low * slot);          // the width of the jitter fits this often in a step
    const bias = square(n * crowd / slot) * Math.min(step - 1, ticks > 2 ? ticks - 1 : square(ticks) / 4);
    return (noise / n + walk + bias) / square(last(x) - x[0]);
  }
  function measure(hear, messages, records, crowd, slots, slot, end) {         // the slot in clocks: every record gives one value by least squares
    const used = slots.map((_, i) => records.filter(r => r[0] === i).length);
    const alike = ([i, , changes]) => changes.slice(0, messages[i].length).every((a, k) => a[1] === messages[i][k][1]);
    records = records.filter(alike);
    const ruler = (i, changes) => {                            // the steady changes of a record: their slots, and their times in clocks
      const places = steady(changes).filter(k => k < slots[i].length);
      return [places.map(k => slots[i][k]), places.map(k => changes[k + 1][0])];
    };
    const jitter = () => {                                     // the least and the most jitter that explains the gaps of the records with the finest time step
      const finest = Math.min(...records.map(r => r[1])), off = [];
      for (const [i, p, changes] of records) if (p === finest) {
        const [x, t] = ruler(i, changes);
        for (let k = 0; k < x.length - 1; k++) { const d = (t[k + 1] - t[k]) / slot - (x[k + 1] - x[k]); off.push(d * d); }
      }
      const mean = sum(off) / off.length, step = 2 ** finest / slot;
      return [mean - step * step, mean].map(v => Math.min(0.05, Math.sqrt(1.5 * Math.max(0, v))));
    };
    const reach = (i, prescale) => slots[i].slice(0, fitting(slots[i].slice(1).map((b, k) => (b - slots[i][k]) * slot), crowd, prescale) + 1);
    const result = known => {
      let over = 0, under = 0;
      for (const [i, prescale, changes] of records) {
        const [x, t] = ruler(i, changes), mx = sum(x) / x.length, mt = sum(t) / t.length;
        if (x.length > 2) {
          const weight = 1 / doubt(x, crowd, slot, prescale, known);
          over += weight * sum(x.map((a, k) => (a - mx) * (t[k] - mt))) / sum(x.map(a => (a - mx) * (a - mx)));
          under += weight;
        }
      }
      return [over / under, 1 / Math.sqrt(under)];
    };
    const order = range(0, slots.length).sort((a, b) => last(slots[b]) - last(slots[a]));
    for (const i of [...order, ...order, ...order]) {
      const known = jitter();
      if (result(known)[1] * end < 0.03) break;
      if (used[i] < 4) {
        used[i]++;
        const prescale = best(range(0, 8), p => -doubt(reach(i, p), crowd, slot, p, known));
        records.push(...[[i, prescale, heard(hear(i, prescale)).changes]].filter(alike));
      }
    }
    return result(jitter())[0];
  }

  // --- 3. levels and bits ---
  function unstuffed(bits, stuff) {                            // the bits without the ones that were put in; null if the rule does not hold
    if (stuff === "none") return bits;
    const n = stuff.after, equals = stuff.of === "equal", out = [];
    let run = 0, before = null;
    for (const b of bits) {
      if (run === n) {
        if (b === before) return null;
        run = equals ? 1 : 0;
      } else {
        out.push(b);
        run = equals ? (b === before ? run + 1 : 1) : b ? run + 1 : 0;
      }
      before = b;
    }
    return run === n ? null : out;
  }
  function starts(runs, code) {                                // the start patterns that all messages can begin with
    const out = code === "edges" || code === "pulse" ? [[]] : [], first = runs[0];
    const second = Math.min(...runs.map(r => r.length > 1 ? r[1] : 0));
    if (runs.every(r => r[0] === first[0]) && first[0] >= 4 && first[0] <= 16) for (const k of range(2, Math.min(8, second) + 1)) out.push([first[0], k]);
    const ones = Math.max(0, first.findIndex(r => r !== 1)), head = first.slice(0, ones + 1);
    const same = runs.every(r => equal(r.slice(0, ones + 1), head) && r.length > ones + 1);
    if (same && [4, 6, 8, 10, 12].includes(ones) && first[ones] >= 2 && first[ones] <= 4)
      for (const y of range(2, Math.min(4, ...runs.map(r => r[ones + 1])) + 1)) out.push([...Array(ones).fill(1), first[ones], y]);
    return out;
  }
  function body(runs, start, tail) {                           // the levels between start and tail, one character per slot, 1 = active
    const s = runs.map((r, i) => (i & 1 ? "0" : "1").repeat(r)).join("");
    return s.slice(sum(start), s.length - tail);
  }
  const toggles = s => [...s].map((c, i) => Number((i ? s[i - 1] : "0") !== c));               // 1 where the level changes; before the first slot is idle

  function* oneWire(runs, idle) {                              // all readings of one wire: [fields of the sheet, bits of every message, bits per byte or null]
    const nothing = { start: [], tail: 0, stuff: "none" }, level = c => Number(c) ^ idle;
    // word: every byte brings its own start and stop
    for (const perByte of [8, 9]) for (const stop of [1, 2]) {
      const size = 1 + perByte + stop, cut = runs.map(r => split(body(r, [], 0), size));
      for (const m of cut) m.push(m.pop().padEnd(size, "0"));
      if (cut.every(m => m.every(w => w[0] === "1" && w.slice(-stop) === "0".repeat(stop))))
        for (const v of [0, 1]) yield [{ code: "word", one: v, stop, ...nothing }, cut.map(m => m.flatMap(w => [...w.slice(1, -stop)].map(c => Number(level(c) === v)))), perByte];
    }
    const least = Math.min(...runs.map(last));                 // the last run is active and holds the tail
    for (const start of starts(runs, "level")) for (let tail = 0; tail <= Math.min(4, least); tail++) {
      const bodies = runs.map(r => body(r, start, tail)), both = { start, tail }, halves = bodies.map(s => split(s, 2));
      if (tail) {
        for (let n = 3; n < 8; n++) {
          const stuff = { after: n, of: "equal" }, ones = { after: n, of: "ones" };
          for (const v of [0, 1]) {
            yield [{ code: "level", one: v, stuff, ...both }, bodies.map(s => unstuffed([...s].map(c => Number(level(c) === v)), stuff)), null];
            yield [{ code: "toggle", on: v, stuff, ...both }, bodies.map(s => unstuffed(toggles(s).map(c => Number(c === v)), stuff)), null];
          }
          yield [{ code: "toggle", on: 0, stuff: ones, ...both }, bodies.map(s => unstuffed(toggles(s).map(c => 1 - c), ones)), null];
        }
        if (halves.every(m => m.every(h => h === "10" || h === "01")))
          for (const v of ["10", "01"]) yield [{ code: "halves", one: v, stuff: "none", ...both }, halves.map(m => m.map(h => Number(level(h[0]) === Number(v[0])))), null];
      }
      const places = bodies.map(s => split(s, 4));
      if (!tail) for (const m of places) m.push(m.pop().padEnd(4, "0"));
      if (places.every(m => m.every(g => g.length === 4 && g.split("1").length === 2)))
        yield [{ code: "pairs", stuff: "none", ...both }, places.map(m => m.flatMap(g => [g.indexOf("1") >> 1, g.indexOf("1") & 1])), 8];
    }
    for (const start of starts(runs, "edges")) {
      for (let tail = 1; tail <= Math.min(4, least); tail++) {
        const bodies = runs.map(r => toggles(body(r, start, tail)));
        if (bodies.every(s => s.length % 2 === 0 && s.every((c, i) => i % 2 || c)))
          for (const on of [0, 1]) yield [{ code: "edges", on, start, tail, stuff: "none" }, bodies.map(s => s.filter((_, i) => i % 2).map(c => Number(c === on))), null];
      }
      // pulse: pairs of an active and an idle run
      const rest = runs.map(r => sum(start) === sum(r.slice(0, start.length)) ? r.slice(start.length) : []);
      for (let tail = 0; tail < 5; tail++) {
        if (!rest.every(r => r.length) || tail && rest.some(r => last(r) !== tail)) continue;
        const cut = rest.map(r => split(tail ? r.slice(0, -1) : r, 2)), kinds = [];
        for (const p of cut.flat()) if (p.length === 2 && !kinds.some(k => equal(k, p))) kinds.push(p);
        kinds.sort((p, q) => p[0] - q[0] || p[1] - q[1]);
        if (kinds.length !== 2 || Math.max(...kinds.flat()) > 6 || !tail && kinds[0][0] === kinds[1][0]) continue;
        // without a tail the idle time of the last bit is part of the silence
        const symbols = cut.map(m => m.map(p => kinds.findIndex(k => tail ? equal(k, p) : k[0] === p[0])));
        for (const [zero, v] of [[0, 1], [1, 0]])
          yield [{ code: "pulse", zero: [...kinds[zero]], one: [...kinds[v]], start, tail, stuff: "none" }, symbols.map(m => m.map(k => k < 0 ? 2 : Number(k === v))), null];
      }
    }
  }
  function permutations(a) { return a.length < 2 ? [a] : a.flatMap((v, i) => permutations([...a.slice(0, i), ...a.slice(i + 1)]).map(p => [v, ...p])); }
  function* clocked(messages, slots, pins, rest) {             // all readings of a clock beside the data, with or without a select wire
    for (const order of permutations(pins)) {
      const [data, clock, select] = order, fields = { code: "clocked", idle: rest >> data & 1, select: "none" };
      const ends = messages.map((m, i) => {
        const seen = [];                                       // [[slot, wire, level], ...]
        let state = rest;
        slots[i].forEach((at, k) => {
          const p = m[k + 1][1];
          for (const w of order) if ((p ^ state) >> w & 1) seen.push([at, w, p >> w & 1]);
          state = p;
        });
        return [seen, seen.filter(([, w]) => w === clock).map(([at]) => at)];
      });
      if (ends.some(([, c]) => !c.length || c.length % 2 || c.some((b, k) => k && b - c[k - 1] !== 1))) continue;           // a clock changes in every slot from the first change on
      for (const late of [true, false]) {
        const bits = [], leads = [];
        let fits = true;
        for (const [seen, c] of ends) {
          const begin = c[0] - late, changes = seen.filter(([, w]) => w === data);
          if (changes.some(([at]) => (at - begin) % 2)) { fits = false; break; }               // the data changes only where a bit begins
          const level = [rest >> data & 1, ...changes.map(([, , v]) => v)];
          bits.push(range(0, c.length / 2).map(k => level[changes.filter(([at]) => at <= begin + 2 * k).length]));
          if (order.length === 3) {
            const sel = seen.filter(([, w]) => w === select).map(([at]) => at);
            leads.push(sel.length === 2 ? [begin - sel[0], last(sel) - begin - c.length] : null);
          }
        }
        if (!fits) continue;
        const f = { ...fields, clock: { idle: rest >> clock & 1, edge: late ? "late" : "early" }, pins: [...order] };
        if (order.length === 3) {
          if (leads.includes(null) || !leads.every(v => equal(v, leads[0])) || !leads[0].every(v => v >= 1 && v <= 4)) continue;
          f.select = { active: 1 - (rest >> select & 1), lead: leads[0][0], trail: leads[0][1] };
        }
        for (const v of [0, 1]) yield [{ ...f, one: v }, bits.map(m => m.map(b => Number(b === v))), null];
      }
    }
  }

  // --- 4. the bytes ---
  function* bytesOf(bits, payloads, perByte) {                 // all ways to read the bits as bytes that hold the payloads: fields of the sheet
    if (bits.some(m => m === null || m.includes(2))) return;
    for (const size of perByte === null ? [8, 9] : [perByte]) {
      const more = bits.map((m, i) => m.length / size - payloads[i].length), extra = more[0];
      if (!one(more) || ![0, 1, 2, 3, 4, 5].includes(extra)) continue;
      const groups = bits.map(m => split(m, size));
      let parity = "none";
      if (size === 9) {
        const sums = groups.flatMap(m => m.map(g => sum(g) & 1));
        if (!one(sums)) continue;
        parity = sums[0] ? "odd" : "even";
      }
      for (const order of ["msb", "lsb"]) {
        const data = groups.map(m => m.map(g => sum(g.slice(0, 8).map((b, k) => b << (order === "msb" ? 7 - k : k)))));
        for (const head of [0, 1, 2]) for (const length of [0, 1]) for (const check of [0, 1, 2]) {
          const at = head + length;
          if (at + check !== extra) continue;
          const masks = data.flatMap((m, i) => Array.from(payloads[i], (c, k) => m[at + k] ^ c));
          if (!one(masks) || !data.every(m => equal(m.slice(0, head), data[0].slice(0, head)))) continue;
          let kind = "none";
          if (length) {
            const counts = data.map((m, i) => m[head] - payloads[i].length);
            if (!one(counts) || counts[0] !== 0 && counts[0] !== check) continue;
            kind = counts[0] === 0 ? "payload" : "rest";
          }
          const fields = { order, parity, head: data[0].slice(0, head), length: kind, mask: masks[0] };
          if (!check) { yield { ...fields, check: "none" }; continue; }
          for (const cover of ["all", "payload"]) {
            const covered = data.map(m => m.slice(cover === "all" ? 0 : at, m.length - check));
            for (const c of checks(covered, data.map(m => m.slice(-check)))) yield { ...fields, check: { ...c, cover } };
          }
        }
      }
    }
  }

  // --- 5. the check ---
  const mirrored = (v, width) => { let out = 0; for (let i = 0; i < width; i++) out |= (v >> i & 1) << width - 1 - i; return out; };
  // Polynomials over GF(2) are BigInt here: bit i is the coefficient of x^i, and they have up to 120 bits.
  const size = a => { if (!a) return 0; const s = a.toString(16); return 4 * s.length - Math.clz32(parseInt(s[0], 16)) + 28; };         // Python: a.bit_length()
  function times(a, b) { let out = 0n; for (; b; b &= b - 1n) out ^= a * (b & -b); return out; }
  function divide(a, b) {
    const n = size(b);
    let q = 0n;
    for (let m = size(a); m >= n; m = size(a)) { const s = BigInt(m - n); q |= 1n << s; a ^= b << s; }
    return [q, a];
  }
  function common(a, b) { while (b) [a, b] = [b, divide(a, b)[1]]; return a; }
  function* checks(covered, sent) {                            // all rules that give the check bytes of every message
    if (sent[0].length === 1) {
      const values = sent.map(s => s[0]);
      for (const [kind, start] of [["sum", values.map((v, i) => v - sum(covered[i]) & 255)], ["negsum", values.map((v, i) => -v - sum(covered[i]) & 255)],
        ["xor", values.map((v, i) => covered[i].reduce((x, b) => x ^ b, v))]]) if (one(start)) yield { kind, start: start[0] };
      for (const c of crcs(covered, values, 8)) yield { kind: "crc8", ...c };
    } else for (const first of ["high", "low"]) {
      const values = sent.map(s => first === "high" ? s[0] << 8 | s[1] : s[1] << 8 | s[0]);
      for (const c of crcs(covered, values, 16)) yield { kind: "crc16", ...c, first };
    }
  }
  // All CRCs with these values: value + xorout = data * x^width + init * x^bits (mod G), G = x^width + poly. The sum of two messages
  // loses xorout, and two such sums together lose init. What is left is a multiple of G, so G is found as a common divisor.
  function* crcs(covered, values, width) {
    const w = BigInt(width), number = m => m.reduce((x, b) => x << 8n | BigInt(b), 0n), bitsOf = m => 1n << BigInt(8 * m.length);
    for (const mirror of [false, true]) {
      const data = covered.map(m => number(mirror ? m.map(b => mirrored(b, 8)) : m)), value = values.map(v => BigInt(mirror ? mirrored(v, width) : v));
      const sums = data.slice(1).map((d, i) => [(d ^ data[0]) << w ^ value[i + 1] ^ value[0], bitsOf(covered[i + 1]) ^ bitsOf(covered[0])]);              // e = init * f (mod G)
      let multiple = 0n;
      sums.forEach(([e, f], i) => {
        for (const [e2, f2] of sums.slice(i + 1)) {
          const shared = common(f, f2);
          if (shared) multiple = common(multiple, times(e, divide(f2, shared)[0]) ^ times(e2, divide(f, shared)[0]));
        }
      });
      for (const [e, f] of sums) if (!f) multiple = common(multiple, e);
      while (multiple && !(multiple & 1n)) multiple >>= 1n;    // poly is odd, so x does not divide G
      const spare = size(multiple) - 1 - width;
      if (spare < 0 || spare > 12) continue;
      for (let h = 1 << spare; h < 2 << spare; h++) {
        const [g, left] = divide(multiple, BigInt(h));
        if (left || size(g) !== width + 1) continue;
        for (const [init, xorout] of initAndXorout(g, sums, data[0], value[0], covered[0].length, w))
          yield { poly: Number(g ^ 1n << w), init: Number(init), mirror, xorout: mirror ? mirrored(Number(xorout), width) : Number(xorout) };
      }
    }
  }
  function* initAndXorout(g, sums, data, value, length, w) {   // pairs that fit all messages: the simplest one of every group that is the same for all lengths
    let f = g, e = 0n;
    for (let [e2, f2] of sums) {                               // Euclid on init * f = e and init * f2 = e2
      while (f2) {
        const [q, left] = divide(f, f2);
        [f, f2, e, e2] = [f2, left, e2, divide(e ^ times(q, e2), g)[1]];
      }
      if (divide(e2, g)[1]) return;
    }
    const [init, left] = divide(e, f), free = divide(g, f)[0], ones = (1n << w) - 1n, simplest = new Map();
    if (left) return;
    const simpler = (a, b) => { const k = a.findIndex((v, i) => v !== b[i]); return k >= 0 && a[k] < b[k]; };
    for (let h = 0; h < 1 << Math.min(size(f) - 1, 12); h++) {
      const i = divide(init ^ times(free, BigInt(h)), g)[1], x = divide(data << w ^ i << BigInt(8 * length), g)[1] ^ value;
      const group = divide(times(i, 0x101n), g)[1];            // equal if the inits differ by the same amount after any byte
      const plain = [[i, x].filter(v => v !== 0n && v !== ones).length, i, x];
      if (!simplest.has(group) || simpler(plain, simplest.get(group))) simplest.set(group, plain);
    }
    for (const [, i, x] of simplest.values()) yield [i, x];
  }

  // --- 6. from a sheet to a signal ---
  function checkOf(c, data) {
    if (c.kind === "sum" || c.kind === "negsum") { const s = c.start + sum(data); return [(c.kind === "sum" ? s : -s) & 255]; }
    if (c.kind === "xor") return [data.reduce((x, b) => x ^ b, c.start)];
    const width = c.kind === "crc8" ? 8 : 16;
    let r = c.init;
    for (const b of data) {
      r ^= (c.mirror ? mirrored(b, 8) : b) << width - 8;
      for (let i = 0; i < 8; i++) r = r << 1 ^ (r >> width - 1 ? c.poly | 1 << width : 0);
    }
    r = (c.mirror ? mirrored(r, width) : r) ^ c.xorout;
    return width === 8 ? [r] : c.first === "high" ? [r >> 8, r & 255] : [r & 255, r >> 8];
  }
  // The message as [[slot, levels], ...], one pair per change, counted from the first change. levels: bit k is the k-th wire of the sheet.
  function signal(sheet, payload) {
    const { check, idle, code } = sheet, tail = check === "none" ? 0 : check.kind === "crc16" ? 2 : 1;
    let data = Array.from(payload, b => b ^ sheet.mask), bits = [], rest = idle, wire = [];
    const front = [...sheet.head, ...(sheet.length === "none" ? [] : [data.length + (sheet.length === "rest" ? tail : 0)])];
    if (tail) data = [...data, ...checkOf(check, check.cover === "all" ? [...front, ...data] : data)];
    for (const b of [...front, ...data]) {
      let ones = 0;
      for (let k = 0; k < 8; k++) { const v = b >> (sheet.order === "lsb" ? k : 7 - k) & 1; bits.push(v); ones += v; }
      if (sheet.parity !== "none") bits.push(ones & 1 ^ (sheet.parity === "odd"));
    }
    if (sheet.stuff !== "none") {
      const n = sheet.stuff.after, equals = sheet.stuff.of === "equal", out = [];
      let run = 0;
      for (const b of bits) {
        run = equals ? (out.length && b === last(out) ? run + 1 : 1) : b ? run + 1 : 0;
        out.push(b);
        if (run === n) { out.push(1 - b); run = equals ? 1 : 0; }
      }
      bits = out;
    }
    const add = (n, v) => { for (let i = 0; i < n; i++) wire.push(v); };
    if (code === "clocked") {
      const early = sheet.clock.edge === "early", low = sheet.clock.idle, select = sheet.select;
      rest = idle | low << 1;
      for (const b of bits) for (const half of [0, 1]) wire.push(b ^ 1 ^ sheet.one | (low ^ half ^ early) << 1);
      if (select !== "none") {
        const on = select.active << 2, alone = rest | on;
        wire = [...Array(select.lead).fill(alone), ...wire.map(v => v | on), ...Array(select.trail).fill(alone)];
        rest |= 1 - select.active << 2;
      }
    } else {
      sheet.start.forEach((r, k) => add(r, idle ^ 1 ^ k & 1));
      if (code === "word") {
        for (const w of split(bits, sheet.parity === "none" ? 8 : 9)) { add(1, 1 - idle); for (const b of w) wire.push(b ^ 1 ^ sheet.one); add(sheet.stop, idle); }
      } else if (code === "level") for (const b of bits) wire.push(b ^ 1 ^ sheet.one);
      else if (code === "halves") for (const b of bits) wire.push(b ^ 1 ^ Number(sheet.one[0]), b ^ 1 ^ Number(sheet.one[1]));
      else if (code === "pulse") for (const b of bits) { const [on, off] = b ? sheet.one : sheet.zero; add(on, 1 - idle); add(off, idle); }
      else if (code === "pairs") for (const [a, b] of split(bits, 2)) for (let k = 0; k < 4; k++) wire.push(idle ^ (k === 2 * a + b));
      else {                                                   // toggle and edges
        let v = idle;
        for (const b of bits) {
          if (code === "edges") wire.push(v ^= 1);
          wire.push(v ^= b === sheet.on);
        }
      }
      add(sheet.tail, 1 - idle);
    }
    wire.push(rest);
    const changes = [];
    wire.forEach((b, k) => { if (b !== (k ? wire[k - 1] : rest)) changes.push([k, b]); });
    const first = changes[0][0];
    for (const c of changes) c[0] -= first;
    return changes;
  }
  const sameSignal = (a, b) => a.length === b.length && a.every(([k, v], i) => k === b[i][0] && v === b[i][1]);

  // --- the lesson ---
  function plainness(sheet) {                                  // small for a sheet that needs few words
    const c = sheet.check, none = c === "none", odd = none ? [] : ["start", "init", "xorout"].filter(k => k in c).map(k => c[k]);
    const full = !none && c.kind === "crc16" ? 0xFFFF : 0xFF;
    return [Number(!none && c.kind.startsWith("crc")), odd.filter(v => v !== 0 && v !== full).length, sheet.head.length, Number(sheet.mask !== 0),
      odd.filter(v => v !== 0).length, Number(sheet.length === "rest"), Number(!none && c.cover === "payload"), sheet.start.length, repr(sheet)];
  }
  function probes(sheets) {                                    // payloads that tell sheets apart: all lengths, any bytes, and long runs of equal bits behind every mask
    const below = twister(1), out = [];
    for (let n = 1; n < 11; n++) for (let i = 0; i < 5; i++) out.push(range(0, n).map(() => below(256)));
    for (const m of [...new Set(sheets.map(s => s.mask))].sort((a, b) => a - b)) {
      for (const v of [0, 255]) for (const n of [1, 4, 10]) out.push(Array(n).fill(v ^ m));
      for (let i = 0; i < 10; i++) out.push(range(0, 10).map(() => [0, 255, 1, 128, 127, 254][below(6)] ^ m));
    }
    return out;
  }
  function read(messages, slot, payloads) {                    // all sheets, with this slot, that give exactly these messages; and the slots of the changes
    const rest = messages[0][0][1];
    let moved = 0;
    for (const m of messages) {
      if (m[0][1] !== rest || last(m)[1] !== rest) throw new Unsure("the wires do not rest at the same levels");
      for (const [, p] of m) moved |= p ^ rest;
    }
    const pins = range(0, 8).filter(p => moved >> p & 1);
    const slots = messages.map(m => { const x = [0]; for (let k = 2; k < m.length; k++) x.push(last(x) + Math.max(1, round((m[k][0] - m[k - 1][0]) / slot))); return x; });
    if (pins.length > 3) throw new Unsure(`${pins.length} wires change`);
    const single = pins.length === 1, idle = rest >> pins[0] & 1, found = [];
    const ways = single ? oneWire(slots.map(x => x.slice(1).map((b, k) => b - x[k])), idle) : clocked(messages, slots, pins, rest);
    for (const [f, bits, perByte] of ways) {
      const fields = single ? { pins, idle, ...f } : { start: [], tail: 0, stuff: "none", ...f };
      for (const more of bytesOf(bits, payloads, perByte)) {
        const sheet = { ...fields, ...more }, levels = v => sum(sheet.pins.map((pin, i) => (v >> pin & 1) << i));
        if (messages.every((m, i) => sameSignal(signal(sheet, payloads[i]), slots[i].map((k, n) => [k, levels(m[n + 1][1])])))) found.push(sheet);
      }
    }
    return { sheets: found, slots };
  }
  function choose(sheets) {                                    // the simplest sheet, if all of them give the same signal for any payload
    const keys = new Map(sheets.map(s => [s, plainness(s)]));
    const order = (a, b) => { const x = keys.get(a), y = keys.get(b), k = x.findIndex((v, i) => v !== y[i]); return k < 0 ? 0 : x[k] < y[k] ? -1 : 1; };
    const [first, ...others] = [...sheets].sort(order), tests = probes(sheets), same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    for (const other of others) if (tests.some(p => !sameSignal(signal(first, p), signal(other, p))))
      throw new Unsure("two rules explain all messages: " + Object.entries(first).filter(([k, v]) => k in other && !same(v, other[k])).map(([k, v]) => `${k} ${str(v)} or ${str(other[k])}`).join("; "));
    return first;
  }
  function learn(hear, payloads) {
    try {
      const { messages, records, crowd } = listen(hear, payloads), gaps = [];
      for (const [, p, m] of records) steady(m).forEach((b, i, all) => { if (i) gaps.push([m[b + 1][0] - m[all[i - 1] + 1][0], 2 ** p * Math.ceil(crowd)]); });
      for (const slot of grids(gaps)) {
        const { sheets, slots } = read(messages, slot, payloads);
        if (!sheets.length) continue;
        const sheet = choose(sheets), end = Math.max(...[0, 85, 170, 255].map(v => last(signal(sheet, Array(10).fill(v)))[0]));
        sheet.slot_ns = Number(fixed(measure(hear, messages, records, crowd, slots, slot, end) * TICK, 1));
        return { sheet, notes: describe(sheet) };
      }
      throw new Unsure("no rule of the page explains all messages");
    } catch (e) {
      if (e instanceof Unsure) return { sheet: null, notes: e.message };
      throw e;
    }
  }
  function describe(s) {                                       // what was learned, in plain words, one line per thing
    const { code, pins, check: c } = s, hl = ["low", "high"], rest = hl[s.idle], active = hl[1 - s.idle], us = slots => `${general(slots * s.slot_ns / 1000)} us`;
    let out;
    if (code === "clocked") {
      const { clock, select } = s;
      out = [`${["two", "three"][pins.length - 2]} wires: data on P${pins[0]}, a clock on P${pins[1]}, which rests ${hl[clock.idle]}`,
        `one bit lasts ${us(2)} and is read in the middle, where the clock goes ${hl[clock.idle ^ (clock.edge === "late")]}`,
        `a 1 is ${hl[s.one]}; the data wire rests ${rest}`];
      if (select !== "none") {
        out[0] += `, and a select on P${pins[2]}`;
        out.push(`select goes ${hl[select.active]} ${us(select.lead)} before the first bit and back ${us(select.trail)} after the last`);
      }
    } else {
      out = [`one wire, P${pins[0]}, rests ${rest}`];
      if (code === "word") out.push(`one bit lasts ${us(1)}; a 1 is ${hl[s.one]}`, `every byte begins with one ${active} bit and ends with ${s.stop} ${rest}`);
      else if (code === "level") out.push(`one bit lasts ${us(1)}; a 1 is ${hl[s.one]}`);
      else if (code === "toggle") out.push(`one bit lasts ${us(1)}; a ${s.on} changes the level, a ${1 - s.on} keeps it`);
      else if (code === "halves") out.push(`one bit lasts ${us(2)}; a 1 is ${hl[s.one[0]]} and then ${hl[1 - s.one[0]]}, a 0 is the other way round`);
      else if (code === "edges") out.push(`one bit lasts ${us(2)}; every bit begins with a change, and a ${s.on} has one more in the middle`);
      else if (code === "pulse") [s.zero, s.one].forEach(([on, off], n) => out.push(`a ${n} is ${us(on)} ${active} and ${us(off)} ${rest}`));
      else if (code === "pairs") out.push(`two bits last ${us(4)}: one ${active} pulse of ${us(1)} in one of four places`);
      if (s.start.length) {
        const pulses = s.start.length / 2 - 1, [on, off] = s.start.slice(-2);
        out.push("a message begins with " + (pulses ? `${pulses} short pulses, then ` : "") + `${us(on)} ${active} and ${us(off)} ${rest}`);
      }
      if (s.tail) out.push(`it ends with ${us(s.tail)} ${active}`);
      if (s.stuff !== "none") out.push(`after ${s.stuff.after} ${s.stuff.of === "equal" ? "equal bits in a row one other bit" : "ones in a row a zero"} is put in`);
    }
    out.push(`${s.order === "msb" ? "high" : "low"} bit first`);
    if (s.parity !== "none") out.push(`every byte is followed by a bit for ${s.parity} parity`);
    if (s.head.length) out.push("the message starts with " + s.head.map(b => hex(b, 2)).join(" "));
    if (s.length !== "none") out.push("a length byte counts the " + (s.length === "payload" ? "payload bytes" : "bytes behind it"));
    if (s.mask) out.push(`every payload byte is XORed with ${hex(s.mask, 2)}`);
    if (c === "none") return [...out, "there is no check"];
    const over = c.cover === "all" ? "all bytes" : "the payload";
    if ("poly" in c) {
      const digits = c.kind === "crc16" ? 4 : 2;
      out.push(`the last ${digits === 2 ? "byte is" : "two bytes are"} a CRC-${4 * digits} of ${over} with polynomial ${hex(c.poly, digits)}`);
      out.push(`it starts at ${hex(c.init, digits)}` + (c.mirror ? ", takes the low bit first" : "") + (c.xorout ? `, is XORed with ${hex(c.xorout, digits)} at the end` : "") + (digits === 4 ? `, ${c.first} byte first` : ""));
    } else out.push(`the last byte is ${{ sum: "the sum", negsum: "minus the sum", xor: "the XOR" }[c.kind]} of ${over}` + (c.start ? ` and ${hex(c.start, 2)}` : ""));
    return out;
  }
  return { learn, describe };
})();
if (typeof module !== "undefined") module.exports = Learn;
