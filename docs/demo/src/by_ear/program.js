// examples/by_ear/program.py 를 옮긴 프로그램 만들개: 규칙(sheet) 하나로 그 프로토콜만 말하고 알아듣는 칩 어셈블리 두 개를 만들며, test_port.js 가 원본과 글자 하나까지 견줌
// SPDX-License-Identifier: Apache-2.0
"use strict";
// The generator of examples/by_ear/program.py in JavaScript: the same text, comments included, or an Error with the same words.
// In a page this script makes the constant Program, in Node it is a module.
//   Program.speak(sheet)       for core 0: takes n and n payload bytes from the host, sends the message, answers n
//   Program.understand(sheet)  for core 1: answers every message on the wires with a status, n and n payload bytes;
//                              status 0 = right, 1 = the check or a parity bit is wrong, 2 = not a message (n = 0)
// How the programs work is told in program.py.
const Program = (() => {
  const QUIET_SLOTS = 48;                                      // silence after a message of speak; the rules ask for 40
  function round(x) {                                          // Python rounds a half to the even number
    const low = Math.floor(x), part = x - low;
    return part > 0.5 || part === 0.5 && low % 2 ? low + 1 : low;
  }
  function fixed(x, n) {                                       // f"{x:.nf}", x >= 0: also here a half goes to the even digit
    const y = x * 10 ** n;
    return Number.isInteger(x * 2 ** (n + 1)) && y % 1 === 0.5 ? (round(y) / 10 ** n).toFixed(n) : x.toFixed(n);
  }
  const float = x => Number.isInteger(x) ? x + ".0" : String(x);               // Python writes 1000.0
  const hex = v => "0x" + v.toString(16).toUpperCase().padStart(2, "0");
  const mirrored = (v, width) => parseInt([...v.toString(2).padStart(width, "0")].reverse().join(""), 2);

  function text(title, sheet) {                                // the lines of a program: a(code, note), a.label(name, note), a.part(note)
    const wires = sheet.pins.slice(0, 3).map((pin, i) => `${["data", "clock", "select"][i]} P${pin}`).join(", ");
    const lines = [`; ${title}`, `; code ${sheet.code}, one slot ${float(sheet.slot_ns)} ns, ${wires}`];
    const a = (code, note = "") => { lines.push(note ? `        ${code.padEnd(28)}; ${note}` : `        ${code}`); };
    a.label = (name, note = "") => { lines.push(`${name}:` + (note ? " ".repeat(35 - name.length) + `; ${note}` : "")); };
    a.part = note => { lines.push("", `; ${note}`); };
    a.text = () => lines.join("\n") + "\n";
    return a;
  }

  const checkBytes = sheet => sheet.check === "none" ? 0 : sheet.check.kind === "crc16" ? 2 : 1;
  const beforePayload = sheet => sheet.head.length + (sheet.length !== "none");
  // true if the wire is low for a 1 (for halves: in the first half)
  const inverted = sheet => ["word", "level", "halves", "clocked"].includes(sheet.code) && String(sheet.one)[0] === "0";
  const stuffOf = sheet => sheet.stuff === undefined ? "none" : sheet.stuff;

  function tickGenerator(a, slot_ns) {                         // the slot as N + k/200 clocks of 20 ns. Returns N as two bytes
    const tenths = round(slot_ns * 10), n = Math.floor(tenths / 200), k = tenths % 200;
    if (k) {
      a("ldi  r0, 0", `one slot is ${n} + ${k}/200 clocks`);
      a(`ldi  r1, ${k}`);
      a("tfk  r0, r1");
      a("ldi  r1, 200");
      a("tfm  r0, r1");
    }
    return [n >> 8, n & 255];
  }

  function checkCode(a, sheet, load) {                         // the check from the first covered byte up to r2, into r4 (and r5: the second byte)
    const c = sheet.check, kind = c.kind;
    let step, out = [];
    a(`ldi  r1, ${c.cover === "all" ? 0 : beforePayload(sheet)}`, "the first byte that the check covers");
    if (kind === "crc8" || kind === "crc16") {
      const width = kind === "crc8" ? 8 : 16, turn = v => c.mirror ? mirrored(v, width) : v << 16 - width;
      for (const [op, v] of [["crcpoly", turn(c.poly)], ["crcset ", turn(c.init)]]) {
        a(`ldi  r0, ${hex(v >> 8)}`);
        a(`ldi  r4, ${hex(v & 255)}`);
        a(`${op} r0, r4`);
      }
      step = c.mirror ? "crc.lsb r0, 8" : "crc  r0, 8";
    } else {
      a(`ldi  r4, ${hex(c.start)}`);
      step = kind === "xor" ? "xor  r4, r0" : "add  r4, r0";
    }
    a.label("check");
    a(`${load}[r1]`);
    a(step);
    a("addi r1, 1");
    a("cmp  r1, r2");
    a("jnz  check");
    if (kind === "negsum") {
      a("ldi  r0, 0", "the check is minus the sum");
      a("sub  r0, r4");
      a("mov  r4, r0");
    }
    if (kind === "crc8") {
      a(c.mirror ? "crcgl r4" : "crcgh r4");
      out = [["r4", c.xorout]];
    } else if (kind === "crc16") {
      const high = c.first === "high";
      a(high ? "crcgh r4" : "crcgl r4", `the ${c.first} byte goes first`);
      a(high ? "crcgl r5" : "crcgh r5");
      out = high ? [["r4", c.xorout >> 8], ["r5", c.xorout & 255]] : [["r4", c.xorout & 255], ["r5", c.xorout >> 8]];
    }
    for (const [reg, v] of out) if (v) {
      a(`ldi  r0, ${hex(v)}`);
      a(`xor  ${reg}, r0`);
    }
  }

  function refuseUnknown(sheet) {                              // an Error if the sheet asks for something that the programs below do not do
    const { code, check, pins } = sheet, stuff = stuffOf(sheet), clocked = code === "clocked", start = sheet.start || [], tail = sheet.tail || 0;
    const need = (ok, what) => { if (!ok) throw new Error(`no program for this sheet: ${what}`); };
    const within = (values, low, high, what) => need(values.every(v => low <= v && v <= high), what), level = v => v === 0 || v === 1;
    need(["word", "level", "toggle", "halves", "edges", "pulse", "pairs", "clocked"].includes(code), `code ${code}`);
    need(new Set(pins).size === pins.length && pins.length === (!clocked ? 1 : sheet.select === "none" ? 2 : 3), "number of pins");
    within(pins, 0, 7, "pins");
    need(level(sheet.idle), "idle");
    within([sheet.slot_ns], 590, 30500, "slot_ns");            // 600 to 30000, measured
    need(["msb", "lsb"].includes(sheet.order), "order");
    need(["none", "even", "odd"].includes(sheet.parity) && (code !== "pairs" || sheet.parity === "none"), "parity");
    need(["none", "payload", "rest"].includes(sheet.length), "length");
    within([...sheet.head, sheet.mask], 0, 255, "head or mask");
    if (check !== "none") {
      need(["sum", "negsum", "xor", "crc8", "crc16"].includes(check.kind) && ["all", "payload"].includes(check.cover), "check");
      if (check.kind === "crc16") need(["high", "low"].includes(check.first), "first");
      within(["start", "poly", "init", "xorout"].filter(k => k in check).map(k => check[k]), 0, 256 ** checkBytes(sheet) - 1, "values of the check");
    }
    need(beforePayload(sheet) + 10 + checkBytes(sheet) <= 16, "more than 16 bytes");
    if (stuff !== "none") {
      need(["level", "toggle"].includes(code) && ["equal", "ones"].includes(stuff.of), "stuff");
      within([stuff.after], 2, 16, "stuff");
    }
    need(start.length % 2 === 0, "start of odd length");
    within(start, 1, 16, "start");
    within([tail], 0, 16, "tail");
    need(!(start.length || tail) || !["word", "clocked"].includes(code), `start or tail with code ${code}`);
    if (["word", "level", "clocked"].includes(code)) need(level(sheet.one), "one");
    if (["toggle", "edges"].includes(code)) need(level(sheet.on), "on");
    if (code === "halves") need(["10", "01"].includes(sheet.one), "one");
    if (code === "word") within([sheet.stop], 1, 16, "stop");
    if (code === "pulse") {
      const { zero, one } = sheet;
      within([...zero, ...one], 1, 16, "zero and one");
      need(zero.join() !== one.join() && (tail || zero[0] !== one[0]), "zero and one are the same");
    }
    if (clocked) {
      need(level(sheet.clock.idle), "clock");
      need(["late", "early"].includes(sheet.clock.edge), "edge");
      if (sheet.select !== "none") {
        need(level(sheet.select.active), "select");
        within([sheet.select.lead, sheet.select.trail], 1, 16, "lead or trail");
      }
    }
  }

  function samePairs(start) {                                  // the pairs of a start pattern before the last one, and whether they are all the same
    const pairs = [];
    for (let i = 0; i < start.length - 2; i += 2) pairs.push(start.slice(i, i + 2));
    return [pairs, pairs.length > 1 && pairs.every(p => p.join() === pairs[0].join())];
  }

  // ------------------------------------------------------------------------------------------- speak
  function speak(sheet) {
    refuseUnknown(sheet);
    const { code, idle, parity } = sheet;
    const a = text("Core 0 speaks: n and n payload bytes from the host, one message on the wires, n back.", sheet);
    a(".equ COUNT, 0x10", "in the data memory: n,");
    a(".equ END, 0x11", "where the message bytes end (they start at 0),");
    a(".equ POS, 0x12", "and the byte that is drawn next");
    a.part("The wires rest.");
    const [data, clock] = sheet.pins;
    let rest, sel = 0;
    if (code === "clocked") {
      let drive = 1 << data | 1 << clock;
      rest = idle << data | sheet.clock.idle << clock;
      if (sheet.select !== "none") {
        sel = 1 << sheet.pins[2];
        drive |= sel;
        rest |= sheet.select.active ? 0 : sel;
      }
      a(`ldi  r0, ${hex(rest)}`, "all wires at their idle levels");
      a("wrp  r0");
      a(`ldi  r0, ${hex(drive)}`);
      a("woe  r0");
    } else a(`${idle ? "high" : "low"} ${data}`);
    const slot = tickGenerator(a, sheet.slot_ns);

    a.part("The bytes of the message.");
    a.label("next");
    a("rxb  r3", "n");
    a("st   r3, COUNT");
    let at = 0;
    for (const b of sheet.head) {
      a(`ldi  r0, ${hex(b)}`, "head");
      a(`st   r0, ${at}`);
      at++;
    }
    if (sheet.length !== "none") {
      a("mov  r0, r3", "the length byte: " + (sheet.length === "payload" ? "payload bytes" : "all bytes that follow"));
      if (sheet.length === "rest" && checkBytes(sheet)) a(`addi r0, ${checkBytes(sheet)}`);
      a(`st   r0, ${at}`);
      at++;
    }
    a(`ldi  r2, ${at}`);
    if (sheet.mask) a(`ldi  r4, ${hex(sheet.mask)}`, "the mask of the payload");
    a.label("fetch");
    a("rxb  r0");
    if (sheet.mask) a("xor  r0, r4");
    a("st   r0, [r2]");
    a("addi r2, 1");
    a("djnz r3, fetch");
    if (sheet.check !== "none") {
      a.part(`The check: ${sheet.check.kind}.`);
      checkCode(a, sheet, "ld   r0, ");
      a("st   r4, [r2]");
      a("addi r2, 1");
      if (checkBytes(sheet) === 2) {
        a("st   r5, [r2]");
        a("addi r2, 1");
      }
    }
    a("st   r2, END");

    a.part(code !== "clocked" ? "Draw the message: one bit of memory per slot." : "Draw the levels of the data wire: one bit of memory per bit.");
    a("ldi  r7, 0", "the next byte of the picture");
    a("ldi  r6, 1", "its slots so far, behind a marker bit");
    const run = (level, slots) => {
      a(`ldi  r5, ${level}`);
      a(`ldi  r4, ${slots}`);
      a("call draw");
    };
    const start = sheet.start || [], n = start.length;
    if (n) {
      const [pairs, same] = samePairs(start);
      if (same) {
        const [on, off] = pairs[0];
        a(`ldi  r3, ${pairs.length}`, on === 1 && off === 1 ? `start: ${2 * pairs.length} runs of one slot` : `start: ${pairs.length} times ${on} slots active, ${off} idle`);
        a.label("sync");
        run(1 - idle, on);
        run(idle, off);
        a("djnz r3, sync");
      } else for (const [on, off] of pairs) {
        run(1 - idle, on);
        run(idle, off);
      }
      a(`ldi  r5, ${1 - idle}`, `start: ${start[n - 2]} slots active, ${start[n - 1]} idle`);
      a(`ldi  r4, ${start[n - 2]}`);
      a("call draw");
      run(idle, start[n - 1]);
    } else if (code === "edges") a(`ldi  r5, ${idle}`, "the first change is taken from the idle level");
    a("ldi  r0, 0");
    a("st   r0, POS");
    const stuff = stuffOf(sheet);
    if (stuff !== "none") {
      if (stuff.of === "equal") a("ldi  r2, 2", "no bit yet");
      a(`ldi  r3, ${stuff.after}`);
    }

    a.label("byte");
    if (code === "word") {
      a(`ldi  r5, ${1 - idle}`, "a word begins with one active slot");
      a("ldi  r4, 1");
      a("call draw");
    }
    a("ld   r4, POS");
    a("ld   r0, [r4]");
    if (inverted(sheet)) {
      a("ldi  r4, 0xFF", "the wire shows every bit inverted");
      a("xor  r0, r4");
    }
    const msb = sheet.order === "msb", next = `C = the next bit, ${msb ? "high" : "low"} bit first`;
    if (parity !== "none") {
      a("par  r0", `${parity} parity: the ninth bit comes out behind the byte`);
      if ((parity === "odd") !== inverted(sheet)) {
        a("ldi  r4, 0");
        a("rlc  r4");
        a("cmpi r4, 1", "C = the other one");
      }
      a("ldi  r1, 9");
      a.label("bit");
      a(msb ? "rlc  r0" : "rrc  r0", next);
    } else {
      a(code !== "pairs" ? "ldi  r1, 8" : "ldi  r1, 4");
      a.label("bit");
      a(msb ? "shl  r0" : "shr  r0", next);
    }
    const flip = () => {
      a("ldi  r4, 1");
      a("xor  r5, r4");
    };
    const stuffing = bit => {                                  // the count in r3 and the last bit in r2; the bit itself is in the register bit
      a.label("put");
      if (stuff.of === "equal") {
        a(`cmp  ${bit}, r2`);
        a("jz   same");
        a(`mov  r2, ${bit}`, "a new run of equal bits");
        a(`ldi  r3, ${stuff.after}`);
      } else {
        a(`test ${bit}, ${bit}`);
        a("jnz  same");
        a(`ldi  r3, ${stuff.after + 1}`, "a zero: count anew");
      }
      a.label("same");
    };
    const stuffed = bit => {
      a("djnz r3, more");
      if (stuff.of === "ones") a(`ldi  ${bit}, 0`, `${stuff.after} ones in a row: a zero goes in`);
      else {
        a("ldi  r4, 1", `${stuff.after} equal bits in a row: one of the other kind goes in`);
        a(bit === "r5" ? "xor  r5, r4" : "sub  r4, r2");
      }
      a("jmp  put");
      a.label("more");
    };

    if (["word", "level", "clocked"].includes(code)) {
      a("ldi  r5, 0", "the wire shows the bit");
      a("rlc  r5");
      if (stuff !== "none") stuffing("r5");
      a("ldi  r4, 1");
      a("call draw");
      if (stuff !== "none") stuffed("r5");
    } else if (code === "toggle") {
      a("ldi  r4, 0");
      a("rlc  r4", "r4 = the bit");
      if (stuff !== "none") stuffing("r4");
      a(`cmpi r4, ${sheet.on}`, `a ${sheet.on} changes the wire`);
      a("jnz  stay");
      flip();
      a.label("stay");
      a("ldi  r4, 1");
      a("call draw");
      if (stuff !== "none") stuffed("r4");
    } else if (code === "halves") {
      a("ldi  r5, 0");
      a("rlc  r5", "the first half");
      a("ldi  r4, 1");
      a("call draw");
      flip();
      a("call draw", "the second half");
    } else if (code === "edges") {
      a("ldi  r2, 0");
      a("rlc  r2", "r2 = the bit");
      flip();
      a("call draw", "every bit begins with a change");
      a(`cmpi r2, ${sheet.on}`);
      a("jnz  hold");
      flip();
      a.label("hold", `a ${sheet.on} changes in the middle too`);
      a("ldi  r4, 1");
      a("call draw");
    } else if (code === "pulse") {
      for (const [name, [on, off]] of [["0", sheet.zero], ["1", sheet.one]]) {
        if (name === "1") a("jnc  zero");
        a(`ldi  r2, ${on}`, `a ${name}: ${on} active, ${off} idle`);
        a(`ldi  r3, ${off}`);
      }
      a.label("zero");
      for (const [level, reg] of [[1 - idle, "r2"], [idle, "r3"]]) {
        a(`ldi  r5, ${level}`);
        a(`mov  r4, ${reg}`);
        a("call draw");
      }
    } else if (code === "pairs") {
      a("ldi  r2, 0");
      a("rlc  r2");
      a(msb ? "shl  r0" : "shr  r0");
      a("rlc  r2", "two bits: the place of the active slot, 0 to 3");
      a("ldi  r3, 4");
      a.label("place");
      a(`ldi  r5, ${idle}`);
      a("test r2, r2");
      a("jnz  other");
      a(`ldi  r5, ${1 - idle}`);
      a.label("other");
      a("addi r2, -1");
      a("ldi  r4, 1");
      a("call draw");
      a("djnz r3, place");
    }
    a("djnz r1, bit");
    if (code === "word") run(idle, sheet.stop);
    a("ld   r4, POS");
    a("addi r4, 1");
    a("st   r4, POS");
    a("ld   r0, END");
    a("cmp  r4, r0");
    a("jnz  byte");

    if (code === "clocked") {
      const { lead, trail } = sheet.select;
      run(0, 8);
      a.part("Play it: two slots per bit, the clock changes in the middle.");
      a("ld   r1, END", "the number of bits");
      a("mov  r2, r1");
      for (let i = 0; i < 3; i++) a("shl  r1");
      if (parity !== "none") a("add  r1, r2");
      const first = sheet.clock.idle ^ (sheet.clock.edge === "early"), base = first << clock | (sel && sheet.select.active ? sel : 0);
      a(`ldi  r6, ${hex(1 << clock)}`, "the clock wire");
      a("ldi  r7, 0");
      a(`ldi  r2, ${slot[0]}`);
      a(`ldi  r3, ${slot[1]}`);
      a("tfn  r2, r3", "the slots start here");
      if (sel) {
        a(`ldi  r5, ${hex(rest ^ sel)}`);
        a("twait.f");
        a("wrp  r5", `select, ${lead} slots before the first bit`);
        if (lead > 1) {
          a(`ldi  r4, ${lead - 1}`);
          a.label("lead");
          a("twait.f");
          a("djnz r4, lead");
        }
      }
      a.label("load");
      a("ldx  r0, 1:[r7]", "eight bits of the picture");
      a("addi r7, 1");
      a("ldi  r4, 8");
      a.label("play");
      a("shl  r0");
      a(`ldi  r5, ${hex(base)}`);
      a("jnc  low");
      a(`ldi  r5, ${hex(base | 1 << data)}`);
      a.label("low");
      a("twait.f");
      a("wrp  r5", "the bit, with the first level of the clock");
      a("xor  r5, r6");
      a("twait.f");
      a("wrp  r5", "the clock changes: the bit is read here");
      a("djnz r1, on");
      a("jmp  done");
      a.label("on");
      a("djnz r4, play");
      a("jmp  load");
      a.label("done");
      if (sel) {
        a(`ldi  r5, ${hex(rest ^ sel)}`);
        a("twait.f");
        a("wrp  r5");
        if (trail > 1) {
          a(`ldi  r4, ${trail - 1}`);
          a.label("trail");
          a("twait.f");
          a("djnz r4, trail");
        }
      }
      a(`ldi  r5, ${hex(rest)}`);
      a("twait.f");
      a("wrp  r5", "all wires rest" + (sel ? `, select ${trail} slots after the last bit` : ""));
      a(`ldi  r4, ${QUIET_SLOTS}`);
      a.label("quiet");
      a("twait.f");
      a("djnz r4, quiet");
    } else {
      if (sheet.tail) {
        a(`ldi  r5, ${1 - idle}`, `tail: ${sheet.tail} slots active`);
        a(`ldi  r4, ${sheet.tail}`);
        a("call draw");
      }
      a(`ldi  r5, ${idle}`, "and the silence after it");
      a(`ldi  r4, ${QUIET_SLOTS}`);
      a("call draw");
      a.part("Play the picture.");
      a("mov  r6, r7", "its bytes");
      a("ldi  r7, 0");
      a(`ldi  r2, ${slot[0]}`);
      a(`ldi  r3, ${slot[1]}`);
      a("tfn  r2, r3", "the slots start here");
      a.label("load");
      a("ldx  r0, 1:[r7]");
      a("addi r7, 1");
      a("ldi  r4, 8");
      a.label("play");
      a("twait.f");
      a(`shout r0, ${data}`);
      a("djnz r4, play");
      a("djnz r6, load");
    }
    a("ldi  r2, 0");
    a("tfn  r2, r2", "stop the slots");
    a("ld   r3, COUNT");
    a("txb  r3", "tell the host");
    a("jmp  next");

    a.part("Draw r4 slots at the level r5.");
    a.label("draw");
    a("par  r5", "C = the level");
    a("rlc  r6");
    a("jnc  drawn");
    a("stx  r6, 1:[r7]", "eight slots: the marker came out");
    a("addi r7, 1");
    a("ldi  r6, 1");
    a.label("drawn");
    a("djnz r4, draw");
    a("ret");
    return a.text();
  }

  // -------------------------------------------------------------------------------------- understand
  function longestRun(sheet) {                                 // no level lasts longer than this many slots inside a message (an upper bound)
    const stuff = stuffOf(sheet), start = sheet.start.length ? sheet.start : [0];
    const run = sheet.code === "pulse" ? Math.max(...sheet.zero, ...sheet.one)
      : { level: 0, toggle: 1, halves: 2, edges: 2, pairs: 6 }[sheet.code] + (stuff !== "none" ? stuff.after : 0);
    return Math.max(...start.slice(0, -1), start[start.length - 1] + run, run + sheet.tail);
  }

  function understand(sheet) {
    refuseUnknown(sheet);
    const { code, parity } = sheet, ticks = sheet.slot_ns / 40, stuff = stuffOf(sheet), bits = parity === "none" ? 8 : 9;
    const a = text("Core 1 understands: for every message a status, n and n payload bytes to the host.", sheet);
    const begin = () => {
      a("ldi  r5, 0", "bytes so far");
      a(`ldi  r6, ${bits}`, "bits that this byte still needs");
    };
    (code === "word" ? words : code === "clocked" ? clocked : runs)(a, sheet, ticks, begin);

    a.part("The message is over: is it one of this protocol?");
    a(`cmpi r6, ${bits}`);
    a("jnz  bad", "not a whole number of bytes");
    a("mov  r3, r5");
    const first = beforePayload(sheet), extra = checkBytes(sheet);
    if (first + extra) a(`addi r3, -${first + extra}`, "r3 = n, the payload bytes");
    a("mov  r0, r3");
    a("addi r0, -1");
    a("cmpi r0, 10");
    a("jnc  bad", "n is 1 to 10");
    sheet.head.forEach((b, i) => {
      a(`ld   r0, ${hex(0x20 + i)}`, "head");
      a(`cmpi r0, ${hex(b)}`);
      a("jnz  bad");
    });
    if (sheet.length !== "none") {
      a(`ld   r0, ${hex(0x20 + sheet.head.length)}`, "the length byte");
      if (sheet.length === "rest" && extra) a(`addi r0, -${extra}`);
      a("cmp  r0, r3");
      a("jnz  bad");
    }
    a("ldi  r7, 0", "status: right");
    if (parity !== "none") {
      a.part(`${parity === "even" ? "Even" : "Odd"} parity.`);
      a("ldi  r1, 0");
      a("ldi  r4, 0");
      a.label("ninth");
      a("ldx  r0, 2:[r1]");
      a("ldx  r2, 3:[r1]");
      a("par  r0");
      a("adc  r2, r4");
      a("shr  r2", "C = 1: an odd number of ones");
      a(parity === "even" ? "jnc  fits" : "jc   fits");
      a("ldi  r7, 1", "status: damaged");
      a.label("fits");
      a("addi r1, 1");
      a("cmp  r1, r5");
      a("jnz  ninth");
    }
    if (extra) {
      a.part(`The check: ${sheet.check.kind}.`);
      a("mov  r2, r5");
      a(`addi r2, -${extra}`, "where the check bytes are");
      checkCode(a, sheet, "ldx  r0, 2:");
      a("ldx  r0, 2:[r2]");
      a("cmp  r0, r4");
      if (extra === 2) {
        a("jnz  wrong");
        a("addi r2, 1");
        a("ldx  r0, 2:[r2]");
        a("cmp  r0, r5");
      }
      a("jz   answer");
      if (extra === 2) a.label("wrong");
      a("ldi  r7, 1", "status: damaged");
    }
    a.part("Tell the host.");
    a.label("answer");
    a("txb  r7");
    a("txb  r3");
    a(`ldi  r1, ${first}`);
    if (sheet.mask) a(`ldi  r2, ${hex(sheet.mask)}`, "the mask of the payload");
    a.label("tell");
    a("ldx  r0, 2:[r1]");
    if (sheet.mask) a("xor  r0, r2");
    a("txb  r0");
    a("addi r1, 1");
    a("djnz r3, tell");
    a("jmp  listen");
    a.label("bad");
    a("ldi  r0, 2", "status: not a message of this protocol");
    a("txb  r0");
    a("ldi  r0, 0");
    a("txb  r0");
    a("jmp  listen");

    a.part("Take the next bit of the message from C.");
    a.label("take");
    if (stuff !== "none") {
      a("ldi  r2, 0");
      a("rlc  r2", "r2 = the bit");
      a(`cmpi r0, ${stuff.after}`);
      a("jz   extra");
      if (stuff.of === "equal") {
        a("cmp  r2, r1");
        a("jz   same");
        a("ldi  r0, 0", "a new run of equal bits");
        a("mov  r1, r2");
        a.label("same");
        a("addi r0, 1");
      } else {
        a("addi r0, 1", "ones in a row");
        a("test r2, r2");
        a("jnz  one");
        a("ldi  r0, 0");
        a.label("one");
      }
      a("shr  r2");
    }
    const shift = sheet.order === "msb" ? "rlc  r7" : "rrc  r7";
    if (parity !== "none") {
      a("djnz r6, more");
      a("ldi  r2, 0", "the ninth bit is the parity bit");
      a("rlc  r2");
      a("stx  r2, 3:[r5]");
      a("stx  r7, 2:[r5]", "the byte is whole");
      a("addi r5, 1");
      a(`ldi  r6, ${bits}`);
      a("ret");
      a.label("more");
      a(shift);
    } else {
      a(shift);
      a("djnz r6, more");
      a("stx  r7, 2:[r5]", "the byte is whole");
      a("addi r5, 1");
      a(`ldi  r6, ${bits}`);
      a.label("more");
    }
    a("ret");
    if (stuff !== "none") {
      a.label("extra", `the bit after ${stuff.after} ${stuff.of === "equal" ? "equal bits" : "ones"} is not part of the message`);
      if (stuff.of === "equal") {
        a("cmp  r2, r1");
        a("jz   bad");
        a("mov  r1, r2");
        a("ldi  r0, 1", "but the first of the next run");
      } else {
        a("test r2, r2");
        a("jnz  bad");
        a("ldi  r0, 0");
      }
      a("ret");
    }
    if (!["word", "clocked"].includes(code)) {
      a.part("How many slots is the time that was left at the end of a run? r0 in, r4 out.");
      a.label("slots");
      a(`addi r0, ${a.bias >> 8}`);
      a(`ldi  r1, ${a.bias & 255}`);
      a("ldi  r4, 0");
      a.label("slot");
      a("addi r4, 1");
      a("add  r1, r6");
      a("adc  r0, r7");
      a("jnc  slot");
      a("ret");
    }
    return a.text();
  }

  // Every byte is read by its own clock, which starts at the change that begins the word.
  function words(a, sheet, ticks, begin) {
    const data = sheet.pins[0], idle = sheet.idle, bits = sheet.parity === "none" ? 8 : 9;
    let pre = 0;
    while (13 * ticks / 2 ** pre > 4095) pre++;
    const slot = tickGenerator(a, sheet.slot_ns), half = round(sheet.slot_ns / 40) - 8;         // the way from the wire to the first read takes 8 clocks
    a(`tpre ${pre}`, `the timer counts steps of ${40 * 2 ** pre} ns`);
    a.part("Wait until the wire has been quiet for longer than a word.");
    a.label("rest");
    a(`tset ${round(13 * ticks / 2 ** pre)}`, "13 slots");
    a(`waitp.to ${data}, ${1 - idle}`);
    a("jz   listen");
    a(`waitp ${data}, ${idle}`);
    a("jmp  rest");
    a.part("Read words until the wire stays idle.");
    a.label("listen");
    begin();
    a(`waitp ${data}, ${1 - idle}`, "the first word begins");
    a.label("word");
    a(`ldi  r0, ${half >> 8}`);
    a(`ldi  r1, ${half & 255}`);
    a("tfn  r0, r1", "half a slot");
    a(`ldi  r0, ${slot[0]}`);
    a(`ldi  r1, ${slot[1]}`);
    a(`ldi  r4, ${bits}`);
    a("twait.f", "the middle of the first slot");
    a("tfn  r0, r1", "from here whole slots");
    a.label("read");
    a("ldi  r0, 0");
    a("twait.f", "the middle of a bit");
    a(`shin r0, ${data}`);
    a(sheet.one ? "shr  r0" : "cmpi r0, 1", "C = the bit" + (sheet.one ? "" : ", a 1 is low"));
    a("call take");
    a("djnz r4, read");
    a("ldi  r0, 0");
    a("tfn  r0, r0", "stop the slots");
    a(`tset ${round((sheet.stop + 2) * ticks / 2 ** pre)}`);
    a(`waitp.to ${data}, ${idle}`, "the stop slot");
    a("jz   rest");
    a(`waitp.to ${data}, ${1 - idle}`, "the next word, or silence");
    a("jnz  word");
  }

  // The clock wire says when to read; the end is where select goes away or the clock stops.
  function clocked(a, sheet, ticks, begin) {
    const [data, clock, sel] = sheet.pins, rest = sheet.clock.idle, quiet = round(4 * ticks), select = sheet.select !== "none";
    const read = rest ^ (sheet.clock.edge === "late"), on = sheet.select.active;               // read: the clock after the middle of a bit
    if (select) {
      a.part("Wait until nobody is selected.");
      a(`waitp ${sel}, ${1 - on}`);
      a.part("Read a bit at every second change of the clock, until select goes away.");
      a.label("listen");
      begin();
      a(`waitp ${sel}, ${on}`, "a message begins");
      a.label("bit");
      a(`waitp2 ${clock}, ${1 - read}, ${sel}, ${1 - on}`);
      a("jc   over", "C: select went away");
      a(`waitp2 ${clock}, ${read}, ${sel}, ${1 - on}`, "the middle of a bit");
      a("jc   over");
    } else {
      a.part("Wait until the clock rests.");
      a.label("rest");
      a(`tset ${quiet}`, "4 slots");
      a(`waitp.to ${clock}, ${1 - rest}`);
      a("jz   listen");
      a(`waitp ${clock}, ${rest}`);
      a("jmp  rest");
      a.part("Read a bit at every second change of the clock, until it stops.");
      a.label("listen");
      begin();
      a(`waitp ${clock}, ${1 - read}`);
      a(`waitp ${clock}, ${read}`, "the middle of the first bit");
      a.label("bit");
    }
    a("ldi  r0, 0");
    a(`shin r0, ${data}`);
    a(sheet.one ? "shr  r0" : "cmpi r0, 1", "C = the bit" + (sheet.one ? "" : ", a 1 is low"));
    a("call take");
    if (select) {
      a("jmp  bit");
      a.label("over");
    } else {
      a(`tset ${quiet}`, "4 slots without a change: the message is over");
      a(`waitp.to ${clock}, ${1 - read}`);
      a("jz   over");
      a(`waitp.to ${clock}, ${read}`, "the middle of the next bit");
      a("jnz  bit");
      a.label("over");
    }
  }

  // Notes the length of every run of one level, then turns the runs into bits.
  function runs(a, sheet, ticks, begin) {
    const { code, idle, tail, start } = sheet, data = sheet.pins[0], active = 1 - idle, longest = longestRun(sheet), stuff = stuffOf(sheet);
    let pre = 0;
    while ((longest + 1) * ticks / 2 ** pre > 255) pre++;
    const slot = ticks / 2 ** pre, quiet = round((longest + 1.5) * slot);
    // smallest k with left + bias + k * slot >= 256: the run lasted k slots, rounded.
    // The timer counts whole steps and starts one tick late, so half a step and a tick are taken off.
    a.bias = Math.max(round(256 * (256 - quiet + slot / 2 - 0.5 - 2 ** -pre)), 0);
    a(`tpre ${pre}`, `the timer counts steps of ${40 * 2 ** pre} ns; a slot has ${fixed(slot, 2)}`);
    a(`.equ QUIET, ${quiet}`, `${longest + 1.5} slots: no run inside a message is that long`);
    a.part("Wait until the wire has been quiet.");
    a.label("rest");
    a("tset QUIET");
    a(`waitp.to ${data}, ${active}`);
    a("jz   listen");
    a(`waitp ${data}, ${idle}`);
    a("jmp  rest");
    a.part("Note how long every run lasts: active runs in page 0, idle runs in page 1.");
    a.label("listen");
    a(`waitp ${data}, ${active}`, "a message begins");
    a("ldi  r2, 0", "the number of the run");
    a("nop", "(as long after the change as below)");
    a("tset QUIET");
    a.label("hear");
    a(`waitp.to ${data}, ${idle}`, "an active run ends");
    a("jz   rest", "it does not: no message");
    a("tgetl r0", "the time that was left");
    a("tset QUIET");
    a("stx  r0, 0:[r2]");
    a(`waitp.to ${data}, ${active}`, "an idle run ends");
    a("jz   silent", "it does not: the message is over");
    a("tgetl r0");
    a("tset QUIET");
    a("stx  r0, 1:[r2]");
    a("addi r2, 1");
    a("jmp  hear");
    a.part("Turn the times into slots.");
    a.label("silent");
    a(`ldi  r6, ${round(slot * 256) & 255}`, "one slot in steps of the timer, and in 1/256");
    a(`ldi  r7, ${round(slot * 256) >> 8}`);
    a("mov  r3, r2");
    a.label("turn");
    for (const page of [0, 1]) {
      a(`ldx  r0, ${page}:[r3]`);
      a("call slots");
      a(`stx  r4, ${page}:[r3]`);
    }
    a("addi r3, -1");
    a("jc   turn");
    a("ldi  r0, 0", "a run of 0 slots marks the end");
    if (code === "pulse") {
      if (tail) {
        a("ldx  r4, 0:[r2]", `the last run is the tail: ${tail} slots`);
        a(`cmpi r4, ${tail}`);
        a("jnz  bad");
      } else {
        a("stx  r0, 1:[r2]", "the last bit has no idle run of its own");
        a("addi r2, 1");
      }
      a("stx  r0, 0:[r2]");
    } else {
      a("stx  r0, 1:[r2]");
      if (tail) {
        a("ldx  r4, 0:[r2]", `take the tail of ${tail} slots off the last run`);
        a(`addi r4, -${tail}`);
        a("jnc  bad");
        a("stx  r4, 0:[r2]");
      }
    }
    begin();
    if (stuff !== "none") a("ldi  r1, 2", stuff.of === "equal" ? "no bit yet; r0 = 0 equal bits in a row" : "r0 = 0 ones in a row");
    a("ldi  r3, 0");

    if (start.length) {
      a.part("The start: " + start.join(", ") + " slots, active and idle in turn.");
      const [pairs, same] = samePairs(start);
      if (same) a.label("sync");
      for (const pair of same ? pairs.slice(0, 1) : pairs) {
        for (const page of [0, 1]) {
          a(`ldx  r4, ${page}:[r3]`);
          a(`cmpi r4, ${pair[page]}`);
          a("jnz  bad");
        }
        a("addi r3, 1");
      }
      if (same) {
        a(`cmpi r3, ${pairs.length}`);
        a("jnz  sync");
      }
      a("ldx  r4, 0:[r3]");
      a(`cmpi r4, ${start[start.length - 2]}`);
      a("jnz  bad");
      a("ldx  r4, 1:[r3]", "the rest of this idle run belongs to the first bits");
      a(`addi r4, -${start[start.length - 1]}`);
      a("jnc  bad");
    }
    const bit = (value, note) => {
      a(value ? "cmpi r4, 255" : "cmpi r4, 0", note || `C = ${value}`);
      a("call take");
    };
    const nextRun = (page, name) => {
      a(`ldx  r4, ${page}:[r3]`, name);
      a("test r4, r4");
      a("jz   over");
    };

    if (code === "level") {
      a.part("Every slot is a bit.");
      a("test r4, r4");
      a("jz   up");
      for (const [page, name] of [[1, "idle"], [0, "active"]]) {
        const value = Number((page === 0 ? active : idle) === sheet.one);
        a.label(name);
        bit(value, `an ${name} slot is a ${value}`);
        a(`djnz r4, ${name}`);
        if (page) {
          a.label("up");
          a("addi r3, 1");
          nextRun(0, "the next active run");
        } else {
          nextRun(1, "the next idle run");
          a("jmp  idle");
        }
      }
    } else if (code === "toggle") {
      const on = sheet.on;
      a.part(`A change is a ${on}, a slot without a change is a ${1 - on}.`);
      a("test r4, r4");
      a("jz   up");
      for (const [page, name] of [[1, "idle"], [0, "active"]]) {
        a.label(name);
        bit(1 - on);
        a.label(`${name}1`);
        a(`djnz r4, ${name}`);
        if (page) {
          a.label("up");
          a("addi r3, 1");
          nextRun(0, "the next active run");
          bit(on);
          a("jmp  active1");
        } else {
          nextRun(1, "the next idle run");
          bit(on);
          a("jmp  idle1");
        }
      }
    } else if (code === "halves") {
      a.part("The first half of a bit tells it, and the second half must be the other level.");
      a("ldi  r1, 0", "0x80: the first half was there");
      a("test r4, r4");
      a("jz   up");
      for (const [page, name] of [[1, "idle"], [0, "active"]]) {
        const value = Number(String(page === 0 ? active : idle) === sheet.one[0]);
        a.label(name);
        a("addi r1, 0x80", "C: this is a second half");
        a(`jc   ${name}2`);
        bit(value, `a bit that begins ${name} is a ${value}`);
        a("djnz r4, bad");
        a(`jmp  ${page ? "up" : "down"}`);
        a.label(`${name}2`);
        a(`djnz r4, ${name}`);
        a.label(page ? "up" : "down");
        if (page) {
          a("addi r3, 1");
          nextRun(0, "the next active run");
        } else {
          nextRun(1, "the next idle run");
          a("jmp  idle");
        }
      }
    } else if (code === "edges") {
      const on = sheet.on;
      a.part(`A run of two slots is a ${1 - on}, two runs of one slot are a ${on}.`);
      a("ldi  r1, 0", "0x80: half a bit was there");
      if (start.length) {
        a("test r4, r4", "every bit begins with a change");
        a("jnz  bad");
        a("addi r3, 1");
      }
      for (const [page, name] of [[0, "active"], [1, "idle"]]) {
        if (page === 0) a.label("pair");
        nextRun(page, `the next ${name} run`);
        a("cmpi r4, 1");
        a(`jz   ${name}1`);
        a("add  r4, r1", "two slots, and not in the middle of a bit");
        a("cmpi r4, 2");
        a("jnz  bad");
        bit(1 - on);
        a(`jmp  ${name}2`);
        a.label(`${name}1`);
        a("addi r1, 0x80", "C: this is the second half");
        a(`jnc  ${name}2`);
        bit(on);
        a.label(`${name}2`);
      }
      a("addi r3, 1");
      a("jmp  pair");
    } else if (code === "pulse") {
      // tell the symbols apart by the active time if it differs, else by the idle time
      const { zero, one } = sheet, by = zero[0] !== one[0] ? 0 : 1;
      a.part(`${zero[0]} slots active and ${zero[1]} idle are a 0, ${one[0]} and ${one[1]} are a 1.`);
      if (start.length) {
        a("test r4, r4", "every bit begins with a change");
        a("jnz  bad");
        a("addi r3, 1");
      }
      a.label("pulse");
      nextRun(0, "the next active run");
      a("ldx  r2, 1:[r3]", "and the idle run after it");
      if (by) {
        a(`cmpi r4, ${one[0]}`);
        a("jnz  bad");
      }
      const [which, other] = by === 0 ? ["r4", "r2"] : ["r2", ""];
      a(`cmpi ${which}, ${one[by]}`);
      a("jz   one1");
      a(`cmpi ${which}, ${zero[by]}`);
      a("jnz  bad");
      const theOtherRun = (slots, name) => {
        if (!other) return;
        a(`cmpi ${other}, ${slots}`);
        if (tail) a("jnz  bad");
        else {
          a(`jz   ${name}`);
          a(`test ${other}, ${other}`, "the last bit: its idle run is the silence");
          a("jnz  bad");
          a.label(name);
        }
      };
      theOtherRun(zero[1], "zero2");
      bit(0);
      a("jmp  pulse1");
      a.label("one1");
      theOtherRun(one[1], "one2");
      bit(1);
      a.label("pulse1");
      a("addi r3, 1");
      a("jmp  pulse");
    } else if (code === "pairs") {
      a.part("The place of an active slot among four is worth two bits.");
      a("ldi  r0, 3");
      a("ldi  r1, 0", "the place of the next slot");
      a.label("idle");
      a("add  r1, r4");
      a("and  r1, r0");
      a("addi r3, 1");
      nextRun(0, "the next active run");
      a.label("active");
      a("mov  r2, r1");
      a("addi r2, -2", "C = the bit worth 2");
      a("call take");
      a("mov  r2, r1");
      a("shr  r2", "C = the bit worth 1");
      a("call take");
      a("addi r1, 1");
      a("and  r1, r0");
      a("djnz r4, active");
      nextRun(1, "the next idle run");
      a("jmp  idle");
    }
    a.label("over");
  }
  return { speak, understand };
})();
if (typeof module !== "undefined") module.exports = Program;
