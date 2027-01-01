// examples/by_ear/device.py 를 옮긴 바깥 장치: 규칙(sheet) 하나로 메시지를 말하고, 선의 신호를 읽고, 칩이 말한 신호를 판정하며, test_port.js 가 원본과 글자 하나까지 견줌
// SPDX-License-Identifier: Apache-2.0
"use strict";
// The device of examples/by_ear/device.py in JavaScript. In a page this script makes the constant Device, in Node it is a module.
//   Device.rest(sheet)                                          {pin: level} between messages
//   Device.message(sheet, payload, damage)                      {changes: [[slot, pin, level], ...], slots}: the ideal signal
//   Device.send(sheet, payload, t0_ns, random, jitter, damage)  {changes: [[t_ns, pin, level], ...], end}: with jitter; random()
//                                                               gives a number from 0 to below 1, one for each instant
//   Device.read(sheet, changes, levels)                         {payload: [byte, ...], why: ""} or {payload: null, why}
//   Device.judge(sheet, payload, changes, levels)               {ok, why, off}: off is the largest distance in slots
// damage: the payload bit to turn over after the check is made, 0 is the highest bit of the first byte; leave it out for none.
// changes: those of one message. levels: the eight pins before the message, bit i = Pi.
const Device = (() => {
  class Bad extends Error {}                                   // what the receiver did not find as the sheet says
  const sum = a => a.reduce((x, y) => x + y, 0), hex = a => a.map(b => b.toString(16).padStart(2, "0")).join("");
  const times = (n, v) => Array(Math.max(0, n)).fill(v);       // Python: [v] * n
  function round(x) {                                          // Python rounds a half to the even number
    const low = Math.floor(x), part = x - low;
    return part > 0.5 || part === 0.5 && low % 2 ? low + 1 : low;
  }
  function fixed(x, n) {                                       // f"{x:.nf}", x >= 0: also here a half goes to the even digit
    const y = x * 10 ** n;
    return Number.isInteger(x * 2 ** (n + 1)) && y % 1 === 0.5 ? (round(y) / 10 ** n).toFixed(n) : x.toFixed(n);
  }

  // --- both ways ---
  function crc(data, width, poly, init, mirror, xorout) {
    let reg = init;
    for (const byte of data) for (let i = 0; i < 8; i++) {
      const bit = byte >> (mirror ? i : 7 - i) & 1, out = reg >> width - 1;
      reg = reg << 1 & (1 << width) - 1;
      if (out !== bit) reg ^= poly;
    }
    if (mirror) reg = parseInt([...reg.toString(2).padStart(width, "0")].reverse().join(""), 2);
    return reg ^ xorout;
  }
  const checkSize = check => check === "none" ? 0 : check.kind === "crc16" ? 2 : 1;
  function checkBytes(check, front, body) {                    // over the bytes before the payload and the payload, as they are sent
    if (check === "none") return [];
    const covered = check.cover === "all" ? [...front, ...body] : body, kind = check.kind;
    if (kind === "sum") return [check.start + sum(covered) & 255];
    if (kind === "negsum") return [-(check.start + sum(covered)) & 255];
    if (kind === "xor") return [covered.reduce((x, b) => x ^ b, check.start)];
    const v = crc(covered, kind === "crc16" ? 16 : 8, check.poly, check.init, check.mirror, check.xorout);
    if (kind === "crc8") return [v];
    return check.first === "high" ? [v >> 8, v & 255] : [v & 255, v >> 8];
  }
  function rest(sheet) {
    const pins = sheet.pins, r = { [pins[0]]: sheet.idle };
    if (sheet.code === "clocked") {
      r[pins[1]] = sheet.clock.idle;
      if (sheet.select !== "none") r[pins[2]] = 1 - sheet.select.active;
    }
    return r;
  }

  // --- speaking ---
  function toBytes(sheet, payload, damage) {
    let body = Array.from(payload, b => b ^ sheet.mask);
    const front = [...sheet.head];
    if (sheet.length === "payload") front.push(body.length);
    if (sheet.length === "rest") front.push(body.length + checkSize(sheet.check));
    const check = checkBytes(sheet.check, front, body);
    if (damage !== undefined && damage !== null) body = body.map((b, i) => b ^ (i === Math.floor(damage / 8) ? 128 >> damage % 8 : 0));
    return [...front, ...body, ...check];
  }
  function toBits(sheet, data) {
    const bits = [];
    for (const byte of data) {
      const eight = [0, 1, 2, 3, 4, 5, 6, 7].map(i => byte >> i & 1);
      if (sheet.order === "msb") eight.reverse();
      bits.push(...eight);
      if (sheet.parity !== "none") bits.push((sum(eight) + (sheet.parity === "odd")) % 2);
    }
    if (sheet.stuff === "none") return bits;
    const after = sheet.stuff.after, equal = sheet.stuff.of === "equal", out = [];
    let run = [];                                              // the bits in a row that count
    for (const b of bits) {
      if (run.length && run[run.length - 1] !== b) run = [];
      if (equal || b === 1) run.push(b);
      out.push(b);
      if (run.length === after) { out.push(1 - b); run = equal ? [1 - b] : []; }
    }
    return out;
  }
  function toSlots(sheet, bits) {                              // the level of every wire in every slot, in the order of the pins
    const { idle, code } = sheet, active = 1 - idle, level = b => b ? sheet.one : 1 - sheet.one;
    if (code === "clocked") {
      const c = sheet.clock.idle, data = bits.flatMap(b => [level(b), level(b)]);
      const clock = bits.flatMap(() => sheet.clock.edge === "late" ? [c, 1 - c] : [1 - c, c]);
      if (sheet.select === "none") return [data, clock];
      const { lead, trail } = sheet.select;
      return [[...times(lead, idle), ...data, ...times(trail, idle)], [...times(lead, c), ...clock, ...times(trail, c)],
        times(lead + data.length + trail, sheet.select.active)];
    }
    const line = sheet.start.flatMap((n, i) => times(n, i % 2 ? idle : active));
    let now = idle;
    if (code === "word") {
      const size = 8 + (sheet.parity !== "none");
      for (let i = 0; i < bits.length; i += size) line.push(active, ...bits.slice(i, i + size).map(level), ...times(sheet.stop, idle));
    } else if (code === "pairs") {
      for (let i = 0; i < bits.length; i += 2) line.push(...[0, 1, 2, 3].map(k => k === 2 * bits[i] + bits[i + 1] ? active : idle));
    } else for (const b of bits) {
      if (code === "level") line.push(level(b));
      else if (code === "toggle") line.push(now ^= b === sheet.on);
      else if (code === "halves") { const first = Number(sheet.one[b ? 0 : 1]); line.push(first, 1 - first); }
      else if (code === "edges") { line.push(now ^= 1); line.push(now ^= b === sheet.on); }
      else if (code === "pulse") { const [a, n] = b ? sheet.one : sheet.zero; line.push(...times(a, active), ...times(n, idle)); }
    }
    return [[...line, ...times(sheet.tail, active)]];
  }
  function instants(sheet, payload, damage) {                  // [[slot, [[pin, level], ...]], ...] and the length in slots
    const wires = toSlots(sheet, toBits(sheet, toBytes(sheet, payload, damage))), slots = wires[0].length, out = [], quiet = rest(sheet);
    const at = (w, slot) => slot < 0 || slot >= slots ? quiet[sheet.pins[w]] : wires[w][slot];
    for (let slot = 0; slot <= slots; slot++) {
      const moved = wires.flatMap((_, w) => at(w, slot) !== at(w, slot - 1) ? [[sheet.pins[w], at(w, slot)]] : []);
      if (moved.length) out.push([slot, moved]);
    }
    return { ideal: out, slots };
  }
  function message(sheet, payload, damage) {
    const { ideal, slots } = instants(sheet, payload, damage);
    return { changes: ideal.flatMap(([slot, moved]) => moved.map(([pin, level]) => [slot, pin, level])), slots };
  }
  function send(sheet, payload, t0_ns, random, jitter, damage) {
    const { ideal, slots } = instants(sheet, payload, damage), changes = [];
    for (const [slot, moved] of ideal) {
      const t = t0_ns + (slot + (-jitter + (jitter + jitter) * random())) * sheet.slot_ns;
      for (const [pin, level] of moved) changes.push([t, pin, level]);
    }
    return { changes, end: t0_ns + slots * sheet.slot_ns };
  }

  // --- reading ---
  function realChanges(changes, levels) {                      // in time order, without entries that leave the level as it is
    const now = [0, 1, 2, 3, 4, 5, 6, 7].map(pin => levels >> pin & 1), out = [];
    for (const [t, pin, level] of [...changes].sort((a, b) => a[0] - b[0])) if (now[pin] !== level) { now[pin] = level; out.push([t, pin, level]); }
    return out;
  }
  class Wire {                                                 // one wire as the receiver hears it: a level for every slot
    constructor(name, level, changes) {
      Object.assign(this, { name, before: level, levels: [], end: -1 });       // end: the slot in which the last change is
      for (const [slot, next] of changes) {
        if (slot === this.end) throw new Bad(`${name}: two changes in slot ${slot}`);
        this.levels.push(...times(slot - this.levels.length, level));
        level = next; this.end = slot;
      }
      this.after = level;
    }
    at(slot) { return slot < 0 ? this.before : slot < this.levels.length ? this.levels[slot] : this.after; }
    expect(slot, n, level, what) {
      for (let i = slot; i < slot + n; i++) if (this.at(i) !== level) throw new Bad(`${what}: the ${this.name} wire is ${1 - level} in slot ${i}`);
    }
  }
  function listen(sheet, changes, levels) {                    // the wires, slot by slot. The first change gives the time of all slots
    const pins = sheet.pins, quiet = rest(sheet), names = {};
    pins.forEach((pin, i) => { names[pin] = ["data", "clock", "select"][i]; });
    for (const pin of pins) if ((levels >> pin & 1) !== quiet[pin]) throw new Bad(`the ${names[pin]} wire is not at its idle level before the message`);
    const mine = realChanges(changes, levels).filter(c => c[1] in names);
    if (!mine.length) throw new Bad("no change of a wire");
    // A late clock alone comes in the second slot: the first bit had the idle level and did not show.
    const late = sheet.code === "clocked" && sheet.select === "none" && sheet.clock.edge === "late";
    const first = late && mine[0][1] === pins[1] ? 1 : 0, slot = t => first + round((t - mine[0][0]) / sheet.slot_ns);
    const wires = pins.map(pin => new Wire(names[pin], quiet[pin], mine.filter(c => c[1] === pin).map(([t, , level]) => [slot(t), level])));
    wires.forEach((w, i) => { if (w.after !== quiet[pins[i]]) throw new Bad(`the ${w.name} wire does not go back to its idle level`); });
    return wires;
  }
  function lineBits(sheet, w) {                                // a one-wire code. The silence tells the receiver which change was the last one
    const { idle, code, tail } = sheet, active = 1 - idle, bits = [];
    let pos = 0;
    sheet.start.forEach((n, i) => { w.expect(pos, n, i % 2 ? idle : active, `start, run ${i}`); pos += n; });
    const end = w.end - tail;                                  // the data end here; without a tail, with the last active slot
    if (end <= pos) throw new Bad("the message ends before its first bit");
    w.expect(end, tail, active, "tail");
    const here = () => `bit ${bits.length}`;
    if (code === "word") {
      const size = 8 + (sheet.parity !== "none");
      while (pos < end) {
        w.expect(pos, 1, active, `${here()}, first slot of a word`);
        for (let i = 0; i < size; i++) bits.push(Number(w.at(pos + 1 + i) === sheet.one));
        w.expect(pos + 1 + size, sheet.stop, idle, `${here()}, stop`);
        pos += 1 + size + sheet.stop;
      }
    } else if (code === "level") {
      for (let i = pos; i < end; i++) bits.push(Number(w.at(i) === sheet.one));
    } else if (code === "toggle") {
      for (let i = pos; i < end; i++) bits.push(w.at(i) !== w.at(i - 1) ? sheet.on : 1 - sheet.on);
    } else if (code === "halves" || code === "edges") {
      if ((end - pos) % 2) throw new Bad("the data end in the middle of a bit");
      for (let i = pos; i < end; i += 2) {
        const same = w.at(i) === w.at(i + 1);
        if (code === "halves") {
          if (same) throw new Bad(`${here()}: no change in the middle, slot ${i + 1}`);
          bits.push(Number(w.at(i) === Number(sheet.one[0])));
        } else {
          if (w.at(i) === w.at(i - 1)) throw new Bad(`${here()}: no change at the start, slot ${i}`);
          bits.push(same ? 1 - sheet.on : sheet.on);
        }
      }
    } else if (code === "pulse") {
      while (pos < end) {
        w.expect(pos, 1, active, `${here()}, start of a pulse`);
        let a = 0, n = 0;
        while (w.at(pos + a) === active) a++;
        while (pos + a + n < w.end && w.at(pos + a + n) === idle) n++;
        const last = pos + a === w.end;                        // the silence follows: only the active time tells the last bit
        const fits = [0, 1].filter(b => { const s = b ? sheet.one : sheet.zero; return s[0] === a && (last || s[1] === n); });
        if (fits.length !== 1 || last && tail) throw new Bad(`${here()}, slot ${pos}: ${a} active slots, then ${last ? "the silence" : n}, is no symbol`);
        bits.push(...fits);
        pos += a + n;
      }
    } else if (code === "pairs") {
      while (pos < end) {
        const on = [0, 1, 2, 3].filter(k => w.at(pos + k) === active);
        if (on.length !== 1) throw new Bad(`${here()}: ${on.length} of the 4 slots from slot ${pos} on are active`);
        bits.push(on[0] >> 1, on[0] & 1);
        pos += 4;
      }
      if (tail && pos !== end) throw new Bad("the tail does not come right after two bits");
    }
    return bits;
  }
  function clockedBits(sheet, data, clock, select) {
    const c = sheet.clock.idle, bits = [];
    let pos = 0;
    if (select) {
      pos = sheet.select.lead;
      data.expect(0, pos, sheet.idle, "before the first bit");
      clock.expect(0, pos, c, "before the first bit");
    }
    const halves = sheet.clock.edge === "late" ? [c, 1 - c] : [1 - c, c];
    while (clock.at(pos) !== c || clock.at(pos + 1) !== c) {
      if (clock.at(pos) !== halves[0] || clock.at(pos + 1) !== halves[1])
        throw new Bad(`bit ${bits.length}: the clock is ${clock.at(pos)}, ${clock.at(pos + 1)} in slots ${pos} and ${pos + 1}`);
      if (data.at(pos) !== data.at(pos + 1)) throw new Bad(`bit ${bits.length}: the data wire changes in the middle, slot ${pos + 1}`);
      bits.push(Number(data.at(pos) === sheet.one));
      pos += 2;
    }
    for (const w of [data, clock]) if (w.end > pos) throw new Bad(`the ${w.name} wire changes in slot ${w.end}, after the last bit`);
    if (select) {
      const trail = sheet.select.trail;
      select.expect(0, pos + trail, sheet.select.active, "select");
      if (select.end !== pos + trail) throw new Bad(`the select wire ends in slot ${select.end}, not ${trail} slots after the last bit`);
    }
    return bits;
  }
  function unstuff(sheet, bits) {
    if (sheet.stuff === "none") return bits;
    const after = sheet.stuff.after, equal = sheet.stuff.of === "equal", out = [];
    let run = 0, last = 1;
    bits.forEach((b, i) => {
      if (run === after) {                                     // this bit was put in
        if (b === last) throw new Bad(`bit ${i}: no stuffed bit after ${after} times ${last}`);
        [run, last] = equal ? [1, b] : [0, 1];
        return;
      }
      out.push(b);
      if (equal) [run, last] = [b === last ? run + 1 : 1, b];
      else run = b ? run + 1 : 0;
    });
    if (run === after) throw new Bad("no stuffed bit after the full run at the end");
    return out;
  }
  function bytesOf(sheet, bits) {
    const size = 8 + (sheet.parity !== "none"), data = [];
    if (bits.length % size) throw new Bad(`${bits.length} bits are no whole number of bytes`);
    for (let i = 0; i < bits.length; i += size) {
      const group = bits.slice(i, i + size);
      if (size === 9 && sum(group) % 2 !== Number(sheet.parity === "odd")) throw new Bad(`parity of byte ${i / size}`);
      data.push(sum(group.slice(0, 8).map((b, k) => b << (sheet.order === "lsb" ? k : 7 - k))));
    }
    return data;
  }
  function payloadOf(sheet, data) {
    const nHead = sheet.head.length, nCheck = checkSize(sheet.check), nLength = Number(sheet.length !== "none"), n = data.length - nHead - nLength - nCheck;
    const front = data.slice(0, nHead + nLength), body = data.slice(nHead + nLength, data.length - nCheck), check = data.slice(data.length - nCheck);
    if (!(n >= 1 && n <= 10)) throw new Bad(`${data.length} bytes leave no payload of 1 to 10 bytes`);
    if (front.slice(0, nHead).join() !== sheet.head.join()) throw new Bad(`head ${hex(front.slice(0, nHead))}`);
    if (nLength && front[nHead] !== body.length + (sheet.length === "rest" ? nCheck : 0)) throw new Bad(`length byte ${front[nHead]} with ${body.length} payload bytes`);
    if (check.join() !== checkBytes(sheet.check, front, body).join()) throw new Bad(`check ${hex(check)}`);
    return body.map(b => b ^ sheet.mask);
  }
  function read(sheet, changes, levels) {
    try {
      const wires = listen(sheet, changes, levels), bits = sheet.code === "clocked" ? clockedBits(sheet, ...wires) : lineBits(sheet, ...wires);
      return { payload: payloadOf(sheet, bytesOf(sheet, unstuff(sheet, bits))), why: "" };
    } catch (e) {
      if (e instanceof Bad) return { payload: null, why: e.message };
      throw e;
    }
  }

  // --- judging ---
  function judge(sheet, payload, changes, levels) {            // off: over the changes that have a partner in the ideal signal, wire by wire
    const why = [], got = read(sheet, changes, levels), pins = sheet.pins;
    if (got.payload === null) why.push(`not read: ${got.why}`);
    else if (got.payload.join() !== Array.from(payload).join()) why.push(`read as ${hex(got.payload)}`);
    let real = realChanges(changes, levels);
    for (const pin of [0, 1, 2, 3, 4, 5, 6, 7]) if (!pins.includes(pin) && real.some(c => c[1] === pin)) why.push(`P${pin} is no wire of the protocol and changes`);
    real = real.filter(c => pins.includes(c[1]));
    const ideal = message(sheet, payload).changes;
    let worst = 0, late = "";
    for (const pin of pins) {
      const places = ideal.filter(c => c[1] === pin), mine = real.filter(c => c[1] === pin);
      if (mine.length !== places.length) why.push(`P${pin}: ${mine.length} changes, not ${places.length}`);
      else if (mine.some((c, i) => c[2] !== places[i][2])) why.push(`P${pin}: the other levels`);
      for (let i = 0; i < Math.min(mine.length, places.length); i++) {
        const slot = places[i][0], off = (mine[i][0] - real[0][0]) / sheet.slot_ns - (slot - ideal[0][0]);
        if (Math.abs(off) > worst) {
          worst = Math.abs(off);
          late = `P${pin}: the change of slot ${slot} is ${fixed(worst, 3)} slots ${off > 0 ? "late" : "early"}`;
        }
      }
    }
    if (worst > 0.25 + 1e-9) why.push(late);
    return { ok: !why.length, why: why.join("; "), off: worst };
  }
  return { rest, message, send, read, judge };
})();
if (typeof module !== "undefined") module.exports = Device;
