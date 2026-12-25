// 브라우저 시연의 탐색을 node 로 돌려, 숨긴 두 숫자 여섯 벌을 칩이 찾는지 보는 시험
"use strict";
// node docs/demo/src/test.js      takes the scripts out of docs/demo/index.html and runs six settings (about 15 s)
const fs = require("fs"), path = require("path");
const page = fs.readFileSync(path.join(__dirname, "..", "index.html"), "utf8");
const part = [...page.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map(m => m[1]);
const { makeChip, PROGRAM, makeBoard, search } = new Function(part.slice(0, 3).join("\n") + ";return { makeChip, PROGRAM, makeBoard, search };")();
const run = g => { let r; do r = g.next(); while (!r.done); return r.value; };
const board = makeBoard(makeChip());
run(board.start(PROGRAM));
let bad = 0;
for (const [bit, read] of [[1250, 700], [900, 340], [900, 790], [1700, 520], [1700, 1280], [1333, 1000]]) {
  const r = run(search(board, { bit, read })), off = [Math.abs(r.bit - bit), Math.abs(r.read - read)], ok = off[0] <= 40 && off[1] <= 30;
  bad += !ok;
  console.log(`hidden: bit ${bit} ns, read ${read} ns; the chip's answer: ${r.bit.toFixed(0)}, ${r.read.toFixed(0)}; off by ${off[0].toFixed(0)}, ${off[1].toFixed(0)} ns ${ok ? "ok" : "WRONG"}`);
}
console.log(bad ? "FAIL" : "PASS");
process.exit(bad ? 1 : 0);
