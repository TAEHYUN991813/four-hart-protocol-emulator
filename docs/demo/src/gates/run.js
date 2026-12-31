// 배치를 돌리는 시연의 한 번 실행: 게이트 모형과 원본 모형에 같은 입력을 주며 견주고, 프로그램을 싣고, 상대가 읽은 것을 판정함 (쪽과 시험이 함께 씀)
"use strict";
// The programs are those of docs/demo/src/program/programs.js, the wires and the devices those of its bench.js.
// span: the time that the drawing of the wires begins with, in ns; view: it shows only so much of it at once.
// breaks: cells to try, what each one does, and what the other side then reads.
// still: a run ends this many clocks after the last change of a wire. A broken chip may never be still: most ends it.
const COLORS = [[255, 0, 0], [255, 96, 0], [255, 220, 0], [0, 200, 0], [0, 160, 200], [0, 60, 255], [120, 0, 255], [255, 0, 120]];
const CASES = {
  uart: { send: [..."Hello"].map(c => c.charCodeAt(0)), pins: [0, 1], still: 3000, most: 45000, span: 142000, breaks: [
    { cell: "_47413_", value: 0, label: "One bit of the letter e", note: "The letters wait in a queue of four places. This cell keeps bit 2 of the second place, so of the 2nd letter, the 6th and so on.", read: "Hallo" },
    { cell: "clkbuf_0_clk", value: 0, label: "One buffer of the clock tree", note: "All five memories get their clock through it. Without it no program can be stored or read.", read: "" }] },
  i2c: { send: [0x90, 1, 0, 0x91, 2], pins: [0, 1], still: 3000, most: 60000, span: 142000, breaks: [
    { cell: "_47198_", value: 1, label: "One bit of the temperature", note: "It keeps bit 3 of the first byte of the temperature until the computer takes it.", read: "31.5 \u00b0C" },
    { cell: "_45187_", value: 0, label: "The switch of the data wire", note: "At 1 the chip pulls P1, the data wire, low. At 0 it lets go.", read: "EE EE: nobody answers" }] },
  spi: { send: [4, 0x9F, 0, 0, 0], pins: [0, 1, 2, 3], still: 3000, most: 30000, span: 45000, breaks: [
    { cell: "_47411_", value: 0, label: "One bit of the question", note: "It keeps the lowest bit of the command 9F, which asks the flash for its name.", read: "FF FF FF FF" },
    { cell: "_47191_", value: 0, label: "One bit of the answer", note: "It keeps bit 4 of the last byte until the computer takes it.", read: "FF EF 40 08" }] },
  leds: { send: [24, ...COLORS.flatMap(([r, g, b]) => [g, r, b])], pins: [0], still: 17000, most: 100000, span: 365000, view: 31500, breaks: [
    { cell: "_47402_", value: 1, label: "One bit of the colors", note: "While the bytes wait for the program, it keeps the highest bit of every fourth one.", read: "5 of 8 colors are right" },
    { cell: "_47423_", value: 0, label: "One bit of the count", note: "It keeps bit 4 of the first byte, which says how many bytes follow: 24 becomes 8.", read: "2 of 8 colors are right" }] },
};

// One run from power-up. hold: null, or [number of a cell, 0 or 1]. The loop of the caller decides how fast it goes:
// for (const _ of run.work()) stops after every clock when run.bench.every is 1, after 64 clocks when it is 127.
function makeRun(tables, id, hold) {
  const prog = PROGRAMS.find(p => p.id === id), kase = CASES[id], gates = makeGates(tables), source = makeChip();
  const run = { id, prog, kase, gates, half: 0, same: 0, first: 0, phase: "load", words: 0 };
  if (hold) gates.hold(...hold);
  const outs = c => c.uo_out() << 16 | c.uio_out() << 8 | c.uio_oe();
  function look() {                                           // the end of a half clock: are the 24 outputs the same?
    run.half++;
    if (outs(gates) === outs(source)) run.same++; else if (!run.first) run.first = run.half;
  }
  const b = run.bench = makeBench({                           // the bench sees only the gates; the source gets the same inputs
    rise() { look(); gates.rise(); source.rise(); },
    fall() { look(); gates.fall(); source.fall(); },
    settle(ui, uio, rst) { gates.settle(ui, uio, rst); source.settle(ui, uio, rst); },
    uo_out: gates.uo_out, uio_out: gates.uio_out, uio_oe: gates.uio_oe,
  });
  run.work = function* () {
    const a = assemble(prog.text);
    run.words = a.words.length;
    yield* b.load(a.words, a.labels.hart1);
    run.phase = "run";
    b.device = DEVICES[prog.device](b, { ...prog.set });
    b.send = kase.send.slice();
    const wait = Math.max(kase.still, 9000);                  // while bytes wait for the chip, a little longer
    let quiet = b.clocks, n = b.trace.length;
    while (b.clocks - quiet < (b.send.length ? wait : kase.still) && b.clocks < kase.most) {
      yield* b.serve();
      if (b.trace.length !== n) { n = b.trace.length; quiet = b.clocks; }
    }
    run.phase = "done";
  };
  return run;
}

// What the other side read, in words: [what it read, what it should read, is it right]. The UART has a fourth entry:
// what the computer got back, the word in capitals that the terminal sends in return.
function verdict(run) {
  const { device: d, got } = run.bench, hex = v => v.toString(16).padStart(2, "0").toUpperCase();
  const list = got.slice(0, 8).map(hex).join(" ") + (got.length > 8 ? ` \u2026 (${got.length} bytes)` : "");
  if (run.id === "uart") {
    const some = v => asText(v.slice(0, 12)) + (v.length > 12 ? ` \u2026 (${v.length} bytes)` : ""), back = some(got);
    const lost = d && d.wrong ? `${d.wrong} byte${d.wrong > 1 ? "s" : ""} without a stop bit` : "", read = [d ? some(d.bytes) : "", lost].filter(Boolean).join(", ");
    return [read, "Hello", read === "Hello" && back === "HELLO", back];
  }
  if (run.id === "spi") return [list, "FF EF 40 18", list === "FF EF 40 18"];
  if (run.id === "i2c") {
    const raw = got[2] << 8 | got[3], v = (raw > 32767 ? raw - 65536 : raw) / 256;
    return [got.length === 4 && got[0] === 0xA0 && got[1] === 0xA0 ? +v.toFixed(3) + " \u00b0C" : got.includes(0xEE) ? list + ": nobody answers" : list, "23.5 \u00b0C", list === "A0 A0 17 80"];
  }
  const c = d ? d.colors : [], right = c.filter((x, i) => x && "" + x === "" + COLORS[i]).length;
  return [`${right} of 8 colors are right`, "8 of 8 colors are right", right === 8];
}
if (typeof module !== "undefined") module.exports = { CASES, COLORS, makeRun, verdict };
