// 옮긴 네 파일(device, program, draw, learn)의 시험: 같은 입력에서 Python 원본(examples/by_ear)과 답이 글자 하나까지 같은지, 한 줄을 틀리게 옮긴 판을 알아채는지
// SPDX-License-Identifier: Apache-2.0
"use strict";
// node docs/demo/src/by_ear/test_port.js [device|program|draw|learn ...] [-n N] [--text TEXT]     needs python3
//   N protocols (default 300) of the pilot draw with this text; test_port.py gives the answers of the originals.
//   Then the wrong copies, only with 300 protocols or more: some mistakes show in one protocol of a hundred.
const fs = require("fs"), path = require("path"), { spawn } = require("child_process"), readline = require("readline");
const args = process.argv.slice(2), option = (name, value) => { const i = args.indexOf(name); return i < 0 ? value : args.splice(i, 2)[1]; };
const N = Number(option("-n", 300)), TEXT = option("--text", "test_port");
let bad = 0;
const check = (name, ok, got) => { bad += !ok; console.log(ok ? "ok   " : "WRONG", name.padEnd(46), got); };

// one file, as it is or with places changed: a wrong copy that the comparison must notice
function load(file, ...changes) {
  let text = fs.readFileSync(path.join(__dirname, file), "utf8");
  for (const [from, to] of changes) {
    if (text.split(from).length !== 2) throw new Error(`${file}: ${JSON.stringify(from)} is there ${text.split(from).length - 1} times`);
    text = text.replace(from, () => to);
  }
  const module = { exports: {} };
  new Function("module", text)(module);
  return module.exports;
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// For each file: compare(port, line) gives how many answers it compared and the first that differs; planted are the wrong copies.
const PARTS = {
  device: {
    compare(D, r) {
      const s = r.sheet, heard = (x, changes, levels) => { const a = D.read(s, changes, levels), j = D.judge(s, x, changes, levels); return [a.payload, a.why, j.ok, j.why, j.off]; };
      let n = 1;
      if (!same(Object.entries(D.rest(s)).map(([pin, v]) => [Number(pin), v]), r.rest)) return [n, "rest"];
      for (const [x, damage, ideal, slots, given, changes, end, said] of r.said) {
        const m = D.message(s, Uint8Array.from(x), damage), left = [...given], w = D.send(s, x, 5e6, () => left.shift(), r.jitter, damage);
        n += 4;
        if (!same(m, { changes: ideal, slots })) return [n, `message ${x}`];
        if (!same(w, { changes, end }) || left.length) return [n, `send ${x}`];
        if (!same(heard(x, changes, r.levels), said)) return [n, `read or judge ${x}: ${JSON.stringify(heard(x, changes, r.levels))}, not ${JSON.stringify(said)}`];
      }
      for (const [name, x, changes, levels, said] of r.wrong) {
        n += 2;
        if (!same(heard(x, changes, levels), said)) return [n, `${name}, ${x}: ${JSON.stringify(heard(x, changes, levels))}, not ${JSON.stringify(said)}`];
      }
      return [n, ""];
    },
    planted: [
      ["part === 0.5 && low % 2", "part === 0.5"],
      ["mirror ? i : 7 - i", "7 - i"],
      ["-(check.start + sum(covered)) & 255", "-(check.start + sum(covered)) % 256"],
      ["run = equal ? [1 - b] : []", "run = []"],
      ["-jitter + (jitter + jitter) * random()", "(jitter + jitter) * random()"],
      ["128 >> damage % 8", "1 << damage % 8"],
      ["[...changes].sort((a, b) => a[0] - b[0])", "[...changes]"],
      ["late && mine[0][1] === pins[1] ? 1 : 0", "0"],
      ["last || s[1] === n", "s[1] === n"],
      ["worst > 0.25 + 1e-9", "worst > 0.5"],
    ],
  },
  draw: {
    compare(D, r) {
      const number = Number(r.id.slice(1));
      if (D.drawn === undefined) D.drawn = D.pilot(TEXT, N);
      if (!same(D.drawn[number - 1], r.protocol)) return [1, `${JSON.stringify(D.drawn[number - 1])}, not ${JSON.stringify(r.protocol)}`];
      const left = [...r.given];
      if (!same(D.sheet(() => left.shift()), r.sheet) || left.length) return [2, `the sheet of random(), not ${JSON.stringify(r.sheet)}`];
      return [2, ""];
    },
    planted: [
      ["all - all % m", "all"],
      ["(top + 1) / 2) + 1", "(top + 1) / 2)"],
      ["d.oneOf([false, true])", "d.oneOf([true, false])"],
      ["own.on === 0 ? [\"equal\", \"ones\"] : [\"equal\"]", "code === \"toggle\" ? [\"equal\", \"ones\"] : [\"equal\"]"],
      ["(zeroToo ? 0 : 1, 4)", "(1, 4)"],
      ["while (seen.has(x)) x = payload();", ""],
      ["values.splice(this.below(values.length), 1)[0]", "values[this.below(values.length)]"],
      ["Number(x.toFixed(1))", "Math.floor(x * 10) / 10"],
    ],
  },
  program: {
    compare(P, r) {
      const make = (f, sheet) => { try { return f(sheet); } catch (e) { return "ValueError: " + e.message; } };
      let n = 0;
      for (const [sheet, ...texts] of r.programs) for (const [i, name] of ["speak", "understand"].entries()) {
        const mine = make(P[name], sheet).split("\n"), want = texts[i].split("\n"), k = mine.findIndex((l, j) => l !== want[j]);
        n++;
        if (k >= 0 || mine.length !== want.length) return [n, `${name} ${JSON.stringify(sheet)}, line ${k}: ${mine[k]}, not ${want[k]}`];
      }
      return [n, ""];
    },
    planted: [
      ["const float = x => Number.isInteger(x) ? x + \".0\" : String(x);", "const float = String;"],
      ["part === 0.5 && low % 2", "part === 0.5"],
      [": v << 16 - width", ": v"],
      ["pairs.length > 1 &&", "pairs.length > 0 &&"],
      ["(parity === \"odd\") !== inverted(sheet)", "parity === \"odd\""],
      ["`ldi  r3, ${stuff.after + 1}`", "`ldi  r3, ${stuff.after}`"],
      ["(longest + 1) * ticks / 2 ** pre > 255", "(longest + 1) * ticks / 2 ** pre >= 255.5"],
      ["(sel && sheet.select.active ? sel : 0)", "sel"],
      ["y % 1 === 0.5 ? (round(y) / 10 ** n).toFixed(n) : x.toFixed(n)", "false ? \"\" : x.toFixed(n)"],
      ["30500, \"slot_ns\"", "30000, \"slot_ns\""],
    ],
  },
  learn: {
    // these are compared one by one: a lesson seldom shows a mistake in them
    open: [["return { learn, describe };", "return { learn, describe, round, fixed, general, repr, probes, starts, doubt, test };"],
      ["class Unsure", "const test = { endless: false };\n  class Unsure"], ["[1] * end < 0.03", "[1] * (test.endless ? Infinity : end) < 0.03"]],
    compare(L, r) {
      for (const [x, ...said] of r.numbers) if (!same([L.round(x), L.fixed(x, 1), L.general(x)], said)) return [1, `${x}: ${[L.round(x), L.fixed(x, 1), L.general(x)]}, not ${said}`];
      for (const [sheet, text, lines] of r.sheets) {
        if (!same(L.describe(sheet), lines)) return [1, `${JSON.stringify(L.describe(sheet))}, not ${JSON.stringify(lines)}`];
        const { slot_ns, ...rest } = sheet;
        if (L.repr(rest) !== text) return [1, `${L.repr(rest)}, not ${text}`];
      }
      for (const [runs, code, said] of r.starts) if (!same(L.starts(runs, code), said)) return [1, `starts of ${JSON.stringify(runs)}: ${JSON.stringify(L.starts(runs, code))}, not ${JSON.stringify(said)}`];
      for (const [x, crowd, slot, prescale, jitter, said] of r.doubts) {                       // ** of C and of JavaScript may differ in the last digit
        const d = Math.min(L.doubt(x, crowd, slot, prescale, jitter), 1e9);
        if (Math.abs(d / said - 1) > 1e-12) return [1, `doubt ${d}, not ${said}`];
      }
      if (!same(L.probes([r.sheets[0][0], { mask: 7 }]), r.probes)) return [1, "the payloads that tell sheets apart"];
      const left = [...r.asked];
      const hear = (i, prescale) => {
        const [message, step, text, trigger, full] = left.shift() || [];
        if (i !== message || prescale !== step) throw new Error(`asks for message ${i} with time step ${prescale}, not ${message} with ${step}`);
        const b = text.match(/../g).map(x => parseInt(x, 16));
        return { entries: b.filter((_, k) => k % 2 === 0).map((pins, k) => [pins, b[2 * k + 1]]), trigger, prescale, full };
      };
      let got;
      L.test.endless = r.endless;
      try { got = L.learn(hear, r.told.map(x => Uint8Array.from(x))); } catch (e) { return [1, String(e.stack)]; }
      if (left.length) return [1, `${left.length} records were not asked for`];
      return [r.numbers.length + 2 * r.sheets.length + r.starts.length + r.doubts.length + r.asked.length + 3, same(got, { sheet: r.learned, notes: r.notes }) ? "" : `${JSON.stringify(got)}, not ${JSON.stringify([r.learned, r.notes])}`];
    },
    planted: [
      ["part === 0.5 && low % 2", "part === 0.5"],
      ["return String(Number(fixed(x, n)));", "return fixed(x, n);"],
      ["v ? \"True\" : \"False\"", "String(v)"],
      ["1566083941, -i", "1566083941, i"],
      [", takes the low bit first", ", takes the high bit first"],
      ["dt * step + 1", "dt * step"],
      ["t0 - now[0][0] < SKEW + step", "t0 - now[0][0] < step"],
      ["Math.floor(Math.trunc(gaps[k]) / (256 << prescale))", "gaps[k] / (256 << prescale)"],
      ["ticks > 2 ? ticks - 1 : square(ticks) / 4", "square(ticks) / 4"],
      ["[...order, ...order, ...order]", "order"],
      ["run = equals ? 1 : 0;\n      } else {", "run = 0;\n      } else {"],
      ["Math.min(8, second) + 1", "Math.min(8, second)"],
      ["[4, 6, 8, 10, 12].includes(ones)", "ones > 1"],
      ["[\"negsum\", values.map((v, i) => -v - sum(covered[i]) & 255)]", "[\"negsum\", values.map((v, i) => (-v - sum(covered[i])) % 256)]"],
      ["1 << Math.min(size(f) - 1, 12)", "1"],
      ["0x101n", "0x100n"],
      ["mirror ? mirrored(Number(xorout), width) : Number(xorout)", "Number(xorout)"],
      ["x[k] < y[k] ? -1 : 1", "x[k] < y[k] ? 1 : -1"],
    ],
  },
};

function lines(part, each) {                                   // the answers of the original, line by line
  return new Promise((done, fail) => {
    const p = spawn("python3", [path.join(__dirname, "test_port.py"), part, N, TEXT], { stdio: ["ignore", "pipe", "inherit"] });
    let count = 0;
    readline.createInterface({ input: p.stdout }).on("line", l => { count++; each(JSON.parse(l)); }).on("close", () => done(count));
    p.on("error", fail).on("exit", code => { if (code) fail(new Error(`test_port.py ${part} ended with ${code}`)); });
  });
}
async function main() {
  for (const part of args.length ? args : Object.keys(PARTS)) {
    const { compare } = PARTS[part], open = PARTS[part].open || [], port = load(part + ".js", ...open), again = load(part + ".js", ...open);
    const planted = N < 300 ? [] : PARTS[part].planted, wrong = planted.map(change => load(part + ".js", ...open, change));
    const noticed = planted.map(() => ""), differ = [];
    let answers = 0;
    const count = await lines(part, r => {
      const [n, why] = compare(port, r);
      answers += n;
      if (why) differ.push(`${r.id} ${r.shape}: ${why}`);
      if (!why && compare(again, r)[1]) differ.push(`${r.id}: the comparison itself changes the input`);          // else every planted copy would look noticed
      wrong.forEach((w, i) => { if (!noticed[i]) { let why; try { why = compare(w, r)[1]; } catch (e) { why = String(e); } if (why) noticed[i] = r.id; } });
    });
    differ.slice(0, 5).forEach(d => console.log("      ", d.slice(0, 600)));
    check(`${part}.js like ${part}.py`, count === N && !differ.length, `${count - differ.length} of ${N} protocols, ${answers} answers the same`);
    planted.forEach(([from, to], i) => check(`  ${part}.js with ${to.replace(/\s+/g, " ").trim().slice(0, 34) || "a part left out"}`, noticed[i], noticed[i] ? `noticed at ${noticed[i]}` : `NOT noticed: ${from} -> ${to}`));
  }
  console.log(bad ? `${bad} WRONG` : "ALL RIGHT");
  process.exitCode = bad ? 1 : 0;
}
main();
