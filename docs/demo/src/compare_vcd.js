// 저장소의 시험이 남긴 파형을 브라우저 시연의 칩 모형에 그대로 넣고, 출력이 clock edge 마다 같은지 견주는 도구
"use strict";
// (cd test && make -B)                      any test of the repository leaves test/tb.fst
// fst2vcd -f test/tb.fst | node docs/demo/src/compare_vcd.js      (fst2vcd comes with gtkwave)
// The recorded inputs go into the chip model of docs/demo/index.html. Before every edge of the clock its 24 output
// bits are compared with the recorded ones. The model has no delays inside a clock: edges moved by the delay lines
// (docs/dly.md) can show as differences.
const fs = require("fs"), path = require("path"), readline = require("readline");
const page = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const chip = new Function(page.match(/<script>\n([\s\S]*?)<\/script>/)[1] + ";return makeChip;")()();
const NAMES = ["clk", "rst_n", "ui_in", "uio_in", "uo_out", "uio_out", "uio_oe"], OUT = ["uo_out", "uio_out", "uio_oe"];

(async () => {
  const id = {}, now = {}, next = {}, scope = [];
  let time = 0, edges = 0, changes = 0, bad = 0, first = "", changed = false;
  const num = (v, x) => v === undefined ? 0 : parseInt(v.replace(/[xz]/g, x), 2);
  function flush() {                                          // all changes of one moment
    if (!changed) return;
    changed = false;
    const edge = next.clk !== undefined && next.clk !== now.clk && /^[01]$/.test(next.clk) && now.clk !== undefined;
    if (edge) {
      const model = [chip.uo_out(), chip.uio_out(), chip.uio_oe()];
      let differs = false;
      OUT.forEach((n, i) => {
        const v = (now[n] || "x").padStart(8, /^[xz]/.test(now[n] || "x") ? "x" : "0");
        for (let k = 0; k < 8; k++) if (v[7 - k] < "2" && +v[7 - k] !== (model[i] >> k & 1)) differs = true;
      });
      edges++;
      if (differs && !bad++) first = `first at ${time}: recorded ${OUT.map(n => now[n])}, model ${model.map(v => v.toString(2).padStart(8, "0"))}`;
      if (next.clk === "1") chip.rise(); else chip.fall();
    }
    for (const n in next) { if (OUT.includes(n)) changes++; now[n] = next[n]; delete next[n]; }
    chip.settle(num(now.ui_in, "0"), num(now.uio_in, "1"), num(now.rst_n, "0"));
  }
  const input = process.argv[2] ? fs.createReadStream(process.argv[2]) : process.stdin;
  for await (const l of readline.createInterface({ input })) {
    const c = l[0];
    if (c === "#") { flush(); time = l; }
    else if (c === "$") {
      const w = l.trim().split(/\s+/);
      if (w[0] === "$scope") scope.push(w[2]);
      else if (w[0] === "$upscope") scope.pop();
      else if (w[0] === "$var" && scope.length === 1 && NAMES.includes(w[4])) id[w[3]] = w[4];
    } else {
      const s = c === "b" || c === "B" ? l.indexOf(" ") : 1, n = id[l.slice(s).trim()];
      if (n) { next[n] = s === 1 ? c : l.slice(1, s); changed = true; }
    }
  }
  flush();
  if (Object.keys(id).length < NAMES.length) { console.log("FAIL: not a waveform of test/tb.v"); process.exit(2); }
  console.log(`${edges} clock edges, ${changes} changes of the outputs, ${bad} edges with a difference ${first}`);
  console.log(bad || !edges ? "FAIL" : "PASS");
  process.exit(bad || !edges ? 1 : 0);
})();
