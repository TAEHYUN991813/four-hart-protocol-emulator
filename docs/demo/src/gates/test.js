// 게이트 시연의 시험: 네 프로그램을 네트리스트 모형에서 돌려 상대가 읽은 것과 원본 모형과의 일치를 보고, 권하는 고장마다 적어 둔 결과가 나오는지 봄
"use strict";
// node docs/demo/src/gates/test.js     takes the scripts out of docs/demo/gates.html, all but the last one (the buttons)
const fs = require("fs"), path = require("path");
const page = fs.readFileSync(path.join(__dirname, "..", "..", "gates.html"), "utf8"), part = [...page.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map(m => m[1]);
const { TABLES, CASES, makeRun, verdict } = new Function(part.slice(0, -1).join("\n") + ";return { TABLES, CASES, makeRun, verdict };")();
let bad = 0;
function go(id, hold) {
  const run = makeRun(TABLES, id, hold), t = process.cpuUsage().user;
  run.bench.every = 127;
  for (const _ of run.work());
  return [run, ...verdict(run).slice(0, 3), (process.cpuUsage().user - t) / 1e6];
}
function report(ok, id, text, run, s) {
  bad += !ok;
  console.log(ok ? "ok   " : "WRONG", id.padEnd(5), text.padEnd(76), `outputs the same at ${run.same} of ${run.half} half clocks, ${s.toFixed(1)} s`);
}
for (const id in CASES) {
  const [run, read, want, right, s] = go(id, null);
  report(right && run.same === run.half && run.half > 10000, id, `reads "${read}"`, run, s);
  for (const b of CASES[id].breaks) {
    const c = TABLES.names.indexOf(b.cell), [run, read, , right, s] = go(id, [c, b.value]);
    report(c >= 0 && read === b.read && read !== want && !right && run.first > 0, id, `${b.cell} held at ${b.value}: reads "${read}"${read === b.read ? "" : `, not "${b.read}"`}`, run, s);
  }
}
console.log(bad ? "FAIL" : "PASS");
process.exit(bad ? 1 : 0);
