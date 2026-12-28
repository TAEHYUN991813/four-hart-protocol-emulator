// 최종 배치의 네트리스트를 게이트마다 계산하는 부분: 값이 바뀐 셀만 다시 계산하고, 셀마다 몇 번 바뀌었는지 세며, 셀 하나를 0 이나 1 로 붙잡을 수 있음
"use strict";
// readGates(GATES) unpacks the tables of tools/gl2js.py. makeGates(tables) is one chip with the calls of the model of
// the source (tools/rtl2js.py): rise(), fall(), settle(ui_in, uio_in, rst_n), uo_out(), uio_out(), uio_oe().
//
// Every cell has a number. now[c] is its output, state[c] its kind and the present values of its inputs, one bit for
// each. When an output changes, that bit is flipped in every cell that reads it, and these cells are marked in todo.
// The numbers are sorted: a cell reads only registers and cells with smaller numbers, so one pass over the marks from
// the lowest to the highest computes each cell at most once. There are no delays; the clock reaches all flip-flops at
// the same moment. A register or a memory that was never written holds 0.
function readGates(G) {
  const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0)), words = s => new Uint16Array(bytes(s).buffer);
  const t = { ...G, kind: bytes(G.kind), read: words(G.read), clock: words(G.clock), x: words(G.x), y: bytes(G.y), block: bytes(G.block), names: G.names.split("\n"), nets: G.nets.split("\n") };
  const n = t.n = G.first.end, inputs = G.kinds.map(k => k[1] ? k[1].split(" ").length : 0), end = G.first.tree;
  t.pin = new Uint32Array(n + 1);                             // the inputs of cell c are read[pin[c]] to read[pin[c + 1] - 1]
  for (let c = 0; c < n; c++) t.pin[c + 1] = t.pin[c] + inputs[t.kind[c]];
  // the same the other way round: the cells that read cell c are to[from[c]] to to[from[c + 1] - 1], as number * 64 + bit of the input
  t.from = new Uint32Array(n + 1);
  for (let k = 0; k < t.pin[end]; k++) t.from[t.read[k] + 1]++;
  for (let c = 0; c < n; c++) t.from[c + 1] += t.from[c];
  t.to = new Uint32Array(t.from[n]);
  const at = t.from.slice();
  for (let c = 0; c < end; c++) for (let k = t.pin[c]; k < t.pin[c + 1]; k++) t.to[at[t.read[k]]++] = c << 6 | 1 << k - t.pin[c];
  t.truth = new Uint8Array(64 * (G.kinds.length + 2));        // the last two kinds: an output held at 0, held at 1
  G.kinds.forEach((k, i) => { for (let x = 0; x < 64; x++) t.truth[64 * i + x] = +k[2][x % k[2].length]; });
  t.truth.fill(1, 64 * (G.kinds.length + 1));
  t.held = G.kinds.length;
  t.isFF = t.kind.map(k => G.kinds[k][0].startsWith("dfr"));
  return t;
}

function makeGates(t) {
  const { n, from, to, truth } = t, FALL = t.first.fall, COMB = t.first.comb, END = t.first.ties, TREE = t.first.tree;
  const now = new Uint8Array(n), state = new Uint16Array(n), count = new Uint32Array(n), next = new Uint16Array(COMB);
  const todo = new Int32Array((END >> 5) + 1), some = new Int32Array((todo.length >> 5) + 1);      // one bit for each cell; one bit for each word of todo
  const still = new Uint8Array(n);                            // flip-flops and memories whose clock is held
  let clocks = 0, held = null;

  function set(c, v) {                                        // the output of cell c becomes v
    now[c] = v; count[c]++;
    for (let k = from[c], e = from[c + 1]; k < e; k++) {
      const r = to[k] >> 6, w = r >> 5;
      state[r] ^= to[k] & 63; todo[w] |= 1 << r; some[w >> 5] |= 1 << w;
    }
  }
  const mark = c => { todo[c >> 5] |= 1 << c; some[c >> 10] |= 1 << (c >> 5); };
  function pass() {                                           // all marked logic cells, from the lowest number to the highest
    for (let s = COMB >> 10; s < some.length; s++) {
      const mine = s === COMB >> 10 ? -1 << (COMB >> 5) : -1; // not the flip-flops: they wait for the clock
      for (let m; (m = some[s] & mine) !== 0;) {
        const w = s << 5 | 31 - Math.clz32(m & -m);
        for (let d; (d = todo[w]) !== 0;) {
          const b = d & -d, c = w << 5 | 31 - Math.clz32(b), v = truth[state[c]];
          todo[w] = d ^ b;
          if (v !== now[c]) {                                 // set(c, v), written out: this is the hot loop
            now[c] = v; count[c]++;
            for (let k = from[c], e = from[c + 1]; k < e; k++) {
              const r = to[k] >> 6, q = r >> 5;
              state[r] ^= to[k] & 63; todo[q] |= 1 << r; some[q >> 5] |= 1 << q;
            }
          }
        }
        some[s] &= ~(1 << w);
      }
    }
  }
  function clear() {                                          // flip-flops whose reset input is 0 do not wait for the clock
    let any = false;
    for (let c = 0; c < COMB; c++) if (now[c] && t.isFF[c] && c !== held && !(state[c] & 2)) { set(c, 0); any = true; }
    return any;
  }
  const roots = new Set();                                    // what drives the reset inputs, before the buffers and inverters in between
  for (let c = 0; c < COMB; c++) if (t.isFF[c]) {
    let r = t.read[t.pin[c] + 1];
    while (r >= COMB && t.pin[r + 1] - t.pin[r] === 1) r = t.read[t.pin[r]];
    roots.add(r);
  }
  const resets = [...roots];
  let seen = -1;
  function rest() {                                           // everything settles
    pass();
    for (let k = 0; ; pass()) {
      k = 0;
      for (let i = 0; i < resets.length; i++) k += count[resets[i]];
      if (k === seen) return;
      seen = k;
      if (!clear()) return;
    }
  }

  function edge(a, b) {                                       // flip-flops a to b take their inputs: all look first, then all change
    let k = 0;
    for (let w = a >> 5; w < b >> 5; w++) {
      let d = todo[w];
      todo[w] = 0;
      while (d) { const c = w << 5 | 31 - Math.clz32(d & -d); d &= d - 1; if (truth[state[c]] !== now[c] && !still[c]) next[k++] = c; }
    }
    while (k) { const c = next[--k]; set(c, now[c] ^ 1); }
  }
  const bus = b => { let v = 0; for (let k = 0; k < b.length; k++) v |= now[b[k]] << k; return v; };
  const mems = t.mems.map(m => ({ m, data: new Uint16Array(1 << m.ADDR.length), out: 0, next: 0, reads: 0, writes: 0 }));
  function memory(x) {                                        // SRAM_1P_behavioral_bm_bist of macro/, one clock edge
    const m = x.m, B = now[m.EN];
    x.next = x.out;
    if (!now[B ? m.MENB : m.MEN] || still[m.clk[B]]) return;
    const write = now[B ? m.WENB : m.WEN], read = now[B ? m.RENB : m.REN];
    if (!write && !read) return;
    const a = bus(B ? m.ADDRB : m.ADDR);
    let v = x.data[a];
    if (write) { const bits = bus(B ? m.BMB : m.BM); x.data[a] = v = v & ~bits | bus(B ? m.DINB : m.DIN) & bits; x.writes++; }
    if (read) { x.next = v; x.reads++; }
  }
  function output(x) {
    let d = x.next ^ x.out;
    x.out = x.next;
    for (let k = 0; d; k++, d >>= 1) if (d & 1) set(x.m.out + k, x.out >> k & 1);
  }

  const inputs = { ui_in: 0, uio_in: 0, rst_n: 0 };
  function input(name, v) {
    let d = inputs[name] ^ v;
    inputs[name] = v;
    for (let k = 0; d; k++, d >>= 1) if (d & 1) set(t.pins[name] + k, v >> k & 1);
  }

  for (let c = 0; c < END; c++) { state[c] = t.kind[c] << 6; if (t.kind[c]) mark(c); }
  for (let c = END; c < TREE; c++) if (t.kind[c]) set(c, 1);  // the constants
  set(t.pins.ena, 1);
  rest();
  count.fill(0); seen = 0;

  const { uo_out, uio_out, uio_oe } = t.outs;
  return {
    t, now, count, mems, state,
    rise() { clocks++; for (const x of mems) memory(x); edge(0, FALL); for (const x of mems) if (x.next !== x.out) output(x); },
    fall() { edge(FALL, COMB); },
    settle(ui, uio, rst) { input("ui_in", ui); input("uio_in", uio); input("rst_n", rst); rest(); },
    uo_out: () => bus(uo_out), uio_out: () => bus(uio_out), uio_oe: () => bus(uio_oe),
    hold(c, v) {                                              // from now on the output of cell c is v (once for a chip)
      held = c;
      if (c < TREE) {
        if (c < END) state[c] = t.held + v << 6 | state[c] & 63;
        if (now[c] !== v) set(c, v);
        seen = -1; rest();
        return;
      }
      const stop = new Uint8Array(n);                         // a cell of the clock tree: everything behind it stands still
      for (let i = TREE; i < n; i++) if (i === c || t.kind[i] && t.pin[i + 1] > t.pin[i] && stop[t.read[t.pin[i]]]) stop[i] = 1;
      for (let i = 0; i < COMB; i++) if (t.isFF[i]) still[i] = stop[t.clock[i]];
      still.set(stop.subarray(TREE), TREE);
    },
    // how often the output of cell c changed. A cell of the clock tree changes twice in every clock
    changes: c => c < TREE || t.pin[c + 1] === t.pin[c] ? count[c] : still[c] ? 0 : 2 * clocks,
  };
}
if (typeof module !== "undefined") module.exports = { readGates, makeGates };
