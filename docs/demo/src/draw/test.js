// 그려 보기 시연의 시험: 프로그램이 tools/pegen.py 와 단어 하나까지 같은지, 칩 모형이 보낸 파형을 읽개가 되읽는지, 틀린 프로그램과 구별되지 않는 그림을 알아보는지
"use strict";
// node docs/demo/src/draw/test.js       takes the scripts out of docs/demo/draw.html, all but the last one (the buttons); needs python3; about 1 min
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const ROOT = path.join(__dirname, "..", "..", "..", "..");
const page = fs.readFileSync(path.join(ROOT, "docs/demo/draw.html"), "utf8"), part = [...page.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map(m => m[1]);
const { makeChip, assemble, makeBench, asText, generate, shortest, readWire, explain, levelsOf, EXAMPLES, specOf, toLink, fromLink, surprise, sendText, wireOf, levels } =
  new Function(part.slice(0, -1).join("\n") + ";return { makeChip, assemble, makeBench, asText, generate, shortest, readWire, explain, levelsOf, EXAMPLES, specOf, toLink, fromLink, surprise, sendText, wireOf, levels };")();
let bad = 0, seed = 20261231;
const check = (name, ok, got) => { bad += !ok; console.log(ok ? "ok   " : "WRONG", name.padEnd(34), got); };
const random = () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
const n = (lo, hi) => lo + Math.floor(random() * (hi - lo + 1)), some = k => Array.from({ length: k }, () => n(0, 1)), pick = a => a[n(0, a.length - 1)];
const codes = s => [...s].map(c => c.charCodeAt(0)), plain = t => t.split("\n").map(l => l.split(";")[0].trimEnd().replace(/^(\w+:)\s+/, "$1 ")).filter(Boolean);

// 1. the generator: the tables of firmware/gen and tables by chance, against tools/pegen.py and tools/peasm.py
const TABLES = ["ws2812", "nec_ir", "dali_tx"].map(f => JSON.parse(fs.readFileSync(path.join(ROOT, `firmware/gen/${f}.json`), "utf8")));
const chance = Array.from({ length: 600 }, () => ({
  name: "by chance", pin: n(0, 7), drive: pick(["push", "od"]), order: pick(["msb", "lsb"]), idle: n(0, 1), slot_ticks: pick([n(2, 30), n(2, 30), n(30, 4095), n(4096, 65535)]),
  zero: some(n(1, 10)), one: some(n(1, 10)), preamble: some(n(0, 12)), postamble: some(n(0, 6)), gap_ticks: pick([0, 0, n(1, 9000), n(9000, 1 << 24)]),
}));
const specs = [...TABLES, ...chance, ...EXAMPLES.map(e => specOf(e, e.name))];
const ref = JSON.parse(execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, "tools")
from peasm import assemble
from pegen import generate
out = []
for s in json.load(sys.stdin):
    try: text = generate(s)
    except (AssertionError, SystemExit): out.append(None); continue
    out.append([text, assemble(text)[0]])
print(json.dumps(out))`], { cwd: ROOT, input: JSON.stringify(specs), encoding: "utf8", maxBuffer: 1 << 28 }));
const mine = specs.map(s => { try { const text = generate(s); return [text, assemble(text).words]; } catch (e) { return null; } });
const same = specs.map((s, i) => !mine[i] === !ref[i] && (!ref[i] || mine[i][1].join() === ref[i][1].join() && plain(mine[i][0]).join("\n") === plain(ref[i][0]).join("\n")));
check("the three tables of firmware/gen", same.slice(0, 3).every(Boolean) && mine.slice(0, 3).every(Boolean), mine.slice(0, 3).map(x => x[1].length).join(", ") + " words like tools/pegen.py");
check("the three files of firmware/gen", TABLES.every((t, i) => assemble(fs.readFileSync(path.join(ROOT, `firmware/gen/${["ws2812", "nec_ir", "dali_tx"][i]}.pe`), "utf8")).words.join() === mine[i][1].join()), "the same words");
check("tables by chance", same.slice(3).every(Boolean), `${same.slice(3, 603).filter(Boolean).length} of ${chance.length} like tools/pegen.py, ${ref.slice(3, 603).filter(x => !x).length} of them refused by both`);
for (const e of EXAMPLES.filter(e => e.same)) {
  const text = fs.readFileSync(path.join(ROOT, e.same + ".pe"), "utf8");
  check(e.name + ", its program", assemble(text).words.join() === assemble(generate(specOf(e, e.name))).words.join(), "the same words as " + e.same + ".pe");
}

// 2. the chip sends, the reader reads: the examples, and drawings by chance, also with the shortest step that each allows
const bench = makeBench(makeChip()), run = g => { while (!g.next().done); };
function send(d, text, program) {
  run(sendText(bench, assemble(program || generate(specOf(d, "test"))).words, d, codes(text)));
  const wire = wireOf(bench, 0), r = readWire(wire, d);
  run(bench.status());
  return { r, wire, late: bench.late[0], got: r.why ? r.why : asText(r.messages[0].bytes) };
}
function exact(d, text, wire) {                                // the wire is the drawing, step by step
  const S = levelsOf(d, codes(text)), moves = wire.filter((e, i) => i && e[1] !== wire[i - 1][1]), want = [];
  [...S, d.idle].forEach((v, i) => { if (v !== (i ? S[i - 1] : d.idle)) want.push([i, v]); });
  const t0 = moves.length ? moves[0][0] - want[0][0] * d.slot_ticks * 40 : 0;
  return moves.length === want.length && moves.every((e, i) => e[0] === t0 + want[i][0] * d.slot_ticks * 40 && e[1] === want[i][1]);
}
function ideal(d) {                                            // the wire as the drawing says
  const S = levelsOf(d, codes(d.text)), w = [[0, d.idle]];
  [...S, d.idle].forEach((v, i) => { if (v !== w[w.length - 1][1]) w.push([(i + 1) * d.slot_ticks * 40, v]); });
  return w;
}
for (const e of EXAMPLES) { const x = send(e, e.text); check(e.name + ", on the chip", x.got === e.text && !x.late && exact(e, e.text, x.wire), `reads ${x.got}`); }
const many = Array.from({ length: 3000 }, () => surprise(random, "Jane St."));
check("Surprise me", many.every(d => d.slot_ticks >= shortest(d) && !readWire(ideal(d), d).why && asText(readWire(ideal(d), d).messages[0].bytes) === d.text), `${many.length} drawings, all can be read`);
let right = 0, least = 0;
const drawn = Array.from({ length: 60 }, (_, i) => { const d = surprise(random, pick(["Hello", "Hi", "~ ~", "0123", "Jane St."])); if (i % 2) d.slot_ticks = shortest(d); least += i % 2; return d; });
for (const d of drawn) { const x = send(d, d.text); if (x.got === d.text && !x.late && exact(d, d.text, x.wire)) right++; else console.log("      ", toLink(d), x.got, x.late); }
check("drawings by chance, on the chip", right === drawn.length, `${right} of ${drawn.length} read right, each level at its step, ${least} of them with the shortest step`);
let late = 0;
for (const d of drawn.filter((_, i) => i % 2)) { const x = send({ ...d, slot_ticks: d.slot_ticks - 1 }, d.text, generate(specOf({ ...d, slot_ticks: 99 }, "test")).replace(/ldi r7, 99/, `ldi r7, ${d.slot_ticks - 1}`)); late += x.late; }
check("a step that is one tick shorter", late === least, `the chip says that it is late in ${late} of ${least}`);

// 3. the reader does not take the program at its word: every program with one planted error must not read as the text
const own = EXAMPLES[0], good = generate(specOf(own, "test"));
const errors = {
  "0 and 1 exchanged": t => t.replace("jc one", "jnc one"), "the lowest bit first": t => t.replace("shl r0", "shr r0"), "seven bits": t => t.replace("ldi r1, 8", "ldi r1, 7"),
  "a longer step": t => t.replace("ldi r7, 10", "ldi r7, 13"), "one level the wrong way": t => t.replace(/(one:\n(?:.*\n)*?)        low 0/, "$1        high 0"), "no start": t => t.replace(/        high 0 +; the start/, ""),
  "one step too many in the 0": t => t.replace("        jmp nxt", "        twait\n        jmp nxt"), "a byte left out": t => t.replace("mov r3, r4", "mov r3, r4\n        addi r3, -1"),
};
for (const name in errors) { const t = errors[name](good), x = send(own, "Hello", t); check("planted: " + name, t !== good && x.got !== "Hello", `reads ${x.got}`); }

// 4. drawings that nobody can read: the reader says so, names the reason, and its change of the drawing helps
const base = { idle: 0, slot_ticks: 9, order: "msb", gap_ticks: 0, preamble: [], postamble: [], text: "Hello" };
const cases = [
  ["the same shape", { zero: "10", one: "10" }, /look the same\. Flip a step/], ["1 is two times 0", { zero: "10", one: "1010" }, /^On the wire, 0 0 looks exactly like 1\./],
  ["3 zeros are 2 ones", { zero: "1010", one: "101010" }, /^On the wire, 0 0 0 looks exactly like 1 1\./], ["the line never moves", { zero: "0", one: "00" }, /^On the wire, 0 0 looks exactly like 1\./],
  ["low is 0, high is 1", { zero: "0", one: "1" }, /where it begins/], ["a start that is at rest", { zero: "01", one: "001", preamble: "00" }, /where it begins/],
  ["the pause is the bit, no end", { zero: "10", one: "1000" }, /last bit cannot be told/], ["the same, rest high", { zero: "01", one: "0111", idle: 1 }, /last bit cannot be told/],
];
for (const [name, x, want] of cases) {
  const d = { ...base, ...Object.fromEntries(Object.entries(x).map(([k, v]) => [k, typeof v === "string" ? levels(v) : v])) };
  let said = explain(d, null), read = "no program";
  if (d.zero.join() !== d.one.join()) { const x = send(d, d.text); read = x.got; said = explain(d, x.r); }
  const first = said, did = [];
  let e = d, y = null;
  while (said && did.length < 4) { did.push(said[2]); e = { ...e, ...said[3] }; e.slot_ticks = Math.max(e.slot_ticks, shortest(e)); y = send(e, d.text); said = explain(e, y.r); }
  check("cannot be read: " + name, first && want.test(first.slice(0, 2).filter(Boolean).join(" ")) && ["many", "still", "no program"].includes(read) && y.got === "Hello", `${read}; ${did.join(", ")}: reads ${y && y.got}`);
}
// every drawing of up to three steps: read right, or a reason and a change that helps (levels as drawn, without the chip)
const small = [1, 2, 3].flatMap(k => Array.from({ length: 1 << k }, (_, v) => levels(v.toString(2).padStart(k, "0"))));
let all = 0, clear = 0, wrong = 0;
for (const zero of small) for (const one of small) for (const preamble of [[], [0], [1, 0]]) for (const postamble of [[], [1]]) for (const idle of [0, 1]) {
  let d = { ...base, zero, one, preamble, postamble, idle, text: "Hi" }, tries = 0, r;
  for (; tries < 5; tries++) { r = readWire(ideal(d), d); const why = explain(d, r); if (!r.why && !why) break; if (!why) { tries = 9; break; } d = { ...d, ...why[3] }; }
  all++; clear += !tries;
  if (tries > 4 || asText(r.messages[0].bytes) !== "Hi") { wrong++; if (wrong < 5) console.log("      ", toLink({ ...d, zero, one, preamble, postamble, idle }), r.why); }
}
check("all drawings of up to 3 steps", !wrong, `${all} drawings, ${clear} read at once, the others after the changes that the page offers`);

// 5. links
const back = [...EXAMPLES, ...drawn].filter(d => { const e = fromLink(toLink(d)); return e && Object.keys(e).every(k => String(e[k]) === String(d[k])); }).length;
check("links", back === EXAMPLES.length + drawn.length, `${back} of ${EXAMPLES.length + drawn.length} drawings come back from their link`);
const broken = ["", "#", "#zero=1", toLink(own).replace("zero=1", "zero=2"), toLink(own).replace("Hello", "%"), toLink(own).replace("Hello", "%3Cimg%3E".repeat(9)), toLink(own).replace("step=10", "step=1e9"), toLink(own).replace("rest=0", "rest=2")];
check("broken links", broken.every(x => fromLink(x) === null), `${broken.length} refused`);
console.log(bad ? "FAIL" : "PASS");
process.exit(bad ? 1 : 0);
