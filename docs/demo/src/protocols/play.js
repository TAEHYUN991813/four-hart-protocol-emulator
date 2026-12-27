// 시험 하나의 기록을 풀어 입력만 칩 모형에 넣고 돌리며, 칩의 출력 24개를 기록과 견주는 부분 (쪽, 검사, 자료 만들기가 함께 씀)
"use strict";
// Time is counted in half clocks of the chip: 10 ns each. Half clock k begins with the k-th edge of the clock.
//
// A recording (recordings.js, made by make.js) has
//   end    its length
//   rst    the half clock in which the reset ends
//   host   the computer: its transfers on the chip's host pins (SCK, CS_N, MOSI); link: their speed
//   other  the device on the other side: what it does with the pins P0 to P7
//   chip   what the 24 outputs of the chip did in the simulation of the Verilog
//   read   what sigrok read from the pins of that simulation
// The first four are the inputs of a run. "chip" is only compared, "read" is only shown.
const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWX";
const unfold = s => s.replace(/\((\d+)\*([^)]+)\)/g, (_, n, part) => part.repeat(n));      // (3*abc) is abcabcabc

// Changes: the half clocks since the change before (base 36, small letters), then a capital letter for each bit
// that flips.
function changes(s) {                                          // [half clock, new value] for each change
  const out = [];
  let k = 0, v = 0;
  for (const [, wait, flips] of unfold(s).matchAll(/([0-9a-z]+)([A-X]+)/g)) {
    k += parseInt(wait, 36);
    for (const c of flips) v ^= 1 << LETTERS.indexOf(c);
    out.push([k, v]);
  }
  return out;
}

// Transfers: the half clocks since the transfer before, ":" and the bytes, or "=" for the same bytes again. "link" is
// a half bit of the computer's clock. Each "'" says that the first bit comes one half clock earlier.
function transfers(s, link) {                                  // the same as changes of ui_in: bit 0 SCK, bit 1 CS_N, bit 2 MOSI
  const out = [];
  let k = 0, ui = 2, bytes = [];
  const put = v => { if (v !== ui) { ui = v; out.push([k, v]); } };
  for (const [, wait, early, hex] of unfold(s).matchAll(/([0-9a-z]+)('*)(?::([0-9A-F]+)|=)/g)) {
    if (hex) bytes = hex.match(/../g).map(v => parseInt(v, 16));
    k += parseInt(wait, 36);
    put(ui & ~2); k += link - early.length;
    for (const b of bytes) for (let i = 7; i >= 0; i--) {
      put(b >> i & 1 ? 4 : 0); k += link;
      put(ui | 1); k += link;
      put(ui & ~1); k += link;
    }
    put(ui | 2); k += link;
  }
  return out;
}

// The words of the program that the computer loads, and the same recording with the lowest bit of one word flipped.
const program = rec => [...unfold(rec.host).matchAll(/:10..([0-9A-F]+)/g)].map(m => m[1]).join("").match(/..../g);
function spoil(rec, word) {
  const host = unfold(rec.host), at = host.search(/:10/) + 5 + 4 * word + 3, digit = (parseInt(host[at], 16) ^ 1).toString(16).toUpperCase();
  return { ...rec, host: host.slice(0, at) + digit + host.slice(at + 1) };
}

const outputs = chip => chip.uio_out() | chip.uio_oe() << 8 | chip.uo_out() << 16;      // the order of the letters A to X

// The pins, from the outputs of the chip and from what the other side does: 8 bits of levels, 8 bits "driven by the
// chip", 8 bits "driven by the other side". A pin that nobody drives is held high.
const levels = (out, dev) => { const mine = out >> 8 & 255, theirs = dev >> 8 & ~mine; return out & mine | dev & theirs | ~(mine | theirs) & 255 | mine << 8 | theirs << 16; };

// One run. Only inputs go into the chip. run.diff gets the first half clock in which an output is not as recorded, and
// the bits. run.tape gets the pins, [half clock, levels] for each change. The chip takes an input at the end of a half
// clock, and the recording has it from the beginning of that half clock on; the tape has it from the end on.
function* play(chip, rec, run) {
  const ui = transfers(rec.host, rec.link), other = changes(rec.other), want = changes(rec.chip);
  let i = 0, j = 0, n = 0, host = 2, dev = 0, bus = 255, seen = -1, now = 0, due = 0;
  Object.assign(run, { k: 0, tape: [], diff: null, made: 0, recorded: want.length });
  chip.settle(host, bus, 0);
  for (let k = 1; k <= rec.end; k++) {
    if (k & 1) chip.rise(); else chip.fall();
    if (i < ui.length && ui[i][0] === k) host = ui[i++][1];
    const before = dev;
    if (j < other.length && other[j][0] === k) dev = other[j++][1];
    chip.settle(host, bus, k >= rec.rst ? 1 : 0);
    const out = outputs(chip), wires = levels(out, dev) & 255, tape = levels(out, before);
    if (wires !== bus) { bus = wires; chip.settle(host, bus, k >= rec.rst ? 1 : 0); }
    if (out !== now) { now = out; run.made++; }
    if (n < want.length && want[n][0] === k) due = want[n++][1];
    if (out !== due && !run.diff) run.diff = { k, bits: out ^ due };
    if (tape !== seen) { seen = tape; run.tape.push([k, tape]); }
    run.k = k;
    if (!(k & 255)) yield;
  }
}
