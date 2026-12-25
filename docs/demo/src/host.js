// 브라우저 시연의 칩 바깥: clock, 핀, 프로그램을 싣는 SPI, 그리고 비트 길이와 읽는 순간을 숨긴 호스트
"use strict";
// The world outside the chip: its 50 MHz clock, its pins, the loader and the host with the two secrets.
// Time is in ns. The chip is stepped edge by edge; a host edge between two chip edges is seen by the later one.
function makeBoard(chip) {
  const MOSI = 0, MISO = 1, SCK = 2, CS = 3, SPI_HALF = 5;
  let half = 0, ui = 2, out = 0, oe = 0, rst = 0, bus = 255;
  const b = { clocks: 0 };
  const wires = () => { const o = chip.uio_out(), e = chip.uio_oe(); return (o & e) | (out & oe & ~e & 255) | (~e & ~oe & 255); };
  function settle() {
    chip.settle(ui, bus, rst);
    const w = wires();
    if (w !== bus) { bus = w; chip.settle(ui, bus, rst); }   // the chip's outputs do not depend on its inputs in the same clock
  }
  function step() {                                           // one edge of the chip's clock
    bus = wires(); settle();
    if (half & 1) chip.fall(); else { chip.rise(); b.clocks++; }
    half++; settle();
  }
  const drive = (pin, v) => { oe |= 1 << pin; out = v ? out | 1 << pin : out & ~(1 << pin); };
  b.now = () => half * 10;
  b.miso = () => bus >> MISO & 1;
  function* wait(ns) { const end = half * 10 + ns; while (half * 10 < end) { step(); if (!(half & 255)) yield; } }
  // the chip's own loader port (ui_in: SCK, CS_N, MOSI)
  function* xfer(bytes) {
    const w = () => wait(SPI_HALF * 20);
    ui &= ~2; yield* w();
    for (const v of bytes) for (let k = 7; k >= 0; k--) {
      ui = ui & ~4 | (v >> k & 1) << 2; yield* w();
      ui |= 1; yield* w();
      ui &= ~1; yield* w();
    }
    ui |= 2; yield* w();
  }
  b.start = function* (words) {
    for (let i = 0; i < 10; i++) step();
    rst = 1;
    for (let i = 0; i < 10; i++) step();
    drive(CS, 1); drive(SCK, 0); drive(MOSI, 0);
    yield* xfer([1, 0]);
    yield* xfer([16, 0].concat(...words.map(w => [w >> 8, w & 255])));
    yield* xfer([2, 0]); yield* xfer([1, 4]); yield* xfer([1, 1]);
    yield* wait(2000);
  };
  // SPI mode 0: the clock falls, rises half a bit later, and the reply is read READ ns after the fall
  b.transfer = function* (bytes, host) {
    const bits = [].concat(...bytes.map(v => [7, 6, 5, 4, 3, 2, 1, 0].map(k => v >> k & 1))), got = [], ev = [], seen = [];
    bits.forEach((v, i) => {
      const t = i * host.bit;
      ev.push([t + host.bit / 2, 1, "rise", i], [t + host.read, 0, "read", i], [t + host.bit, 2, "fall", i]);
      if (i) ev.push([t + 45, 3, "mosi", i]);
    });
    ev.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
    drive(MOSI, bits[0]); drive(CS, 0);
    yield* wait(3000);
    const t0 = half * 10 + (host.phase || 0);
    let level = b.miso();
    const watch = () => { const v = b.miso(); if (v !== level) { level = v; seen.push([half * 10 - 10 - t0, v]); } };
    for (const [t, , what, i] of ev) {
      while (half * 10 < t0 + t) { step(); watch(); if (!(half & 255)) yield; }   // edges before the event
      if (what === "read") got[i] = b.miso();
      else if (what === "mosi") drive(MOSI, bits[i]);
      else drive(SCK, what === "rise" ? 1 : 0);
    }
    yield* wait(1500);
    drive(CS, 1);
    b.last = { bits: got.slice(), seen, first: 0 };
    return bytes.map((_, k) => parseInt(got.slice(8 * k, 8 * k + 8).join(""), 2));
  };
  b.wait = wait;
  return b;
}
const DATA = [0xA5, 0x5A, 0xC3, 0x3C];                         // the four bytes that the program sends and expects back
const DELAY = [0.97, -0.77];                                  // clocks: two fixed delays of the simulation, the mean of 24 other settings
// The search as the program of the chip runs it. show(round, reply) is called after every round.
function* search(board, host, show) {
  const T = (b) => board.transfer(b, host);
  yield* board.wait(600000);                                  // CS high this long: the program starts a new search
  yield* T([0x80, 0, 0, 0, 0]);                               // the chip learns the host's clock
  yield* board.wait(20000);
  for (let k = 0; k < 48; k++) {
    const got = (yield* T([0x80, 0, 0, 0, 0])).slice(1);
    const reply = board.last;
    yield* board.wait(8000);
    yield* T([0, ...got]);                                    // the host writes back what it read
    yield* board.wait(8000);
    if (show) show(k, got.every((v, i) => v === DATA[i]), reply);
  }
  const r = yield* T([0x80, 0, 0, 0, 0, 0, 0, 0, 0, 0]);      // six bytes of the map, the first step, the last step, the middle
  const s8 = v => v > 127 ? v - 256 : v, first = s8(r[7]), last = s8(r[8]);
  const a = (first - DELAY[0]) * 20, b = (last - DELAY[1]) * 20;
  return { map: r.slice(1, 7), first, last, bit: b - a, read: b };
}
if (typeof module !== "undefined") module.exports = { makeBoard, search, DATA, DELAY };
