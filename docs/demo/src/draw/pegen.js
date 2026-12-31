// tools/pegen.py 를 옮긴 프로그램 만들개: 그린 0 과 1 의 모양을 칩의 프로그램으로 바꾸며, test.js 가 원본과 단어 하나까지 견줌
"use strict";
// The generator of tools/pegen.py in JavaScript, with the same fields: pin, drive, slot_ticks, idle, order, zero, one,
// preamble, postamble, gap_ticks. The instructions are the same; the comments are written for this page.
const { generate, shortest } = (() => {
  const LAST_SLOT_CODE = 6, BRANCH_CODE = 2;                   // ticks of the code that runs inside the last step of a bit
  function common(a, b) { let n = 0; while (n < a.length && n < b.length && a[n] === b[n]) n++; return n; }
  function limit({ zero, one }) {                              // tools/pegen.py takes no step shorter than this, in ticks of 40 ns
    const k = common(zero, one);
    return 1 + LAST_SLOT_CODE + (k === 0 || k === zero.length || k === one.length ? BRANCH_CODE : 0);
  }
  // the shortest step that the chip keeps: a 0 that changes its level in its last step needs one tick more than the limit
  const shortest = d => limit(d) + (d.zero.length < 2 || d.zero[d.zero.length - 1] !== d.zero[d.zero.length - 2] ? 1 : 0);
  const op = (level, pin, drive) => level ? (drive === "od" ? "rel " : "high ") + pin : "low " + pin;
  function slots(levels, pin, drive, known, note) {            // wait for the next step, then the level if it is a new one
    const out = [];
    levels.forEach((v, i) => {
      out.push("        twait");
      if (v !== known) out.push("        " + op(v, pin, drive) + (note && !i ? "    ; " + note : ""));
      known = v;
    });
    return [out, known];
  }
  function generate(spec) {
    const { pin, slot_ticks: s, zero, one, idle, order } = spec, drive = spec.drive || "push", pre = spec.preamble || [], post = spec.postamble || [], gap = spec.gap_ticks || 0;
    if (!(pin >= 0 && pin <= 7) || !["push", "od"].includes(drive) || !["msb", "lsb"].includes(order)) throw new Error("pin, drive or order");
    if (!(s >= 2 && s <= 0xFFFF)) throw new Error("the length of a step");
    if (!zero.length || !one.length || zero.join() === one.join()) throw new Error("the shapes of 0 and 1");
    if (![...zero, ...one, ...pre, ...post, idle].every(v => v === 0 || v === 1)) throw new Error("a level that is not 0 or 1");
    if (s < limit(spec)) throw new Error("a step that is too short");
    const k = common(zero, one), show = a => a.join("") || "none";
    const L = [
      `; ${spec.name}`,
      `; One step: ${s} x 40 ns = ${s * 40} ns. ${order === "msb" ? "Highest" : "Lowest"} bit first.`,
      "; The drawing, step by step (1 is high, 0 is low):",
      `;   0: ${show(zero)}   1: ${show(one)}   at rest: ${idle}`,
      `;   start: ${show(pre)}   end: ${show(post)}`,
      "; The computer sends the number of bytes (1 to 128) and",
      "; the bytes. The chip answers with the number when all",
      `; are sent${gap ? ` and the line has rested for ${gap >= 25000 ? gap / 25000 + " ms" : gap / 25 + " us"}` : ""}.`,
      `.equ PIN, ${pin}`,
      `        ${op(idle, pin, drive)}           ; the line rests`,
      `        ldi r6, ${s >> 8}`,
      `        ldi r7, ${s & 255}        ; the length of a step`,
      "cmd:    rxb r3          ; how many bytes", "        test r3, r3", "        jz cmd", "        mov r4, r3", "        ldi r2, 0x20",
      "fill:   rxb r0          ; store them all first", "        st r0, [r2]", "        addi r2, 1", "        djnz r3, fill",
      "        mov r3, r4", "        ldi r2, 0x20", "        tsetr r6, r7    ; from here on, count steps",
      ...slots(pre, pin, drive, null, "the start")[0],
      "byte:   ld r0, [r2]     ; the next byte", "        addi r2, 1", "        ldi r1, 8", "bit:"];
    const [both, known] = slots(zero.slice(0, k), pin, drive, null);
    L.push(...both, `        ${order === "msb" ? "shl r0" : "shr r0"}          ; the next bit`, "        jc one",
      ...slots(zero.slice(k), pin, drive, known)[0], "        jmp nxt", "one:", ...slots(one.slice(k), pin, drive, known)[0],
      "nxt:    djnz r1, bit    ; eight bits", "        djnz r3, byte",
      ...slots(post, pin, drive, null, "the end")[0], "        twait", `        ${op(idle, pin, drive)}           ; the line rests`);
    if (gap) {
      const n = Math.ceil(gap / 0xFFFF), chunk = Math.ceil(gap / n);
      L.push(`        ldi r5, ${chunk >> 8}`, `        ldi r1, ${chunk & 255}`, "        tsetr r5, r1", ...Array(n).fill("        twait"));
    }
    return [...L, "        txb r4          ; done", "        jmp cmd"].map(l => l.replace(/^([^;]+?) *;/, (_, code) => code.padEnd(24) + ";")).join("\n") + "\n";
  }
  return { generate, shortest };
})();
if (typeof module !== "undefined") module.exports = { generate, shortest };
