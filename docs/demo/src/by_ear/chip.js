// 브라우저 속 칩 하나를 호스트 SPI 명령만으로 다루는 도구: 프로그램 싣기, 바이트 주고받기, 핀 변화 기록 꺼내기 (examples/by_ear/chip.py 와 bench/ 를 옮김)
// SPDX-License-Identifier: Apache-2.0
"use strict";
// The chip as a host computer sees it: examples/by_ear/chip.py with the wires of examples/by_ear/bench, in JavaScript.
// Everything goes through the host link and the eight pins. The model is called only with its pins, model.settle(ui_in,
// uio_in, rst_n), and nothing here looks inside it. Times are in ns; one clock is 20 ns.
function makeEar(model, assemble) {
  const EDGE = 10, LINK = 4;                                  // ns from edge to edge; clocks per half bit of the link: 6.25 MHz, the fastest that docs/info.md allows
  let now = 0, next = 0, up = false, ui = 2, rst = 0, oe = 0, out = 0, bus = 255, seen = -1, has = 0;
  const coming = [];                                          // changes that the device will make: [t, pin, level], in time order
  const c = { clocks: 0, log: [], tick: null };               // log: [t, levels of P7..P0, pins that the chip drives]; tick(c): called every 1,024 clocks
  // a pin that the chip drives has its level, else that of the device, else a resistor holds it high
  const wires = () => { const drive = model.uio_oe(); return (drive & model.uio_out() | ~drive & (out | ~oe)) & 255; };
  function settle() {
    model.settle(ui, bus, rst);
    const w = wires();
    if (w !== bus) { bus = w; model.settle(ui, bus, rst); }
    const all = bus | model.uio_oe() << 8;
    if (all !== seen) { seen = all; c.log.push([now, bus, all >> 8]); }
  }
  function device(t) {                                        // the changes of the device before the time t
    while (coming.length && coming[0][0] < t) {
      now = coming[0][0];
      while (coming.length && coming[0][0] === now) {         // changes at one instant are one change
        const [, pin, level] = coming.shift(), bit = 1 << pin;
        if (level === null) oe &= ~bit; else { oe |= bit; out = level ? out | bit : out & ~bit; }
      }
      settle();
    }
  }
  function edge() {
    if (coming.length) device(next);
    now = next; next += EDGE; up = !up;
    if (up) { model.rise(); if (!(++c.clocks & 1023) && c.tick) c.tick(c); } else model.fall();
    settle();
  }
  const clocks = n => { for (n *= 2; n > 0; n--) edge(); };

  // time and wires
  c.now = () => now;
  c.until = t => { while (next <= t) edge(); device(t + 1e-6); if (t > now) now = t; };
  c.wait = ns => c.until(now + ns);
  c.device = changes => {                                     // the device on the wires will make these changes: [[t, pin, level]], level 0, 1 or null (lets go)
    for (const [t, pin, level] of changes) coming.push([Math.max(t, now), pin, level]);
    coming.sort((a, b) => a[0] - b[0]);
  };
  c.levels = () => bus;

  // host link: one transaction, mode 0; returns the bytes that came back
  c.x = (...data) => {
    ui &= ~2; settle(); clocks(LINK);
    const got = data.map(b => {
      let v = 0;
      for (let k = 7; k >= 0; k--) {
        ui = ui & ~4 | (b >> k & 1) << 2; settle(); clocks(LINK);
        v = v << 1 | model.uo_out() & 1;
        ui |= 1; settle(); clocks(LINK);
        ui &= ~1; settle();
      }
      return v;
    });
    clocks(LINK); ui |= 2; settle(); clocks(LINK);
    return got;
  };
  // stops all harts, loads a program into each core, soft reset, runs the harts of the mask that the programs have; returns the words of the two programs
  c.load = (core0 = "halt\n", core1 = "halt\n", harts = 15) => {
    let run = 0;
    c.x(0x01, 0);
    const sizes = [[core0, 0x10, 0x02, "hart1", 0], [core1, 0x14, 0x04, "hart3", 2]].map(([text, prog, start, label, first]) => {
      const { words, labels } = assemble(text), at = labels[label];
      c.x(prog, 0, ...words.flatMap(w => [w >> 8, w & 255]));
      run |= 1 << first;
      if (at !== undefined) { c.x(start, at >> 8, at & 255); run |= 2 << first; }
      return words.length;
    });
    has = run;
    c.run(harts);
    return sizes;
  };
  c.run = (harts = 15) => {                                   // soft reset (every pin let go, the queues empty, the programs stay), then runs these harts from their start
    const run = has & harts;
    c.x(0x01, 4);
    c.x(0x01, run & 3 | run >> 2 << 3);
  };
  c.queues = (core = 0) => {                                  // [bytes waiting for the core, bytes waiting for the host]; a queue holds 4
    const s = c.x(core ? 0x05 : 0x03, 0, 0, 0, 0)[4];
    return [s >> 4 & 7, s & 7];
  };
  c.send = (data, core = 0, patience = 1e6) => {              // bytes for a core, never more than its queue has room for
    data = [...data];
    for (let t0 = now; data.length;) {
      const room = 4 - c.queues(core)[0];
      if (room) { c.x(core ? 0x22 : 0x20, ...data.splice(0, room)); t0 = now; }
      else if (now - t0 > patience) throw new Error(`core ${core} takes no bytes`);
    }
  };
  c.get = (n, core = 0, patience = 1e6) => {                  // n bytes from a core; fewer if none comes for that long
    const got = [];
    for (let t0 = now; got.length < n && now - t0 < patience;) {
      const k = Math.min(c.queues(core)[1], n - got.length);
      if (k) { got.push(...c.x(core ? 0x23 : 0x21, ...Array(k).fill(0)).slice(1)); t0 = now; } else c.wait(1000);
    }
    return got;
  };

  // capture
  c.listen = prescale => {                                    // arms the capture on all eight pins, one tick = 2**prescale clocks, and waits until it knows the levels at rest
    c.x(0x30, 0xFF, 0x30 | prescale);                         // deep, 64 entries kept from before the first change
    c.x(0x31);
    c.wait(300 * 20 * 2 ** prescale);
  };
  c.heard = prescale => {                                     // stops the capture and reads what it kept: the record of examples/by_ear/chip.py
    c.x(0x33);
    const s = c.x(0x03, ...Array(11).fill(0)), n = (s[8] & 3) << 8 | s[9];
    const d = c.x(0x32, 0x80, 0, ...Array(2 * n).fill(0)).slice(3);
    return { entries: Array.from({ length: n }, (_, i) => [d[2 * i], d[2 * i + 1]]), trigger: s[8] & 0x80 ? (s[10] & 1) << 8 | s[11] : null, prescale, full: n >= 512 };
  };

  settle(); clocks(5); rst = 1; settle(); clocks(130);        // reset, then the 130 clocks of docs/info.md
  return c;
}
