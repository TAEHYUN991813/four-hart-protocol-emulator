// 프로그램 시연의 시험: 어셈블러가 tools/peasm.py 와 같은지, 예제와 바꿔 볼 것이 모두 말한 결과를 내는지
"use strict";
// node docs/demo/src/program/test.js      takes the scripts out of docs/demo/program.html (needs python3 for the first part, about 10 s)
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const ROOT = path.join(__dirname, "..", "..", "..", "..");
const page = fs.readFileSync(path.join(ROOT, "docs/demo/program.html"), "utf8");
const part = [...page.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map(m => m[1]);
const { makeChip, assemble, makeBench, DEVICES, PROGRAMS, asText, speedOf } = new Function(part.slice(0, 4).join("\n") + ";return { makeChip, assemble, makeBench, DEVICES, PROGRAMS, asText, speedOf };")();
let bad = 0;
const check = (name, ok, got) => { bad += !ok; console.log(ok ? "ok   " : "WRONG", name, got); };

// 1. the assembler: every .pe file of the repository, against tools/peasm.py
const files = execFileSync("git", ["-C", ROOT, "ls-files", "*.pe"], { encoding: "utf8" }).trim().split("\n");
const ref = JSON.parse(execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, "tools")
from peasm import assemble
out = []
for f in json.load(sys.stdin):
    try: out.append(assemble(open(f, encoding="utf8").read())[0])
    except Exception: out.append(None)
print(json.dumps(out))`], { cwd: ROOT, input: JSON.stringify(files), encoding: "utf8", maxBuffer: 1 << 28 }));
const mine = files.map(f => { try { return assemble(fs.readFileSync(path.join(ROOT, f), "utf8")).words; } catch (e) { return null; } });
const same = files.filter((f, i) => JSON.stringify(mine[i]) === JSON.stringify(ref[i])).length;
check("assembler", same === files.length, `${same} of ${files.length} files like tools/peasm.py`);

// an ending that an instruction does not have is an error here, with the words of tools/check_suffixes.py
const heads = JSON.parse(execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, "tools")
from check_suffixes import ENDS, OPERANDS, bad_ending
ends = sorted({e for v in ENDS.values() for x in v.split() for e in x.split(".")}) + ["lbs", "x", "f.nb", "t.f"]
print(json.dumps([[n + "." + e, o, bad_ending(n + "." + e)] for k, o in OPERANDS.items() for n in k.split() for e in ends]))`], { cwd: ROOT, encoding: "utf8" }));
const told = heads.filter(([h, o, why]) => { let m = null; try { assemble(`${h} ${o}`); } catch (e) { m = e.message.replace("line 1: ", ""); } return why ? m === why : !m || !/ending|takes one of/.test(m); }).length;
check("endings", told === heads.length && heads.some(h => h[2]), `${told} of ${heads.length} answered like tools/check_suffixes.py, ${heads.filter(h => h[2]).length} of them errors`);
let lbs = ""; try { assemble("        shout.lbs r0, 0"); } catch (e) { lbs = e.message; }
check("shout.lbs", lbs === "line 1: shout has no ending .lbs, did you mean .lsb? (shout takes .lsb, .od and .h)", lbs);

// 2. the examples and the three changes of each
const run = g => { let r; do r = g.next(); while (!r.done); return r.value; };
const b = makeBench(makeChip());
const COLORS = [[255, 0, 0], [255, 96, 0], [255, 220, 0], [0, 200, 0], [0, 160, 200], [0, 60, 255], [120, 0, 255], [255, 0, 120]];
const SEND = { uart: [..."Hello"].map(c => c.charCodeAt(0)), leds: [24, ...COLORS.flatMap(([r, g, b]) => [g, r, b])], i2c: [0x90, 1, 0, 0x91, 2], spi: [4, 0x9F, 0, 0, 0], wave: [] };
function go(p, text, set) {
  const a = assemble(text);
  run(b.load(a.words, a.labels.hart1));
  const d = b.device = p.device ? DEVICES[p.device](b, { ...p.set, ...set }) : null;
  b.send = SEND[p.id].slice();
  const c0 = b.clocks;
  let quiet = c0, n = b.trace.length;
  while (b.clocks - c0 < p.limit && (b.send.length || b.clocks - quiet < p.quiet)) { run(b.serve()); if (b.trace.length !== n) { n = b.trace.length; quiet = b.clocks; } }
  run(b.status());
  const got = b.got.map(v => v.toString(16).padStart(2, "0")).join(" "), late = b.late.map(Number).join("");
  if (p.id === "uart") return `${d.text} / ${asText(b.got)} / ${d.wrong} / ${late} / ${speedOf(b.trace, "Hello")}`;
  if (p.id === "leds") return `${d.colors.filter((c, i) => c && "" + c === "" + COLORS[i]).length} right, ${d.colors.filter(c => c).length} read / ${got} / ${d.odd} / ${late}`;
  if (p.id === "wave") return [0, 1].map(k => { const t = b.trace.filter((e, i, T) => i && (e[1] ^ T[i - 1][1]) >> k & 1).slice(1).map(e => e[0]); return t[9] - t[8]; }).join(" ") + " / " + late;
  return got + (p.late ? " / " + late : "");
}
const WANT = {
  uart: ["Hello / HELLO / 0 / 00 / 2000", " /  / 2 / 00 / 1000", "0x12 0xA6 66 0xF6 / 0x12 0xA6 66 0xF6 / 0 / 00 / 0", " /  / 4 / 00 / 0"],
  leds: ["8 right, 8 read / 18 / 0 / 00", "2 right, 8 read / 18 / 0 / 00", "0 right, 0 read / 18 / 480 / 00", "0 right, 0 read / 18 / 200 / 10"],
  i2c: ["a0 a0 17 80", "a0 a0 17 80", "a0 a0 17 ff", "a0 a0 17 80"],
  spi: ["ff ef 40 18 / 00", "ff ff ff ff / 00", "ff ef 40 18 / 10", "ff ff ff ff / 00"],
  wave: ["1000 400 / 00", "1000 1600 / 00", "1000 400 / 00", "1000 560 / 01"],
};
for (const p of PROGRAMS) {
  if (p.same) check(p.name, JSON.stringify(assemble(p.text).words) === JSON.stringify(assemble(fs.readFileSync(path.join(ROOT, p.same), "utf8")).words), "same words as " + p.same);
  [["as it is", []], ...p.tries].forEach(([name, edits], i) => {
    let t = p.text, once = true;
    for (const [x, y] of edits) { once = once && t.split(x).length === 2; t = t.replace(x, () => y); }
    const r = go(p, t, {});
    check(`${p.name}, ${name}`, once && r === WANT[p.id][i], r);
  });
}
const u = PROGRAMS[0], fast = u.tries[0][1].reduce((t, [x, y]) => t.replace(x, () => y), u.text), r = go(u, fast, { bit: 1000 });
check("UART, twice as fast on both sides", r === WANT.uart[0].replace("2000", "1000"), r);

// 3. a terminal at another speed: every byte shows as a character or as its number, and the page finds the speed of the chip
for (const [bit, t] of [50, 25, 100, 60].flatMap(n => [1000, 2000, 4000].map(t => [n, t])).filter(([n, t]) => n * 40 !== t)) {
  const r = go(u, u.text.replace(".equ BIT, 50 ", `.equ BIT, ${bit} `), { bit: t }), plain = r + b.device.marks.map(m => m[3]).join("");
  check(`UART, ${bit * 40} ns per bit, terminal at ${t}`, r.endsWith(` / ${bit * 40}`) && !r.startsWith("Hello") && /^[ -~]*$/.test(plain), r);
}
console.log(bad ? "FAIL" : "PASS");
process.exit(bad ? 1 : 0);
