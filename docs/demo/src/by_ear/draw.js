// examples/by_ear/draw.py 를 옮긴 추첨: 글자 하나에서 정해진 프로토콜들을 뽑거나(pilot) 아무 규칙 하나를 뽑으며(sheet), test_port.js 가 원본과 견줌
// SPDX-License-Identifier: Apache-2.0
"use strict";
// The draw of examples/by_ear/draw.py in JavaScript. In a page this script makes the constant Draw, in Node it is a module.
//   Draw.pilot(text, n)   the list of protocols of "draw.py pilot --seed text -n n": {id, shape, sheet, jitter, gap, lesson,
//                         speak, understand, damaged, wave_seed}, the payloads in hex
//   Draw.sheet(random)    one sheet; random() gives a number from 0 to below 1, for example Math.random
const Draw = (() => {
  const SHAPES = ["word", "level", "toggle", "halves", "edges", "pulse", "pairs", "clock2", "clock3"];

  // SHA-256 of a list of bytes, as eight 32-bit numbers (the one of the browser answers only later, and not in a page from a file)
  const K = ("428a2f98 71374491 b5c0fbcf e9b5dba5 3956c25b 59f111f1 923f82a4 ab1c5ed5 d807aa98 12835b01 243185be 550c7dc3 72be5d74 80deb1fe 9bdc06a7 c19bf174 " +
    "e49b69c1 efbe4786 0fc19dc6 240ca1cc 2de92c6f 4a7484aa 5cb0a9dc 76f988da 983e5152 a831c66d b00327c8 bf597fc7 c6e00bf3 d5a79147 06ca6351 14292967 " +
    "27b70a85 2e1b2138 4d2c6dfc 53380d13 650a7354 766a0abb 81c2c92e 92722c85 a2bfe8a1 a81a664b c24b8b70 c76c51a3 d192e819 d6990624 f40e3585 106aa070 " +
    "19a4c116 1e376c08 2748774c 34b0bcb5 391c0cb3 4ed8aa4a 5b9cca4f 682e6ff3 748f82ee 78a5636f 84c87814 8cc70208 90befffa a4506ceb bef9a3f7 c67178f2").split(" ").map(x => parseInt(x, 16));
  const turn = (x, n) => x >>> n | x << 32 - n;
  function sha256(bytes) {
    const h = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const all = [...bytes, 128], bits = bytes.length * 8;
    while (all.length % 64 !== 56) all.push(0);
    all.push(0, 0, 0, 0, bits >>> 24, bits >>> 16 & 255, bits >>> 8 & 255, bits & 255);
    for (let at = 0; at < all.length; at += 64) {
      const w = [];
      for (let i = 0; i < 64; i++) {
        if (i < 16) { const k = at + 4 * i; w.push(all[k] << 24 | all[k + 1] << 16 | all[k + 2] << 8 | all[k + 3]); continue; }
        const x = w[i - 15], y = w[i - 2];
        w.push(w[i - 16] + (turn(x, 7) ^ turn(x, 18) ^ x >>> 3) + w[i - 7] + (turn(y, 17) ^ turn(y, 19) ^ y >>> 10) | 0);
      }
      let [a, b, c, d, e, f, g, last] = h;
      for (let i = 0; i < 64; i++) {
        const t = last + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + (e & f ^ ~e & g) + K[i] + w[i] | 0;
        const u = (turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
        [last, g, f, e, d, c, b, a] = [g, f, e, d + t | 0, c, b, a, t + u | 0];
      }
      [a, b, c, d, e, f, g, last].forEach((v, i) => { h[i] = h[i] + v | 0; });
    }
    return h.map(v => v >>> 0);
  }
  const wide = (high, low) => BigInt(high) << 32n | BigInt(low);

  class Dice {                                                 // uniform choices from a stream of words of 64 bits
    constructor(next) { this.next = next; }
    below(n) {
      const all = 1n << 64n, m = BigInt(n);
      let x = this.next();
      while (x >= all - all % m) x = this.next();
      return Number(x % m);
    }
    between(low, high) { return low + this.below(high - low + 1); }
    oneOf(values) { return values[this.below(values.length)]; }
    take(values) { return values.splice(this.below(values.length), 1)[0]; }                     // one of the list, which loses it
    some(n, draw) { return Array.from({ length: n }, draw); }
  }
  function diceOf(text) {                                      // the word stream of tools/heldout.py from the seed SHA-256(text)
    const bytes = v => [v >>> 24, v >>> 16 & 255, v >>> 8 & 255, v & 255];
    const seed = sha256([...new TextEncoder().encode(text)]).flatMap(bytes), words = [];
    let count = 0;
    return new Dice(() => {
      if (!words.length) { const h = sha256([...seed, 0, 0, 0, 0, ...bytes(count++)]); for (let i = 0; i < 8; i += 2) words.push(wide(h[i], h[i + 1])); }
      return words.shift();
    });
  }
  function tenth(x) {                                          // Python: round(x, 1), a half goes to the even digit
    const y = x * 10;
    return Number.isInteger(x * 4) && y % 1 === 0.5 ? (Math.floor(y) + Math.floor(y) % 2) / 10 : Number(x.toFixed(1));
  }

  function drawCheck(d) {
    const kind = d.oneOf(["none", "sum", "negsum", "xor", "crc8", "crc16"]);
    if (kind === "none") return "none";
    const c = { kind, cover: d.oneOf(["all", "payload"]) }, top = kind === "crc16" ? 0xFFFF : 0xFF;
    const value = () => { const v = [0, top, null][d.below(3)]; return v === null ? d.below(top + 1) : v; };
    if (["sum", "negsum", "xor"].includes(kind)) { c.start = value(); return c; }
    c.poly = 2 * d.below((top + 1) / 2) + 1;
    c.init = value();
    c.mirror = d.oneOf([false, true]);
    c.xorout = value();
    if (kind === "crc16") c.first = d.oneOf(["high", "low"]);
    return c;
  }
  function drawStart(d, kinds) {
    const kind = d.oneOf(kinds);
    if (kind === "burst") return [d.between(4, 16), d.between(2, 8)];
    if (kind === "sync") return [...Array(d.oneOf([4, 6, 8, 10, 12])).fill(1), d.between(2, 4), d.between(2, 4)];
    return [];
  }
  function drawSheet(d, shape) {
    const code = shape === "clock2" || shape === "clock3" ? "clocked" : shape, free = [0, 1, 2, 3, 4, 5, 6, 7], own = {};
    const s = { pins: d.some({ clock2: 2, clock3: 3 }[shape] || 1, () => d.take(free)), idle: d.below(2) };
    s.slot_ns = tenth(600 * 50 ** (Number(d.next()) / 2 ** 64));
    s.head = d.some(d.below(3), () => d.below(256));
    s.length = d.oneOf(["none", "payload", "rest"]);
    s.mask = d.below(2) ? d.between(1, 255) : 0;
    s.check = drawCheck(d);
    s.order = d.oneOf(["msb", "lsb"]);
    s.parity = code === "pairs" ? "none" : d.oneOf(["none", "even", "odd"]);
    if (["word", "level", "clocked"].includes(code)) own.one = d.below(2);
    if (code === "word") own.stop = d.between(1, 2);
    if (code === "toggle" || code === "edges") own.on = d.below(2);
    if (code === "halves") own.one = d.oneOf(["10", "01"]);
    if (code === "pulse") {
      const symbols = [1, 2, 3, 4, 5, 6].flatMap(a => [1, 2, 3, 4, 5, 6].map(b => [a, b]));
      own.zero = d.take(symbols);
      own.one = d.take(symbols);
    }
    if (code === "clocked") {
      own.clock = { idle: d.below(2), edge: d.oneOf(["late", "early"]) };
      own.select = shape === "clock3" ? { active: d.below(2), lead: d.between(1, 4), trail: d.between(1, 4) } : "none";
    }
    s.stuff = "none";
    if (code === "level" || code === "toggle") s.stuff = { after: d.between(3, 7), of: d.oneOf(own.on === 0 ? ["equal", "ones"] : ["equal"]) };
    s.code = code;
    if (code !== "clocked") {
      s.start = drawStart(d, { word: ["empty"], edges: ["empty", "burst", "sync"], pulse: ["empty", "burst", "sync"] }[code] || ["burst", "sync"]);
      const zeroToo = code === "pairs" || code === "pulse" && own.zero[0] !== own.one[0];
      s.tail = code === "word" ? 0 : d.between(zeroToo ? 0 : 1, 4);
    }
    return Object.assign(s, own);
  }
  function drawProtocol(source, number) {
    const d = diceOf(`${source}|${number}`), p = { id: "e" + String(number).padStart(4, "0"), shape: d.oneOf(SHAPES) };
    p.sheet = drawSheet(d, p.shape);
    p.jitter = d.below(6) / 100;
    p.gap = d.between(40, 100);
    const payload = () => d.some(d.between(1, 10), () => d.below(256).toString(16).padStart(2, "0")).join("");
    p.lesson = d.some(8, payload);
    const seen = new Set(p.lesson);
    const fresh = () => { let x = payload(); while (seen.has(x)) x = payload(); seen.add(x); return x; };
    p.speak = d.some(8, fresh);
    p.understand = d.some(8, fresh);
    p.damaged = d.some(p.sheet.check !== "none" ? 4 : 0, fresh).map(x => [x, d.below(4 * x.length)]);
    p.wave_seed = d.below(2 ** 32);
    return p;
  }
  function pilot(text, n) { return Array.from({ length: n }, (_, i) => drawProtocol(`by-ear-v1|pilot|${text}`, i + 1)); }
  function sheet(random) {
    const half = () => Math.floor(random() * 2 ** 32), d = new Dice(() => wide(half(), half()));
    return drawSheet(d, d.oneOf(SHAPES));
  }
  return { pilot, sheet };
})();
if (typeof module !== "undefined") module.exports = Draw;
