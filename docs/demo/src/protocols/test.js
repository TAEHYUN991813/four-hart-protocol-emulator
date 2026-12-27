// 프로토콜 시연의 시험: 모든 기록을 모형에서 돌려 출력이 기록과 같은지, 프로그램이 저장소의 것인지, 상자가 있는지, 한 bit 를 바꾸면 다르다고 나오는지
"use strict";
// node docs/demo/src/protocols/test.js [--sigrok] [id ...]     takes the scripts out of docs/demo/protocols.html
// --sigrok: also reads the pins of these runs with sigrok-cli (0.7.2) and compares the words with the boxes of the page
const fs = require("fs"), path = require("path");
const ROOT = path.join(__dirname, "..", "..", "..", ".."), read = f => fs.readFileSync(path.join(ROOT, f), "utf8");
const part = [...read("docs/demo/protocols.html").matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map(m => m[1]);
const { makeChip, ROWS, RECORDINGS, play, program, spoil } = new Function(part.slice(0, 4).join("\n") + ";return { makeChip, ROWS, RECORDINGS, play, program, spoil };")();
const { assemble } = new Function(read("docs/demo/src/program/asm.js") + ";return { assemble };")();
const args = process.argv.slice(2), ids = args.filter(a => a[0] !== "-"), again = args.includes("--sigrok") ? require("./make.js").sigrok : null;
let bad = 0, clocks = 0, changes = 0;
const go = (rec, stop) => { const r = {}; for (const _ of play(makeChip(), rec, r)) if (stop && r.diff) break; return r; };
for (const row of ROWS) if (!ids.length || ids.includes(row.id)) {
  const rec = RECORDINGS[row.id], t = process.cpuUsage().user, run = go(rec), s = (process.cpuUsage().user - t) / 1e6, wrong = [];
  if (run.diff || run.made !== run.recorded || !run.made) wrong.push(`differs from the recording at half clock ${run.diff && run.diff.k}`);
  if (rec.read.length !== row.show.length || rec.read.some(b => !b.length)) wrong.push("a row without boxes");
  if (rec.read.some(b => b.some(([a, e]) => a > e || e > rec.end))) wrong.push("a box after the end");
  const file = read(row.pe), source = row.equ ? file.replace(RegExp(`^\\.equ ${row.equ.split(" ")[0]},.*`, "m"), ".equ " + row.equ.replace(" =", ",")) : file, { words } = assemble(source);
  if (program(rec).join() !== words.map(w => w.toString(16).padStart(4, "0").toUpperCase()).join()) wrong.push("the program is not " + row.pe);
  if (!go(spoil(rec, row.flip), true).diff) wrong.push("a flipped bit is not noticed");
  if (again) {                                                 // the pins that the model gave, as a recording of the chip's side only
    let last = 0, k = 0;
    const L = "ABCDEFGHIJKLMNOPQRSTUVWX", chip = run.tape.map(([t, now]) => { const v = now & 255 | 0xff00, f = v ^ last; last = v; if (!f) return ""; const d = (t - k).toString(36); k = t; return d + [...L].filter((_, b) => f >> b & 1).join(""); }).join("");
    if (JSON.stringify(again(row, { ...rec, chip, other: "" })) !== JSON.stringify(rec.read)) wrong.push("sigrok reads something else now");
  }
  bad += wrong.length > 0; clocks += rec.end >> 1; changes += run.made;
  console.log(wrong.length ? "WRONG" : "ok   ", row.id.padEnd(20), `${String(rec.end >> 1).padStart(8)} clocks, ${String(run.made).padStart(5)} changes of the outputs, ${rec.read.map(b => b.length).join(" + ")} boxes, ${s.toFixed(1)} s`, wrong.join("; "));
}
console.log(`${clocks} clocks, ${changes} changes of the outputs${again ? ", boxes read again with sigrok-cli" : ""}: ${bad ? "FAIL" : "PASS"}`);
process.exit(bad ? 1 : 0);
