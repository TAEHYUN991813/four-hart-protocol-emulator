// 프로그램 시연의 칩 바깥: clock, 배선 기록, 프로그램을 싣고 바이트를 주고받는 컴퓨터, 그리고 상대 장치 넷
"use strict";
// Everything outside the chip. Time is in ns; one clock is 20 ns. A pin that nobody drives is held high by a
// resistor, and a 0 wins over a 1. The chip model is called only with its pins: chip.settle(ui_in, uio_in, rst_n).
function makeBench(chip) {
  const LINK = 5;                                             // clocks per half bit of the computer's SPI link
  let half = 0, ui = 2, rst = 0, bus = 255, out = 0, oe = 0, seen = -1;
  const b = { clocks: 0, every: 127, trace: [], device: null, send: [], got: [], late: [false, false] };
  const wires = () => (chip.uio_out() | ~chip.uio_oe()) & (out | ~oe) & 255;
  function settle() {
    chip.settle(ui, bus, rst);
    const w = wires();
    if (w !== bus) { bus = w; chip.settle(ui, bus, rst); }
  }
  function step() {                                           // one edge of the chip's clock
    bus = wires(); settle();
    if (half & 1) chip.fall(); else { chip.rise(); b.clocks++; }
    half++; settle();
    const t = half * 10, now = bus | chip.uio_oe() << 8 | oe << 16;
    if (now !== seen) {
      const was = seen & 255; seen = now;
      b.trace.push([t, bus, chip.uio_oe(), oe]);
      if (b.device && was !== bus) b.device.edge(t, bus, was);
    }
    if (b.device && t >= b.device.next) b.device.tick(t);
  }
  b.now = () => half * 10;
  b.drive = (pin, v) => {                                     // what the other side does with a pin: 0, 1 or null (let go)
    if (v === null) oe &= ~(1 << pin); else { oe |= 1 << pin; out = v ? out | 1 << pin : out & ~(1 << pin); }
  };
  b.run = function* (n) { for (let i = 0; i < 2 * n; i++) { step(); if (!(half & b.every)) yield; } };      // every: 127 stops after 64 clocks, 1 after each clock
  function* link(bytes) {                                     // one transfer on the chip's host pins (ui_in: SCK, CS_N, MOSI; uo_out: MISO)
    const got = [];
    ui &= ~2; yield* b.run(LINK);
    for (const v of bytes) {
      let r = 0;
      for (let k = 7; k >= 0; k--) {
        ui = ui & ~4 | (v >> k & 1) << 2; yield* b.run(LINK);
        r = r << 1 | chip.uo_out() & 1; ui |= 1; yield* b.run(LINK);
        ui &= ~1;
      }
      got.push(r);
    }
    yield* b.run(LINK); ui |= 2; yield* b.run(LINK);
    return got;
  }
  b.load = function* (words, hart1) {                         // reset, program, start: hart 1 runs only when the program has the label hart1
    b.device = null; out = oe = 0; b.send = []; b.got = []; b.late = [false, false];
    rst = 0; yield* b.run(5); rst = 1; yield* b.run(5);
    yield* link([0x01, 0]);
    yield* link([0x10, 0].concat(...words.map(w => [w >> 8, w & 255])));
    if (hart1) yield* link([0x02, hart1 >> 8, hart1 & 255]);
    yield* link([0x01, 4]);
    b.trace = [[half * 10, bus, chip.uio_oe(), oe]]; b.t0 = half * 10;
    yield* link([0x01, hart1 ? 3 : 1]);
  };
  b.serve = function* () {                                    // the computer: takes a byte that is waiting, gives bytes while the queue has room
    if (chip.uo_out() & 2) b.got.push((yield* link([0x21, 0]))[1]);
    else if (b.send.length) {
      const room = 4 - ((yield* link([0x03, 0, 0, 0, 0]))[4] >> 4 & 7);
      if (room > 0) yield* link([0x20, ...b.send.splice(0, room)]); else yield* b.run(40);
    } else yield* b.run(40);
  };
  b.status = function* () { const s = (yield* link([0x03, 0, 0, 0, 0]))[4]; b.late = [!!(s & 8), !!(s & 128)]; };
  return b;
}

// Bytes as text: a character as it is, any other byte as its number: "Hal 0xEF o"
function asText(bytes) {
  let s = "", number = false;
  for (const v of bytes) {
    const char = v > 31 && v < 127;
    if (s && (number || !char)) s += " ";
    s += char ? String.fromCharCode(v) : "0x" + v.toString(16).padStart(2, "0").toUpperCase();
    number = !char;
  }
  return s;
}

// The text that a terminal at bit ns per bit reads from wires that were recorded before
function reads(trace, bit) {
  const b = { trace: [trace[0]], drive() {} }, d = DEVICES.terminal(b, { bit });
  for (let i = 1; i < trace.length; i++) {
    while (d.next < trace[i][0]) d.tick(d.next);
    b.trace = [trace[i]];
    if (trace[i][1] !== trace[i - 1][1]) d.edge(trace[i][0], trace[i][1], trace[i - 1][1]);
  }
  while (d.next < Infinity) d.tick(d.next);
  return d.text;
}

// The time per bit, in ns, at which a terminal reads this text from the wires: the middle of all that do, to two digits. 0: none does
function speedOf(trace, text) {
  const fit = Array.from({ length: 300 }, (_, i) => 200 * 1.02 ** i).filter(bit => reads(trace, bit) === text);
  return fit.length && +Math.sqrt(fit[0] * fit[fit.length - 1]).toPrecision(2);
}

// ---- the other side ----  edge(t, now, was): the wires changed; tick(t): the time in .next has come; marks: what the device read, for the drawing
const DEVICES = {
  terminal(b, set) {                                          // UART, 8N1: reads P0, answers every character in capitals on P1
    const d = { next: Infinity, bytes: [], text: "", marks: [], wrong: 0 }, T = set.bit;
    let rx = null, tx = null, rxAt = Infinity, txAt = Infinity, line = [];
    const plan = () => { d.next = Math.min(rxAt, txAt); };
    d.edge = (t, now, was) => { if (!rx && was & 1 && !(now & 1)) { rx = { t0: t, k: 0, v: 0 }; rxAt = t + T / 2; plan(); } };
    d.tick = t => {
      if (t >= rxAt) {
        const v = b.trace[b.trace.length - 1][1] & 1, k = rx.k++;
        rxAt += T;
        if (k && k < 9) rx.v |= v << k - 1;
        if (k === 9 || !k && v) {
          if (k) {
            d.marks.push([0, rx.t0, rx.t0 + 10 * T, v ? asText([rx.v]) : "no stop bit", v]);
            if (v) { d.bytes.push(rx.v); d.text = asText(d.bytes); line.push(rx.v > 96 && rx.v < 123 ? rx.v - 32 : rx.v); } else d.wrong++;
          }
          rx = null; rxAt = Infinity;
          if (!tx && line.length) txAt = t + T / 2;
        }
      }
      if (t >= txAt) {
        if (!tx) { const v = line.shift(); tx = { k: 0, v, bits: v << 1 | 512 }; d.marks.push([1, t, t + 10 * T, asText([v]), 1]); }
        if (tx.k < 10) { b.drive(1, tx.bits >> tx.k++ & 1); txAt += T; } else { tx = null; b.drive(1, null); txAt = line.length ? t + T / 2 : Infinity; }
      }
      plan();
    };
    return d;
  },
  leds(b, set) {                                              // WS2812B strip on P0: the length of a high pulse is the bit
    const d = { next: Infinity, colors: new Array(set.count).fill(null), marks: [], odd: 0 };
    let rise = 0, start = 0, bits = [];
    d.edge = (t, now, was) => {
      if (now & 1 && !(was & 1)) { rise = t; if (!(bits.length % 8)) start = t; d.next = Infinity; }
      if (!(now & 1) && was & 1 && rise) {
        const w = t - rise, v = w >= 220 && w <= 380 ? 0 : w >= 580 && w <= 1000 ? 1 : null;
        if (v === null && !d.odd) d.odd = w;
        bits.push(v);
        if (!(bits.length % 8)) { const by = bits.slice(-8), ok = !by.includes(null); d.marks.push([0, start, t, ok ? parseInt(by.join(""), 2).toString(16).padStart(2, "0").toUpperCase() : "?", ok]); }
        d.next = t + 280000;                                  // low for 280 us: the LEDs take what they got
      }
    };
    d.tick = () => {
      d.next = Infinity;
      for (let i = 0; i < set.count; i++) {
        const by = [0, 8, 16].map(o => bits.slice(24 * i + o, 24 * i + o + 8));
        d.colors[i] = by.every(x => x.length === 8 && !x.includes(null)) ? [1, 0, 2].map(k => parseInt(by[k].join(""), 2)) : null;
      }
      bits = [];
    };
    return d;
  },
  flash(b) {                                                  // SPI flash, mode 0: P0 clock, P1 to it, P2 from it, P3 chip select
    const d = { next: Infinity, marks: [], asked: null }, ID = 0xEF4018;
    let n = 0, v = 0, t0 = 0, out = 0;
    d.edge = (t, now, was) => {
      const up = now & ~was, down = was & ~now;
      if (down & 8) { n = v = out = 0; d.asked = null; }
      if (up & 8) b.drive(2, null);
      if (now & 8) return;
      if (up & 1) {
        if (!(n % 8)) { t0 = t; v = 0; out = 0; }
        v = v << 1 | now >> 1 & 1; out = out << 1 | now >> 2 & 1;
        if (!(++n % 8)) { d.marks.push([1, t0, t, v.toString(16).padStart(2, "0").toUpperCase(), 1], [2, t0, t, out.toString(16).padStart(2, "0").toUpperCase(), 1]); if (n === 8) d.asked = v; }
      }
      if (down & 1 && d.asked === 0x9F) b.drive(2, n - 8 < 24 ? ID >> 23 - (n - 8) & 1 : null);
    };
    d.tick = () => {};
    return d;
  },
  sensor(b, set) {                                            // I2C temperature sensor at address 48 hex: P0 clock, P1 data
    const d = { next: Infinity, marks: [], asked: false }, raw = Math.round(set.temp * 16) << 4 & 0xFFFF;
    let on = false, n = 0, v = 0, first = true, read = false, byte = 0, k = 0, t0 = 0;
    d.edge = (t, now, was) => {
      const scl = now & 1, sda = now >> 1 & 1;
      if (scl && was & 1 && (now ^ was) & 2) {                // the data line moves while the clock is high: START or STOP
        on = !sda; n = v = k = 0; first = true; read = false; b.drive(1, null); return;
      }
      if (!on || !((now ^ was) & 1)) return;
      if (scl) {
        if (!n) { t0 = t; v = 0; }
        if (n < 8) v = v << 1 | sda; else if (read && !first && sda) on = false;      // the reader does not want more
        n++;
        return;
      }
      if (n === 8) {
        const hex = v.toString(16).padStart(2, "0").toUpperCase();
        d.marks.push([1, t0, t, first ? `${(v >> 1).toString(16)} ${v & 1 ? "read" : "write"}` : hex, 1]);
        if (first) { if (v >> 1 === 0x48) { d.asked = true; read = !!(v & 1); b.drive(1, 0); } else on = false; }
        else b.drive(1, read ? null : 0);
      } else if (n === 9) {
        n = 0; first = false;
        if (read) { byte = k++ ? raw & 255 : raw >> 8; b.drive(1, byte >> 7 ? null : 0); } else b.drive(1, null);
      } else if (n && read && !first) b.drive(1, byte >> 7 - n & 1 ? null : 0);
    };
    d.tick = () => {};
    return d;
  },
};
if (typeof module !== "undefined") module.exports = { makeBench, DEVICES, asText, speedOf };
