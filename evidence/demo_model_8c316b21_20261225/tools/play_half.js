// 재생표(반 clock 단위로 고른 것)를 JavaScript 칩 모형에 넣고 출력 24 비트의 변화를 반 clock 마다 적는 도구
"use strict";
const fs = require("fs"); const [, , model, table, end, out] = process.argv;
const c = new Function(fs.readFileSync(model, "utf8") + ";return makeChip;")()();
const rows = fs.readFileSync(table, "utf8").split("\n").filter(l => l).map(l => l.split(" ").map(x => parseInt(x, 16)));
let i = 0, [, ui, eo, ee] = rows[0], rst = 0, last = -1, b = 255; const L = [];
const bus = () => { const o = c.uio_out(), e = c.uio_oe(); return (o & e) | (eo & ee & ~e & 255) | (~e & ~ee & 255); };
const set = () => { c.settle(ui, b, rst); const x = bus(); if (x !== b) { b = x; c.settle(ui, b, rst); } };   // the outputs do not depend on the inputs in the same clock
set();
for (let k = 0; k < 10; k++) { if (k & 1) c.fall(); else c.rise(); set(); }
const n = +end, t0 = process.hrtime.bigint();
for (let h = 0; h <= n; h++) {
  if (h & 1) c.fall(); else c.rise();
  if (h === 6) rst = 1;
  while (i < rows.length && rows[i][0] === h) [, ui, eo, ee] = rows[i++];
  set();
  const v = (c.uo_out() << 16) | (c.uio_out() << 8) | c.uio_oe();
  if (v !== last) { last = v; L.push(h + " " + v.toString(2).padStart(24, "0")); }
}
fs.writeFileSync(out, L.join("\n") + "\n"); console.log(Math.round(n / 2 / (Number(process.hrtime.bigint() - t0) / 1e9)), i, rows.length);
