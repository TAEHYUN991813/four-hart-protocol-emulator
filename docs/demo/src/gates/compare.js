// 게이트 모형의 증명: Verilog 시뮬레이션의 기록을 네트리스트 모형에 넣어 출력 24개를 반 clock 마다 견주고, 네트리스트를 일부러 한 곳씩 바꾼 것이 드러나는지도 봄
"use strict";
// node docs/demo/src/gates/compare.js [id ...]     the 15 recordings of SHORT, or the ones named, or all 48 with "all"
// node docs/demo/src/gates/compare.js --control    the 15 recordings with one cell of the netlist changed, for each row
//                                                  of PLANTS, until an output is not as recorded
// The recordings are those of protocols.html: the inputs of the chip and its 24 outputs in a simulation of the Verilog.
const fs = require("fs"), os = require("os"), path = require("path"), { execFileSync } = require("child_process");
const ROOT = path.join(__dirname, "..", "..", "..", ".."), read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
const NETLIST = "gl/tt_um_taehyun9999_protocol_emulator.v";
const SHORT = "spi uart swd flexray maple_bus usb_signalling tlc5620 tdm_audio ac97 st7735 seven_segment signature rgb_led_ws281x mdio i2c".split(" ");
// One change each: [cell, what is done to it]. The cells were drawn at random (seed 20261228) from those of the right
// kind that switch in the 15 recordings, before any of these runs. A third entry: the cell belongs to a part whose
// results never reach the pins in these 15 (the edge launcher, a CRC, a shared memory, the pulse generator); the test
// named there, one of those in evidence/demo_model_8c316b21_20261225/result.tsv, uses it and reported the change.
const PLANTS = [
  ["_36494_", "becomes nor2_1", "116_spw_pb_s4"], ["_26445_", "becomes nand2_1"], ["_29754_", "becomes nor3_1", "022_edge_rx"],
  ["_32989_", "becomes or2_1", "113_spi_device_pel"], ["_32949_", "becomes xnor2_1", "113_spi_device_pel"], ["_39221_", "becomes buf_1"],
  ["_23345_", "becomes o21ai_1"], ["_24097_", "swap A1 B1"], ["_23687_", "swap A0 A1"],
  ["_33772_", "stuck at 0", "158_crc"], ["_34550_", "stuck at 1"], ["_46443_", "D from _47402_"],
];
const { RECORDINGS, play } = new Function(["recordings", "play"].map(f => read(`docs/demo/src/protocols/${f}.js`)).join("\n") + ";return { RECORDINGS, play };")();
const { readGates, makeGates } = new Function(read("docs/demo/src/gates/gates.js") + ";return { readGates, makeGates };")();

// ---- a changed copy of the netlist ----
function plant(text, name, what) {
  const at = text.search(RegExp(`^ sg13cmos5l_\\w+ \\\\?${name.replace(/[.[\]]/g, "\\$&")} +\\(`, "m")), end = text.indexOf(";", at) + 1, old = text.slice(at, end);
  if (at < 0) throw Error("no cell " + name);
  const [, kind, id] = old.match(/sg13cmos5l_(\w+) (\\?\S+)/), pins = Object.fromEntries([...old.matchAll(/\.(\w+)\(([^()]*)\)/g)].map(m => [m[1], m[2]]));
  const out = ["X", "Y", "Q"].find(p => p in pins), some = pins.A || pins.A1 || pins.S, [verb, a, b] = what.split(" ");
  const cell = (k, p) => ` sg13cmos5l_${k} ${id} (${Object.entries(p).map(([q, n]) => `.${q}(${n})`).join(",\n    ")});`;
  let now;
  if (verb === "becomes") { const { [out]: net, ...rest } = pins; now = cell(a, { [/^(xnor|nand|nor|inv|a21oi|o21ai)/.test(a) ? "Y" : "X"]: net, ...rest }); }
  if (verb === "swap") now = cell(kind, { ...pins, [a]: pins[b], [b]: pins[a] });
  if (verb === "stuck") now = +b ? cell("nand2b_1", { Y: pins[out], A_N: some, B: some }) : cell("nor2b_1", { Y: pins[out], A: some, B_N: some });      // x or not x
  if (verb === "D") now = cell(kind, { ...pins, D: text.slice(text.search(RegExp(` ${b} \\(`))).match(/\.D\(([^()]*)\)/)[1] });                       // D from <cell>
  return text.slice(0, at) + now + text.slice(end);
}
function tables(netlist) {                                    // what tools/gl2js.py makes of a netlist
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "gates-")), out = path.join(dir, "tables.js"), other = path.join(dir, "netlist.v");
  if (netlist) fs.writeFileSync(other, netlist);
  execFileSync("python3", [path.join(ROOT, "tools/gl2js.py"), "-o", out, ...netlist ? ["--netlist", other] : []]);
  const t = readGates(new Function(fs.readFileSync(out, "utf8") + ";return GATES;")());
  fs.rmSync(dir, { recursive: true });
  return t;
}

// ---- the runs ----
function compare(t, ids, stop) {
  const sum = { tests: 0, clocks: 0, changes: 0, bad: [] };
  for (const id of ids) {
    const rec = RECORDINGS[id], run = {};
    for (const _ of play(makeGates(t), rec, run)) if (stop && run.diff) break;
    const ok = !run.diff && run.made === run.recorded && run.made > 0;
    sum.tests++; sum.clocks += run.k >> 1; sum.changes += run.made;
    if (!stop) console.log(ok ? "ok   " : "WRONG", id.padEnd(20), `${String(run.k >> 1).padStart(8)} clocks, ${String(run.made).padStart(5)} changes of the outputs${run.diff ? `, first difference at half clock ${run.diff.k}` : ""}`);
    if (!ok) sum.bad.push([id, run.diff && run.diff.k]);
    if (!ok && stop) break;
  }
  return sum;
}
module.exports = { SHORT, PLANTS, plant, tables, RECORDINGS, play, makeGates };
if (require.main === module) {
  const args = process.argv.slice(2);
  let bad = 0;
  if (args[0] === "--control") {
    let seen = 0;
    for (const [name, what, other] of PLANTS) {
      const { bad: [hit] } = compare(tables(plant(read(NETLIST), name, what)), SHORT, true);
      seen += !!hit; bad += !hit !== !!other;
      console.log(hit ? "reported" : other ? "not here" : "MISSED  ", name.padEnd(9), what.padEnd(22), hit ? `in ${hit[0]}, half clock ${hit[1]}` : other ? "reported by " + other : "");
    }
    console.log(`${seen} of ${PLANTS.length} changes of one cell reported by these ${SHORT.length} recordings, as expected: ${bad ? "FAIL" : "PASS"}`);
  } else {
    const s = compare(tables(), args[0] === "all" ? Object.keys(RECORDINGS) : args.length ? args : SHORT);
    bad = s.bad.length;
    console.log(`${s.tests} recordings, ${s.clocks} clocks, ${s.changes} changes of the 24 outputs, compared at every half clock: ${bad ? "FAIL" : "PASS"}`);
  }
  process.exit(bad ? 1 : 0);
}
