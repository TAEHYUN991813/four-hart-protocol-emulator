// 시뮬레이션 기록(rec.v)을 시연용으로 줄이고, 같은 기록을 sigrok-cli 로 읽어 recordings.js 를 만드는 도구
"use strict";
// node docs/demo/src/protocols/make.js <folder> [id ...]        needs sigrok-cli 0.7.2 (libsigrokdecode 0.5.3)
// <folder>/<id>/rec.txt comes from record.sh. Without an id all rows of catalog.js are made again.
const fs = require("fs"), os = require("os"), path = require("path"), { execFileSync, spawnSync } = require("child_process");
const text = f => fs.readFileSync(path.join(__dirname, f), "utf8");
const { ROWS, LETTERS, transfers, changes, levels } = new Function(text("catalog.js") + text("play.js") + ";return { ROWS, LETTERS, transfers, changes, levels };")();
const OUT = path.join(__dirname, "recordings.js"), [dir, ...ids] = process.argv.slice(2);
const HEAD = "// 시연 쪽이 칩에 넣는 입력과 견줄 출력, sigrok 이 읽은 글 (make.js 가 만듦, 고치지 말 것)\n\"use strict\";\nconst RECORDINGS = {\n";

function pack(row) {                                           // rec.txt -> the lists of play.js, cut after row.until (us)
  const list = { ui: [], other: [], chip: [] }, last = { ui: 2, other: 0, chip: 0 };
  let end = 0, rst = 0;
  for (const line of fs.readFileSync(path.join(dir, row.id, "rec.txt"), "utf8").trim().split("\n")) {
    const w = line.split(" "), k = +w[0], hex = i => parseInt(w[i], 16);
    if (row.until && k > row.until * 100) { end = row.until * 100; break; }
    end = k;
    if (w[1] === "1" ? !rst : rst) { if (rst) throw Error(`${row.id}: a second reset at ${k}`); rst = k; }
    const now = { ui: hex(2), other: hex(3) << 8 | hex(4) & hex(3), chip: hex(5) << 16 | hex(7) << 8 | hex(6) };
    for (const n in now) if (now[n] !== last[n]) { list[n].push([k, now[n], now[n] ^ last[n]]); last[n] = now[n]; }
  }
  // the changes of ui_in as transfers; the recording ends before the first one that is not whole or not regular
  const ui = list.ui, first = ui.findIndex(e => e[1] & 1), link = ui[first + 1][0] - ui[first][0], host = [];
  let at = 0, start = 0, sck = 0, bits = [], was = "";
  for (const [k, v, flips] of ui) {
    if (flips & 1 && v & 1) { if (!bits.length) sck = k; bits.push(v >> 2 & 1); }
    if (flips & 2 && !(v & 2)) { start = k; bits = []; }
    if (flips & 2 && v & 2) {
      const early = 2 * link - (sck - start);
      if (start < at || bits.length % 8 || early & ~3 || k - sck !== (3 * bits.length - 1) * link) break;
      const hex = bits.join("").match(/.{8}/g).map(b => parseInt(b, 2).toString(16).padStart(2, "0").toUpperCase()).join("");
      host.push((start - at).toString(36) + "'".repeat(early) + (hex === was ? "=" : ":" + hex));
      was = hex; at = k + link; start = 0;
    }
  }
  if (start) end = Math.min(end, start - 1);
  const pack = l => { let k = 0; return l.filter(e => e[0] <= end).map(([t, , flips]) => { const s = (t - k).toString(36) + [...LETTERS].filter((_, b) => flips >> b & 1).join(""); k = t; return s; }).join(""); };
  const fold = s => s.replace(/(.{3,400}?)\1{3,}/g, (all, part) => `(${all.length / part.length}*${part})`);
  const rec = { end, rst, link, host: fold(host.join(" ")), other: fold(pack(list.other)), chip: fold(pack(list.chip)) };
  const same = (a, b) => a.length === b.length && a.every((e, i) => e[0] === b[i][0] && e[1] === b[i][1]);
  for (const [n, back] of [["ui", transfers(rec.host, link)], ["other", changes(rec.other)], ["chip", changes(rec.chip)]])
    if (!same(back, list[n].filter(e => e[0] <= end))) throw Error(`${row.id}: ${n} cannot be written as a list`);
  return rec;
}

function wires(rec) {                                          // [half clock, levels of P0 to P7], as on the tape of a run
  const all = [...changes(rec.other).map(e => [e[0] + 1, 0, e[1]]), ...changes(rec.chip).map(e => [e[0], 1, e[1]])].sort((a, b) => a[0] - b[0]);
  const now = [0, 0], out = [[0, 255]];
  all.forEach(([k, side, v], i) => {
    now[side] = v;
    if (all[i + 1] && all[i + 1][0] === k) return;
    const bus = levels(now[1], now[0]) & 255;
    if (bus !== out[out.length - 1][1]) out.push([k, bus]);
  });
  return out;
}

function sigrok(row, rec) {                                    // the boxes under the wires: a list for each entry of row.show
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "sigrok"));
  try {
    const vcd = path.join(tmp, "pins.vcd"), pins = [0, 1, 2, 3, 4, 5, 6, 7], t0 = Math.round((row.from || 0) * 100), every = row.every || 1, unit = 10 * every * (row.slower || 1);
    const all = wires(rec), from = all.filter(e => e[0] <= t0).pop()[1], list = [[t0, from], ...all.filter(e => e[0] > t0)], at = k => Math.ceil((k - t0) / every);
    let was = ~from, s = `$timescale ${unit % 1000 ? `${unit} ns` : `${unit / 1000} us`} $end\n$scope module chip $end\n` + pins.map(p => `$var wire 1 ${p} p${p} $end\n`).join("") + "$upscope $end\n$enddefinitions $end\n";
    for (const [k, bus] of list) { s += `#${at(k)}\n` + pins.filter(p => (was ^ bus) >> p & 1).map(p => `${bus >> p & 1}${p}\n`).join(""); was = bus; }
    fs.writeFileSync(vcd, s + `#${at(rec.end + (row.wait || 0))}\n`);
    let input = ["-i", vcd, "-I", "vcd"];
    if (row.srzip) { const sr = path.join(tmp, "pins.sr"); execFileSync("sigrok-cli", [...input, "-O", "srzip", "-o", sr]); input = ["-i", sr]; }
    return row.show.map(classes => {
      const { status, signal, stdout: out } = spawnSync("sigrok-cli", ["-l", "4", ...input, "-P", row.sigrok, "-A", classes, "--protocol-decoder-samplenum"], { encoding: "utf8", maxBuffer: 1 << 28 });
      if (status !== 0 && !(row.aborts && signal === "SIGABRT")) throw Error(`${row.id}: sigrok-cli ended with ${signal || status}`);
      const boxes = [...out.matchAll(/^(\d+)-(\d+) [\w-]+: ([^"\n]*?):? ?(".*")$/gm)].map(m => [+m[1] * every + t0, +m[2] * every + t0, ...m[4].slice(1, -1).split('" "')]);
      return boxes.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    });
  } finally { fs.rmSync(tmp, { recursive: true }); }
}

module.exports = { pack, sigrok, wires };
if (require.main === module) {
  const all = fs.existsSync(OUT) ? new Function(fs.readFileSync(OUT, "utf8") + ";return RECORDINGS;")() : {};
  for (const row of ROWS) if (!ids.length || ids.includes(row.id)) {
    const rec = pack(row);
    rec.read = sigrok(row, rec);
    all[row.id] = rec;
    console.log(row.id, `${rec.end / 100} us,`, rec.read.map(b => b.length).join(" + "), "boxes,", JSON.stringify(rec).length, "bytes");
  }
  fs.writeFileSync(OUT, HEAD + ROWS.filter(r => all[r.id]).map(r => `${r.id}: ${JSON.stringify(all[r.id])},\n`).join("") + "};\n");
}
