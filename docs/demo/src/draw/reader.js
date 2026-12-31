// 핀 파형만 보고 글자를 되읽는 읽개: 그림(0, 1, 앞머리, 끝의 모양과 한 칸의 길이)만 알고, 프로그램과 보낸 글자는 모름
"use strict";
// The reader gets the wire, a list of [time in ns, level], and the drawing. It does not get the program or the text.
// It looks for every message that gives exactly these levels. One message: it reads it. Two: nobody could tell them apart.
const { readWire, explain, levelsOf } = (() => {
  const MANY = 6;                                              // it stops looking after so many messages

  function readWire(wire, d) {
    const step = d.slot_ticks * 40, rest = d.idle, moves = wire.filter((e, i) => i && e[1] !== wire[i - 1][1]), pre = d.preamble, post = d.postamble;
    if (wire[0][1] !== rest) return { why: "odd", messages: [] };
    if (!moves.length) return { why: "still", messages: [] };
    // 1. the wire in steps, from its first change to its last one
    const S = [];
    for (let i = 0; i + 1 < moves.length; i++) {
      const n = (moves[i + 1][0] - moves[i][0]) / step;
      if (Math.round(n) < 1 || Math.abs(n - Math.round(n)) > .2) return { why: "grid", messages: [] };
      for (let k = Math.round(n); k > 0; k--) S.push(moves[i][1]);
    }
    if (moves[moves.length - 1][1] !== rest) return { why: "odd", messages: [] };
    const m = S.length, t0 = moves[0][0], fits = (a, p) => a.every((v, i) => (S[p + i] ?? rest) === v);
    // 2. all ways to go on from step p, with k bits of a byte done. A byte that lies wholly before the first change or
    //    after the last one cannot be seen and does not count.
    const known = new Map();
    function ways(p, k, begun) {
      const key = (p + 1000) * 16 + k * 2 + begun;
      if (known.has(key)) return known.get(key);
      const out = [];
      known.set(key, out);
      if (begun && !k && p <= 0) return out;
      if (begun && !k && p + post.length >= m && fits(post, p)) out.push({ p, end: true });
      if (begun && !k && p >= m) return out;
      for (const [bit, shape] of [[0, d.zero], [1, d.one]])
        if (fits(shape, p)) for (const next of ways(p + shape.length, (k + 1) % 8, 1)) if (out.length < MANY) out.push({ p, bit, next });
      return out;
    }
    // 3. where the message can begin: a start that is not at rest fixes it, otherwise any step before the first change can be it
    const first = pre.findIndex(v => v !== rest), found = [];
    const starts = first >= 0 ? [-first] : Array.from({ length: 8 * Math.max(d.zero.length, d.one.length) }, (_, i) => -i - pre.length);
    for (const p of starts) if (fits(pre, p)) for (const w of ways(p + pre.length, 0, 0)) if (found.length < MANY) found.push([p, w]);
    const messages = found.map(([p, w]) => {
      const T = q => t0 + q * step, bits = [], bytes = [], parts = pre.length ? [["start", T(p), T(p + pre.length)]] : [];
      for (; !w.end; w = w.next) { bits.push(w.bit); parts.push([w.bit, T(w.p), T(w.next.p)]); }
      if (post.length) parts.push(["end", T(w.p), T(w.p + post.length)]);
      for (let i = 0; i < bits.length; i += 8) { const b = bits.slice(i, i + 8); bytes.push(parseInt((d.order === "msb" ? b : b.reverse()).join(""), 2)); }
      return { start: p, bytes, parts };
    });
    const odd = x => x.bytes.filter(v => v < 32 || v > 126).length;
    return { why: messages.length > 1 ? "many" : messages.length ? "" : "none", messages: messages.sort((a, b) => odd(a) - odd(b)) };
  }

  // Why a drawing cannot be read, and one change that helps: [headline or null, text, name of the change, the change]
  const times = (n, bit) => n <= 6 ? Array(n).fill(bit).join(" ") : `${n} times ${bit}`;
  const flip = a => [...a.slice(0, -1), 1 - a[a.length - 1]];
  function explain(d, result) {
    const { zero, one, idle } = d, both = [zero, one].map(a => a.join(""));
    if (both[0] === both[1]) return ["Your 0 and your 1 look the same.", "Flip a step in one of them.", "Flip the last step of the 1", { one: flip(one) }];
    if (both[0] + both[1] === both[1] + both[0]) {             // both are repetitions of the same shape
      let n = zero.length, k = one.length;
      while (k) [n, k] = [k, n % k];
      return [`On the wire, ${times(one.length / n, 0)} looks exactly like ${times(zero.length / n, 1)}.`, "So nobody can read your text from it. Change one of the two shapes.", "Flip the last step of the 1", { one: flip(one) }];
    }
    if (!result) return null;
    const M = result.messages;
    if (result.why === "many" && M.some(x => x.start !== M[0].start))
      return [null, `The message can begin like the line at rest, so nobody can see where it begins. Give it a start that is ${idle ? "low" : "high"}.`, "Add a start", { preamble: [1 - idle, ...d.preamble] }];
    if (result.why === "many")
      return [null, `The last bit cannot be told: the line goes to rest after it, and then a 0 and a 1 look the same. Give the message an end that is ${idle ? "low" : "high"}.`, "Add an end", { postamble: [...d.postamble, 1 - idle] }];
    return null;
  }

  // The levels of a message as the drawing says, step by step. The page uses it to know how long the chip will send
  function levelsOf(d, bytes) {
    const bits = bytes.flatMap(v => Array.from({ length: 8 }, (_, i) => v >> (d.order === "msb" ? 7 - i : i) & 1));
    return [...d.preamble, ...bits.flatMap(b => b ? d.one : d.zero), ...d.postamble];
  }
  return { readWire, explain, levelsOf };
})();
if (typeof module !== "undefined") module.exports = { readWire, explain, levelsOf };
