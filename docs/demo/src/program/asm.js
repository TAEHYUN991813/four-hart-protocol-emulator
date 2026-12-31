// tools/peasm.py 를 그대로 옮긴 어셈블러: 브라우저의 프로그램 시연이 쓰고, node docs/demo/src/program/test.js 가 원본과 견줌
"use strict";
// The assembler of tools/peasm.py in JavaScript. test.js compares the two on every firmware file.
// One thing is added: an ending that an instruction does not have (shout.lbs) is an error. tools/check_suffixes.py does the same check for files.
const { assemble, AsmError } = (() => {
  const PROG_WORDS = 1024, SEG = 512;
  const SYS = { nop: 0, halt: 1, twait: 2, capon: 5, capoff: 6, rxarm: 8, rxwait: 10 }, SYS_PELSEL = 7;
  const SYS_RD = { tgeth: 3, tgetl: 4, txframe: 9, rxbytes: 11 };
  const ALIAS = { erxon: "rxarm", erxw: "rxwait", etx: "txframe", erxl: "rxbytes", sur: "pbread", suw: "pbwrite" };
  const ALU = { mov: 0, add: 1, sub: 2, and: 3, or: 4, xor: 5, shl: 6, shr: 7 };
  const BR = { jmp: 0, jz: 1, jnz: 2, jc: 3, jnc: 4, call: 5 }, INVERT = { jz: "jnz", jnz: "jz", jc: "jnc", jnc: "jc" };
  const PIN_REG = { rdp: 3, wrp: 4, woe: 5, gpo: 6, gpi: 7 };
  const CRC_RR = { crcset: 2, crcpoly: 3 }, CRC_RD = { crcgh: 4, crcgl: 5 };
  const ALU_C = { adc: 1, sbc: 2 }, ROT_C = { rlc: 6, rrc: 7 }, PEL_BYTES = { frac: 1, int: 2, hi: 3 };
  const TICK = { tfn: 0x28, tfk: 0x68, tfm: 0xA8 };
  // the endings of each instruction; an instruction that is not here takes none
  const ENDS = {
    twait: "t f f.nb", low: "h", high: "h", rel: "h", wrp: "h", woe: "h", shout: "lsb od h", shin: "lsb", crc: "lsb", waitp: "to frz", waitp2: "to frz",
    waite: "to frz", waitm: "ne to frz", rxb: "nb", txb: "nb", rxp: "nb", txp: "nb", pbread: "nb", pbwrite: "nb", dlyr: "cal", pelsel: "oe",
  };
  const PLAIN = "djnz ret ljmp lcall ldi addi cmpi cmp test ldx stx ld st dlyw pelper tset tsetr plaunch plaunchr cpc par jtab tpre evs evc";
  const SU_REGS = {};
  ("ctrl pins pin2 clkc divi divk divm divh w00 w01 w10 w11 lvl len stuf smp txd txo rxw rxd stat flag sync cmd").split(" ").forEach((n, i) => { SU_REGS[n] = i; });
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  class AsmError extends Error {}
  const fail = m => { throw new AsmError(m); };
  const KNOWN = new Set([...Object.keys(ENDS), ...PLAIN.split(" "), ...[SYS, SYS_RD, ALU, BR, PIN_REG, CRC_RR, CRC_RD, ALU_C, ROT_C, TICK].flatMap(o => Object.keys(o))]);
  function endings(m, name, given) {                             // tools/peasm.py drops an ending that it does not know; here it is an error
    const ends = has(ENDS, m) ? ENDS[m].split(" ") : [], single = ends.filter(e => !e.includes("."));
    const bad = given.find(e => !ends.some(x => x.split(".").includes(e)));
    const list = ends.map(e => "." + e), all = list.length > 1 ? list.slice(0, -1).join(", ") + " and " + list[list.length - 1] : list[0];
    if (bad !== undefined) {
      const near = single.find(e => [...e].sort().join() === [...bad].sort().join());
      fail(`${name} has no ending .${bad}${near ? `, did you mean .${near}?` : ""} (${name} takes ${all || "no ending"})`);
    }
    if (m === "twait" && given.length && !ends.includes([...new Set(given)].sort().join("."))) fail(`twait takes one of ${all}, not .${given.join(".")}`);
  }

  function reg(t) { const m = /^r([0-7])$/.exec(t.toLowerCase()); return m ? +m[1] : fail(`bad register '${t}'`); }
  const isChar = t => t.length === 3 && t[0] === "'" && t[2] === "'";
  function int(t) {                                              // a number as Python's int(t, 0) takes it
    const m = /^([+-]?)(0x_?[0-9a-f](?:_?[0-9a-f])*|0b_?[01](?:_?[01])*|0o_?[0-7](?:_?[0-7])*|0(?:_?0)*|[1-9](?:_?[0-9])*)$/i.exec(t);
    return m ? (m[1] === "-" ? -1 : 1) * Number(m[2].replace(/_/g, "")) : null;
  }
  function value(t, syms) {
    t = t.trim();
    if (t.includes("+") && !isChar(t)) return t.split("+").reduce((a, x) => a + value(x, syms), 0);
    if (syms.has(t)) return syms.get(t);
    if (isChar(t)) return t.charCodeAt(1);
    const v = int(t);
    return v === null ? fail(`unknown symbol '${t}'`) : v;
  }
  const rng = (v, lo, hi, what) => v >= lo && v <= hi ? v : fail(`${what} ${v} out of range ${lo}..${hi}`);
  const seg = a => Math.floor(a / SEG);
  function split(line) { const i = line.indexOf(" "); return i < 0 ? [line, ""] : [line.slice(0, i), line.slice(i + 1)]; }

  function far(line, syms, pc) {                                 // 2 words for a conditional branch to the other segment, else 1
    const [head, rest] = split(line), m = head.toLowerCase().split(".")[0];
    if (has(INVERT, m) && rest.trim()) {
      let t;
      try { t = value(rest.trim(), syms); } catch (e) { if (e instanceof AsmError) return 1; throw e; }
      return seg(t) !== seg(pc) ? 2 : 1;
    }
    return 1;
  }

  function encode(line, syms, pc) {
    const [head, rest] = split(line), parts = head.toLowerCase().split(".");
    const m = has(ALIAS, parts[0]) ? ALIAS[parts[0]] : parts[0], f = new Set(parts.slice(1));
    const a = rest.trim() ? rest.split(",").map(x => x.trim()) : [];
    if (KNOWN.has(m)) endings(m, parts[0], parts.slice(1));
    const need = n => a.length === n || fail(`${m} takes ${n} operand(s)`);
    const pin = t => rng(value(t, syms), 0, 7, "pin"), addr = t => rng(value(t, syms), 0, PROG_WORDS - 1, "address");
    const imm = t => rng(value(t, syms), -128, 255, "immediate") & 0xFF, bit = (t, what) => rng(value(t, syms), 0, 1, what);
    const on = (flag, v) => f.has(flag) ? v : 0;
    if (m === "twait" && f.has("t")) { need(1); return 0x0802 | pin(a[0]) << 8; }
    if (m === "twait" && f.has("f")) { need(0); return 0xF0E8 | on("nb", 1); }
    if (has(SYS, m)) { need(0); return SYS[m]; }
    if (has(SYS_RD, m)) { need(1); return reg(a[0]) << 9 | SYS_RD[m]; }
    if (m === "ldi" || m === "addi" || m === "cmpi") { need(2); return { ldi: 0x1000, addi: 0x2000, cmpi: 0x3000 }[m] | reg(a[0]) << 9 | imm(a[1]); }
    if (m === "shl" || m === "shr") { need(1); return 0x4000 | reg(a[0]) << 9 | ALU[m]; }
    if (has(ALU, m)) { need(2); return 0x4000 | reg(a[0]) << 9 | reg(a[1]) << 6 | ALU[m]; }
    if (m === "cmp" || m === "test") { need(2); return 0x4008 | reg(a[0]) << 9 | reg(a[1]) << 6 | (m === "cmp" ? 2 : 3); }
    if (m === "ljmp" || m === "lcall") { need(1); return (m === "lcall" ? 0xFC00 : 0xF800) | addr(a[0]); }
    if (has(BR, m)) {
      need(1);
      const t = addr(a[0]);
      if (seg(t) !== seg(pc)) {
        if (m === "jmp" || m === "call") return (m === "call" ? 0xFC00 : 0xF800) | t;
        if (seg(pc + 2) !== seg(pc)) fail(`${m} at word ${pc} to the other segment needs two words here`);
        return [0x5000 | BR[INVERT[m]] << 9 | (pc + 2) % SEG, 0xF800 | t];
      }
      return 0x5000 | BR[m] << 9 | t % SEG;
    }
    if (m === "ret") { need(0); return 0x5000 | 6 << 9; }
    if (m === "djnz") {
      need(2);
      const r = reg(a[0]), t = addr(a[1]);
      if (seg(t) !== seg(pc)) fail(`djnz target ${t} is in another segment than word ${pc}`);
      return 0x6000 | r << 9 | t % SEG;
    }
    if (m === "ldx" || m === "stx") {
      need(2);
      const mm = /^(.+):\s*\[\s*(r[0-7])\s*\]$/i.exec(a[1].trim()) || fail(`${m} takes rd, page:[ra]`);
      const page = rng(value(mm[1], syms), 0, 3, "page");
      return 0xF000 | reg(a[0]) << 8 | (m === "stx" ? 0x80 : 0) | page << 5 | reg(mm[2]);
    }
    if (has(TICK, m)) { need(2); return 0xF000 | TICK[m] | reg(a[0]) << 8 | reg(a[1]); }
    if (m === "pbread" || m === "pbwrite") {
      need(2);
      const t = m === "pbread" ? a[1] : a[0], r = reg(m === "pbread" ? a[0] : a[1]);
      const sel = rng(!syms.has(t) && has(SU_REGS, t.toLowerCase()) ? SU_REGS[t.toLowerCase()] : value(t, syms), 0, 31, "shift unit register");
      return 0xF010 | r << 8 | (m === "pbwrite" ? 0x80 : 0) | on("nb", 0x40) | sel >> 4 << 5 | sel & 15;
    }
    if (m === "dlyw") { need(2); return 0xF088 | reg(a[1]) << 8 | rng(value(a[0], syms), 0, 7, "delay line register"); }
    if (m === "dlyr") {
      if (f.has("cal")) { need(1); return 0xF048 | reg(a[0]) << 8; }
      need(2);
      return 0xF008 | reg(a[0]) << 8 | rng(value(a[1], syms), 0, 7, "delay line register");
    }
    if (m === "pelper") {
      need(2);
      if (!has(PEL_BYTES, a[1].toLowerCase())) fail(`pelper reads frac, int or hi, not ${a[1]}`);
      return 0xF048 | reg(a[0]) << 8 | PEL_BYTES[a[1].toLowerCase()];
    }
    if (m === "low" || m === "high" || m === "rel") { need(1); return 0x7000 | pin(a[0]) << 6 | { low: 0, high: 1, rel: 3 }[m] | on("h", 0x200); }
    if (m === "shout") { need(2); return 0x7000 | reg(a[0]) << 9 | pin(a[1]) << 6 | 1 << 3 | on("lsb", 4) | on("od", 2) | on("h", 1); }
    if (m === "shin") { need(2); return 0x7000 | reg(a[0]) << 9 | pin(a[1]) << 6 | 2 << 3 | on("lsb", 4); }
    if (has(PIN_REG, m)) {
      need(1);
      return 0x7000 | reg(a[0]) << 9 | PIN_REG[m] << 3 | on("h", 1);
    }
    if (m === "waitp") { need(2); return 0x8000 | pin(a[0]) << 6 | bit(a[1], "level") | on("to", 2) | on("frz", 4); }
    if (m === "waitm") { need(2); return 0x8008 | reg(a[0]) << 9 | reg(a[1]) << 6 | on("ne", 1) | on("to", 2) | on("frz", 4); }
    if (m === "waite") { need(1); return 0x8028 | reg(a[0]) << 9 | on("to", 2) | on("frz", 4); }
    if (m === "evs" || m === "evc") { need(1); return (m === "evs" ? 0x000D : 0x000E) | rng(value(a[0], syms), 4, 7, "event flag") << 8; }
    if (m === "waitp2") { need(4); return 0x8020 | pin(a[2]) << 9 | pin(a[0]) << 6 | bit(a[3], "level") << 4 | bit(a[1], "level") | on("to", 2) | on("frz", 4); }
    if (m === "tset") { need(1); return 0x9000 | rng(value(a[0], syms), 0, 0xFFF, "period"); }
    if (m === "tsetr") { need(2); return 0xA000 | reg(a[0]) << 9 | reg(a[1]) << 6; }
    if (["rxb", "txb", "rxp", "txp"].includes(m)) { need(1); return 0xB000 | reg(a[0]) << 9 | (m[0] === "t" ? 1 : 0) | on("nb", 2) | (m[2] === "p" ? 4 : 0); }
    if (m === "plaunch") { need(3); const off = rng(value(a[2], syms), -64, 63, "offset") & 0x7F; return 0xC000 | pin(a[0]) << 9 | bit(a[1], "value") << 8 | off; }
    if (m === "plaunchr") { need(3); return 0xC000 | pin(a[0]) << 9 | bit(a[1], "value") << 8 | 0x80 | reg(a[2]); }
    if (m === "ld" || m === "st") {
      need(2);
      const op = 0xD000 | reg(a[0]) << 9 | (m === "st" ? 0x100 : 0);
      if (a[1].startsWith("[") && a[1].endsWith("]")) return op | 0x80 | reg(a[1].slice(1, -1).trim());
      return op | rng(value(a[1], syms), 0, 127, "data address");
    }
    if (m === "crc") { need(2); return 0xE000 | reg(a[0]) << 9 | on("lsb", 8) | rng(value(a[1], syms), 1, 8, "bit count") - 1; }
    if (has(CRC_RR, m)) { need(2); return 0xE000 | reg(a[0]) << 9 | reg(a[1]) << 6 | CRC_RR[m] << 3; }
    if (has(CRC_RD, m)) { need(1); return 0xE000 | reg(a[0]) << 9 | CRC_RD[m] << 3; }
    if (m === "pelsel") { need(2); return pin(a[0]) << 6 | bit(a[1], "polarity") << 5 | on("oe", 0x10) | SYS_PELSEL; }
    if (has(ALU_C, m)) { need(2); return 0x4010 | reg(a[0]) << 9 | reg(a[1]) << 6 | ALU_C[m]; }
    if (m === "cpc") { need(2); return 0x401A | reg(a[0]) << 9 | reg(a[1]) << 6; }
    if (has(ROT_C, m)) { need(1); return 0x4010 | reg(a[0]) << 9 | ROT_C[m]; }
    if (m === "par") { if (a.length !== 1 && a.length !== 2) fail("par takes 1 or 2 operands"); return 0x401B | reg(a[0]) << 9 | reg(a[a.length - 1]) << 6; }
    if (m === "jtab") { need(1); return 0x5000 | 7 << 9 | reg(a[0]) << 6; }
    if (m === "tpre") { need(1); return 0x000C | rng(value(a[0], syms), 0, 7, "prescale") << 4; }
    return fail(`unknown instruction '${m}'`);
  }

  function assemble(text) {                                      // { words, labels, lines }: lines[k] is the source line of word k
    const syms = new Map(), items = [], equLine = {}, seen = new Set();
    const at = (n, g) => { try { return g(); } catch (e) { if (e instanceof AsmError) { e.message = `line ${n}: ${e.message}`; e.line = n; } throw e; } };
    text.split(/\r\n|\r|\n/).forEach((raw, i) => {
      const n = i + 1;
      let line = raw.split(";")[0].trim();
      if (!line) return;
      let m = /^\.equ\s+(\w+)\s*,\s*(.+)$/.exec(line);
      if (m) return at(n, () => {
        const v = has(equLine, m[1]) || !syms.has(m[1]) ? value(m[2], syms) : 0;
        if (has(equLine, m[1]) && v !== syms.get(m[1])) fail(`.equ '${m[1]}' redefined with another value (first at line ${equLine[m[1]]})`);
        if (!has(equLine, m[1])) equLine[m[1]] = n;
        if (!syms.has(m[1])) syms.set(m[1], v);
      });
      m = /^\.org\s+(.+)$/.exec(line);
      if (m) return at(n, () => items.push({ org: value(m[1], syms), n }));
      m = /^(\w+):\s*(.*)/.exec(line);
      if (m) {
        if (seen.has(m[1])) at(n, () => fail(`label '${m[1]}' defined twice`));
        seen.add(m[1]); items.push({ label: m[1] }); line = m[2];
      }
      if (line) items.push({ n, line, size: 1 });
    });
    let labels, pc;
    for (let round = 0; round < 16; round++) {                   // a far conditional branch takes two words, which moves labels
      labels = {}; pc = 0;
      for (const it of items) {
        if ("org" in it) { if (it.org < pc) at(it.n, () => fail(`.org ${it.org} is below word ${pc}`)); pc = it.org; }
        else if ("label" in it) labels[it.label] = pc;
        else { it.at = pc; pc += it.size; }
      }
      const s2 = new Map(syms);
      for (const k in labels) s2.set(k, labels[k]);
      let same = true;
      for (const it of items) if (it.line) { const s = far(it.line, s2, it.at); if (s !== it.size) { it.size = s; same = false; } }
      if (same) break;
    }
    for (const k in labels) syms.set(k, labels[k]);
    if (pc > PROG_WORDS) fail(`program has ${pc} words, limit is ${PROG_WORDS}`);
    const words = new Array(pc).fill(0), lines = new Array(pc).fill(0);
    for (const it of items) if (it.line) {
      const w = at(it.n, () => encode(it.line, syms, it.at));
      (Array.isArray(w) ? w : [w]).forEach((x, k) => { words[it.at + k] = x; lines[it.at + k] = it.n; });
    }
    for (let b = SEG - 1; b < PROG_WORDS - 1; b += SEG)
      if (lines[b] && lines[b + 1]) fail(`code runs from word ${b} into word ${b + 1}: the PC wraps to the start of its segment there (end the segment with a jump, then .org ${b + 1})`);
    return { words, labels, lines };
  }
  return { assemble, AsmError };
})();
if (typeof module !== "undefined") module.exports = { assemble, AsmError };
