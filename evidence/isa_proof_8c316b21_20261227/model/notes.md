# Notes to `isa_step.v`: what the manual says, and what it does not say

Written from the manual in `read/` alone. References: **A**117 = `architecture.md:117`, **I** = `isa3.md`, **T** = `tickgen.md`, **D** = `dly.md`, **P** = `petime.md`, **O** = `overview.md`, **B** = `pblock.md`, each with the line number. A number in round brackets, like (15), is a choice of the list below; it stands as `// CHOICE 15` in the model.

- [Table of the instruction forms](#instruction-forms): 101 forms and the words that do nothing, 33,088 words
- [Choices](#choices): 31 places where I had to choose, and 3 that `pblock.md` settled
- [Contradictions and gaps without effect on the model](#contradictions-and-gaps-without-effect-on-the-model)
- [How to connect the model](#how-to-connect-the-model)
- [What was checked](#what-was-checked)
- [Where the model is not blind](#where-the-model-is-not-blind)

## Instruction forms

"#" is the value of the output `form`. In "Word", 0 and 1 must be there and a letter is a free bit; `y` is a bit that the manual says is ignored. `.lsb`, `.od`, `.oe`, `.to`, `.frz`, `.ne` and `.nb` are bits inside a form. "Words" is the number of words. What (22) says holds for every form that has no word about a flag: the flag is kept.

| # | Instruction | Word | Words | Meaning in the manual | Not said there |
|---|---|---|---|---|---|
| 1 | `nop` | `0000 0000 0000 0000` | 1 | A105, A157, A371 | |
| 2 | `halt` | `0000 0000 0000 0001` | 1 | A105, A148, A157, A420 | the PC after it (13) |
| 3 | `twait` | `0000 0000 0000 0010` | 1 | A97, A99, A121, A157, P24 to P28 | with a frozen timer (8, 34); flags (22) |
| 4 | `twait.t pin` | `0000 1ppp 0000 0010` | 8 | I11, I23, I55 | a launch on the same pin (27) |
| 5 | `tgeth rd` | `0000 ddd0 0000 0011` | 8 | A99, A106, A144, A158 | "the timer" is the count, before this tick (15) |
| 6 | `tgetl rd` | `0000 ddd0 0000 0100` | 8 | A99, A106, A144, A158 | the same (15) |
| 7 | `capon` | `0000 0000 0000 0101` | 1 | A105, A157, A307, A386, A406, A428 | flags (22) |
| 8 | `capoff` | `0000 0000 0000 0110` | 1 | A105, A157, A386, A406 | flags (22) |
| 9 | `pelsel[.oe] pin,pol` | `0000 000p ppoe 0111` | 32 | A126, A159, A317, A323, A385, A399 | that it does not wait for a pending launch (A399 implies it); flags (22) |
| 10 | `rxarm` | `0000 0000 0000 1000` | 1 | A128, A157, A386, A405, A428, B896 | whether the hart that is not the owner waits (9); flags (22) |
| 11 | `txframe rs` | `0000 ddd0 0000 1001` | 8 | A128, A158, A386, A405, A428, B896 | the same (9); flags (22) |
| 12 | `rxwait` | `0000 0000 0000 1010` | 1 | A128, A157, A386, A428, B896 | C (22) |
| 13 | `rxbytes rd` | `0000 ddd0 0000 1011` | 8 | A128, A158, A243, A428, B896 | flags (22) |
| 14 | `tpre n` | `0000 0000 0nnn 1100` | 8 | A99, A136, A144, A185, A208 | the count in its own tick (11) |
| 15 | `evs n` | `0000 01nn 0000 1101` | 4 | I14, I31, I37 | against A192 (1); n below 4; flags (22) |
| 16 | `evc n` | `0000 01nn 0000 1110` | 4 | I14, I31, I37 | the same (1); flags (22) |
| 17 | `ldi rd,imm` | `0001 ddd0 iiii iiii` | 2,048 | A107, A144, A153, A160 | |
| 18 | `addi rd,imm` | `0010 ddd0 iiii iiii` | 2,048 | A107, A145, A153, A161 | Z: A107 calls `addi` "Immediate", but A145 names it among the ALU instructions, and "every" one of those sets Z |
| 19 | `cmpi rd,imm` | `0011 ddd0 iiii iiii` | 2,048 | A107, A145, A153, A162 | |
| 20 | `mov rd,rs` | `0100 ddds ssy0 0000` | 128 | A108, A145, A163, A192 | |
| 21 | `add rd,rs` | `0100 ddds ssy0 0001` | 128 | A108, A145, A163, A192 | |
| 22 | `sub rd,rs` | `0100 ddds ssy0 0010` | 128 | A108, A145, A163, A192 | |
| 23 | `and rd,rs` | `0100 ddds ssy0 0011` | 128 | A108, A145, A163, A192 | |
| 24 | `or rd,rs` | `0100 ddds ssy0 0100` | 128 | A108, A145, A163, A192 | |
| 25 | `xor rd,rs` | `0100 ddds ssy0 0101` | 128 | A108, A145, A163, A192 | |
| 26 | `shl rd` | `0100 ddd0 00y0 0110` | 16 | A108, A145, A164, A192 | the bit shifted in (6) |
| 27 | `shr rd` | `0100 ddd0 00y0 0111` | 16 | A108, A145, A164, A192 | the bit shifted in (6) |
| 28 | `cmp ra,rb` | `0100 aaab bby0 1010` | 128 | A109, A145, A165, A192 | the other words with bit 3 = 1 (3) |
| 29 | `test ra,rb` | `0100 aaab bby0 1011` | 128 | A109, A145, A165, A192 | the same (3) |
| 30 | `mov` with bit 4 | `0100 ddds ssy1 0000` | 128 | A145, A196, A206 | |
| 31 | `adc rd,rs` | `0100 ddds ssy1 0001` | 128 | A132, A145, A186, A200 | |
| 32 | `sbc rd,rs` | `0100 ddds ssy1 0010` | 128 | A132, A145, A186, A201 | |
| 33 | `and` with bit 4 | `0100 ddds ssy1 0011` | 128 | A145 | no row of its own: only "their bit-4 forms" in A145 |
| 34 | `or` with bit 4 | `0100 ddds ssy1 0100` | 128 | A145, A206 | |
| 35 | `xor` with bit 4 | `0100 ddds ssy1 0101` | 128 | A145, A206 | |
| 36 | `rlc rd` | `0100 ddd0 00y1 0110` | 16 | A133, A145, A188, A203 | |
| 37 | `rrc rd` | `0100 ddd0 00y1 0111` | 16 | A133, A145, A188, A204 | |
| 38 | `cpc ra,rb` | `0100 aaab bby1 1010` | 128 | A132, A145, A187, A202 | |
| 39 | `par ra,rb` | `0100 aaab bby1 1011` | 128 | A134, A189, A205, A211 | |
| 40 | `jmp addr` | `0101 000t tttt tttt` | 512 | A110, A144, A166, A371 | |
| 41 | `jz addr` | `0101 001t tttt tttt` | 512 | A110, A144, A166, A371 | |
| 42 | `jnz addr` | `0101 010t tttt tttt` | 512 | A110, A144, A166, A371 | |
| 43 | `jc addr` | `0101 011t tttt tttt` | 512 | A110, A144, A166, A371 | |
| 44 | `jnc addr` | `0101 100t tttt tttt` | 512 | A110, A144, A166, A371 | |
| 45 | `call addr` | `0101 101t tttt tttt` | 512 | A110, A144, A166, A369, A371 | the return address of a call at word 511 (14) |
| 46 | `ret` | `0101 1100 0000 0000` | 1 | A110, A111, A144, A167, A372 | that it keeps the return address (14) |
| 47 | `jtab rs` | `0101 111s ss00 0000` | 8 | A135, A190, A207, A371 | |
| 48 | `djnz rd,addr` | `0110 dddt tttt tttt` | 4,096 | A116, A144, A168, A371, O397 | when it branches (12) |
| 49 | `low pin` | `0111 000p pp00 0000` | 8 | A71, A117, A144, A169, A319 | |
| 50 | `high pin` | `0111 000p pp00 0001` | 8 | A71, A117, A144, A169, A319 | |
| 51 | `rel pin` | `0111 000p pp00 0011` | 8 | A71, A117, A144, A147, A169, A319 | |
| 52 | `shout[.lsb][.od] rd,pin` | `0111 dddp pp00 1lo0` | 256 | A71, A118, A144, A170, A319, O214, O291 | the enable bit, and what `.od` does with a 1 (26) |
| 53 | `shin[.lsb] rd,pin` | `0111 dddp pp01 0l00` | 128 | A71, A119, A146, A171, O291 | the end at which the bit goes in (16); C (22) |
| 54 | `rdp rd` | `0111 ddd0 0001 1000` | 8 | A71, A120, A144, A172, O292 | |
| 55 | `wrp rd` | `0111 ddd0 0010 0000` | 8 | A71, A120, A144, A172, A319, O292 | |
| 56 | `woe rd` | `0111 ddd0 0010 1000` | 8 | A71, A120, A144, A147, A172, A319, O292 | |
| 57 | `gpo rd` | `0111 ddd0 0011 0000` | 8 | A120, A144, A172, A401, O213 | bits 6 and 7 (33) |
| 58 | `gpi rd` | `0111 ddd0 0011 1000` | 8 | A120, A144, A172, O210 | bits 5 to 7 (17) |
| 59 | `low.h pin` | `0111 001p pp00 0000` | 8 | I9, I41 to I46, A319, A323 | an enable launch in clock B (28); the run bit (19) |
| 60 | `high.h pin` | `0111 001p pp00 0001` | 8 | I9, I41 to I46, A319, A323 | the same (19, 28) |
| 61 | `rel.h pin` | `0111 001p pp00 0011` | 8 | I9, I41 to I46, A147, A319, A323 | the same (19, 28) |
| 62 | `shout[.lsb][.od].h rd,pin` | `0111 dddp pp00 1lo1` | 256 | I10, I41 to I46, A118, A319, A323 | the same (19, 26, 28) |
| 63 | `wrp.h rd` | `0111 ddd0 0010 0001` | 8 | I10, I41 to I46, A319, A323 | the same (19, 28) |
| 64 | `woe.h rd` | `0111 ddd0 0010 1001` | 8 | I10, I41 to I46, A319, A323 | the same (19, 28) |
| 65 | `waitp[.to][.frz] pin,level` | `1000 yyyp pp0y 0zev` | 1,024 | A99, A121, A146, A148, A173, A192, I18, O277 | `.to` with the period over (7), with a frozen timer (8, 34) |
| 66 | `waitp2[.to][.frz] pa,la,pb,lb` | `1000 qqqp pp1w 0zev` | 1,024 | A122, A146, A174, A192, A209, I18 | the same (7, 8, 34) |
| 67 | `waitm[.ne][.to][.frz] ra,rb` | `1000 aaab bb00 1zen` | 512 | I12, I16, I18, I24 | bit 3 against A192 (4); (7, 8, 34) |
| 68 | `waite[.to][.frz] ra` | `1000 aaa0 0010 1ze0` | 32 | I13, I16, I18, I25, I29 to I37 | bit 3 against A192 (4); (7, 8, 34) |
| 69 | `tset imm` | `1001 iiii iiii iiii` | 4,096 | A97, A99, A123, A153, A175 | a period of 0: by the rule of P24 every `twait` ends on the next unit edge and is late; flags (22) |
| 70 | `tsetr ra,rb` | `1010 aaab bb00 0000` | 64 | A97, A99, A123, A176 | the same; flags (22) |
| 71 | `rxb[.nb] rd` | `1011 ddd0 0000 00n0` | 16 | A124, A146, A177 | `rd` when `.nb` finds no byte (18); C (22) |
| 72 | `txb[.nb] rs` | `1011 ddd0 0000 00n1` | 16 | A124, A146, A177 | C (22) |
| 73 | `rxp[.nb] rd` | `1011 ddd0 0000 01n0` | 16 | A383, O443 to O446 | no row in the encoding table; (18, 22) |
| 74 | `txp[.nb] rs` | `1011 ddd0 0000 01n1` | 16 | A383, O443 to O446 | no row in the encoding table; C (22) |
| 75 | `plaunch pin,val,off` | `1100 pppv 0iii iiii` | 2,048 | A125, A178, A319, A385 | flags (22) |
| 76 | `plaunchr pin,val,rs` | `1100 pppv 1000 0rrr` | 128 | A125, A179, A319, A385 | flags (22) |
| 77 | `ld rd,addr` | `1101 ddd0 0iii iiii` | 1,024 | A127, A144, A180, A268 to A272, A282 to A287 | the run bit (19) |
| 78 | `st rs,addr` | `1101 ddd1 0iii iiii` | 1,024 | A127, A144, A180, A268 to A272, A282 to A287 | a store that is dropped (32) |
| 79 | `ld rd,[ra]` | `1101 ddd0 1000 0rrr` | 64 | A127, A144, A181, A268 to A272, A282 to A287 | the run bit (19) |
| 80 | `st rs,[ra]` | `1101 ddd1 1000 0rrr` | 64 | A127, A144, A181, A268 to A272, A282 to A287 | a store that is dropped (32) |
| 81 | `crc rd,n` | `1110 ddd0 0000 0nnn` | 64 | A129, A144, A182, A298, A300 | the step itself (25) |
| 82 | `crc.lsb rd,n` | `1110 ddd0 0000 1nnn` | 64 | A129, A144, A182, A298, A301 | the step itself (25) |
| 83 | `crcset ra,rb` | `1110 aaab bb01 0000` | 64 | A130, A144, A183 | |
| 84 | `crcpoly ra,rb` | `1110 aaab bb01 1000` | 64 | A130, A144, A183 | |
| 85 | `crcgh rd` | `1110 ddd0 0010 0000` | 8 | A131, A144, A184 | |
| 86 | `crcgl rd` | `1110 ddd0 0010 1000` | 8 | A131, A144, A184 | |
| 87 | `ljmp addr` | `1111 10tt tttt tttt` | 1,024 | A111, A144, A372, T165 | |
| 88 | `lcall addr` | `1111 11tt tttt tttt` | 1,024 | A111, A144, A372, T166 | the return address of a call at word 511 (14) |
| 89 | `ldx rd,p:[ra]` | `1111 0ddd 0pp0 0rrr` | 256 | A112, A282, A285, A373, T167 | flags (22); the run bit (19) |
| 90 | `stx rs,p:[ra]` | `1111 0sss 1pp0 0rrr` | 256 | A112, A282, A373, T168 | flags (22); a store that is dropped (32) |
| 91 | `dlyw sel,rs` | `1111 0sss 1000 1ccc` | 64 | A113, A385, D54, D64, D66, D70, T170 | |
| 92 | `dlyr rd,sel` | `1111 0ddd 0000 1ccc` | 64 | A113, D54, D64, D66, D71, T169 | |
| 93 | `dlyr.cal rd` | `1111 0ddd 0100 1000`, `1111 0ddd 0100 11ss` | 40 | A113, A337, D66, D72, T169 | |
| 94 | `pelper rd,frac\|int\|hi` | `1111 0ddd 0100 1001`, `1111 0ddd 0100 101s` | 24 | A114, A317, A337 | |
| 95 | `tfn ra,rb` | `1111 0aaa 0010 1bbb` | 64 | A115, A420, T12 to T25, T37, T58, T64, T70 to T74, T267 | N = 0 with a tick pending, late in its clock (31) |
| 96 | `tfk ra,rb` | `1111 0aaa 0110 1bbb` | 64 | A115, A420, T24, T59, T64, T70 | a period that ends in the same clock (30) |
| 97 | `tfm ra,rb` | `1111 0aaa 1010 1bbb` | 64 | A115, A420, T24, T60, T64, T70 | the same (30) |
| 98 | `twait.f` | `1111 0000 1110 1000` | 1 | A115, A420, T49 to T52, T61, T75, T267 to T270, T353 | |
| 99 | `twait.f.nb` | `1111 0000 1110 1001` | 1 | A115, A420, T49 to T52, T62, T267 to T270, T353 | Z with a stopped generator (23) |
| 100 | `pbread[.nb] rd,sel` | `1111 0ddd 0nS1 cccc` | 512 | A138, A405, B39 to B52, B206, B209 to B216, T171 | against A192 (5); Z of the plain form for the hart that is not the owner (24) |
| 101 | `pbwrite[.nb] sel,rs` | `1111 0sss 1nS1 cccc` | 512 | A138, A405, B39 to B52, B207, B209 to B216, T172 | the same (5, 24) |
| 102 | does nothing | `0000 xxxx xxxx 1111` (256), `1110 xxxx xx11 xxxx` (1,024), `1111 0xxx 1110 1xxx` but 0xF0E8 and 0xF0E9 (62), `1111 0xxx 1100 1xxx` (64) | 1,406 | A192, A420, T66, T177, T178, T185 | which words an "unlisted sub-code" means (2) |

The other 32,448 words are not claimed (`defined` = 0): the manual gives them no row and says nothing certain about them, see (1) to (4). By opcode: 0: 3,745, 1 to 3: 6,144, 4: 1,984, 5: 1,015, 7: 3,352, 8: 1,504, 0xA: 4,032, 0xB: 4,032, 0xC: 1,920, 0xD: 1,920, 0xE: 2,800. Opcodes 6, 9 and 0xF are described completely.

## Choices

They stand in the order in which they come up in the model; 34 was added last. Each entry: what the manual says, **what I took** and why, and what the other reading would change. The kind stands in front: *contradiction* (two places say different things), *unclear*, *silent*.

### Which words are defined

**1. `evs` and `evc` against "do nothing"** (contradiction). A192: "system codes 13 to 15 ... do nothing". I14 gives codes 13 and 14 with n = 4 to 7 to `evs` and `evc`. **Taken: I14 for its eight words.** It is the later page and says exactly what they do. The other 504 words of codes 13 and 14 (n below 4, or another bit set) are not claimed, because the only sentence about them is the one that I14 has overtaken.

**2. What an "unlisted sub-code" is** (unclear). A192: "the other unlisted sub-codes do nothing (the PC advances)"; A153 calls `f` "a function or sub-code". **Taken: a sub-code is a field that the table calls `f`; a value of `f` in no row does nothing, whatever the other bits are.** That gives system code 15 (256 words) and f = 6 and 7 of opcode 0xE (1,024 words). Words that break a layout in another way (a printed 0 that is 1, `o v` = 1 0 in `low`/`high`/`rel`) are not claimed. A wider reading would claim that all 32,448 words outside the table do nothing.

**3. "Bit 3 = flags only"** (unclear). A165 says it in the row of `cmp` and `test`, as if it held for every ALU function; A192 says that unlisted sub-codes do nothing. For `add` with bit 3 = 1 the two give different results. **Taken: only the four listed pairs (`cmp`, `test`, `cpc`, `par`).** 1,536 words with bit 3 = 1 are not claimed.

**4. Bit 3 of opcode 8** (contradiction). A192: `waitp` "ignores bits 11 to 9, 4 and 3", "`waitp2` (bit 5 = 1) ignores bit 3". I12 and I13 use bit 3 = 1 for `waitm` and `waite`. **Taken: bit 3 = 1 selects the rows of isa3.md, only their exact layouts are claimed; with bit 3 = 0 `waitp` still ignores bits 11 to 9 and 4.** 1,504 words with bit 3 = 1 (for example `waitm` with bit 4 = 1) are not claimed.

**5. `pbread` and `pbwrite` against "do nothing"** (contradiction). A192 lists the rows of opcode 0xF and says that the other words do nothing. T171 and T172 give 1,024 of those to `pbread` and `pbwrite` ("built"), B206 to B216 say what they do. **Taken: T171 and T172.** B217 explains it: "these words were no-ops before the unit was added", so A192 is out of date. T185 even reports a measurement of "1,150 no-ops" among the 2,048 words with bit 11 = 0: that is 1,024 + 62 + 64, so the test it describes counts the Protocol Block words as no-ops.

### Time and waiting

**6. The bit that `shl` and `shr` shift in** (silent). A145 says only where the bit shifted out goes. **Taken: 0**, the usual meaning, and the reason for having `rlc` and `rrc` beside them.

**7. A `.to` wait that starts when the period is already over** (contradiction). I18: it "gives up at once". A121: it "gives up at the next timer unit"; A99: "only on such a tick". **Taken: A99 and A121**, the exact rule. With `tpre 0` both are the same tick; with `tpre n` the wait lasts up to 2^n ticks. The same words "at once" stand in A97 and O322 for a late `twait`, and A99 corrects them ("at the next unit edge").

**8. A wait for the end of the period while the timer is frozen** (unclear). A121: "`.frz` stops the timer on match"; P91: a `twait` with the count held "above 1 ... would never end". **Taken: the freeze stops the timer and nothing else.** So such a wait still ends while the timer is frozen if the count stands at 1 or 0 (that is what P91's "above 1" implies) and the unit on its last tick; the `twait` loads the count, sets the late flag if the count was 0, and leaves the timer frozen, because A123 names only `tset` and `tsetr` as unfreezing. The other reading is that nothing ends while frozen.

**34. The ticks inside a prescaled unit while the timer is frozen** (silent). A121 and A123 speak of "the timer" that stops and is unfrozen, A99 of a unit of 2^n ticks whose last tick moves the count. Nothing says whether the position in the unit goes on while the count is held. **Taken: it stands too**, since "stops the timer" is said of the timer as a whole. The other reading is that only the count is held and the unit goes round. For it speaks P91, which names "above 1" as the only case that never ends: with a standing unit and `tpre n`, n > 0, a `twait` at count 1 mostly never ends either. With `tpre 0` the two readings are the same. With n > 0 the state `n_unit` differs in every frozen tick, but a firmware sees it only in a `twait` or `.to` wait that runs while the timer is frozen with a count of 1 or 0, because `tset`, `tsetr` and `tpre` restart the unit anyway. For the other reading, section 5 of the model would let `t_unit` go on and hold only `t_count` when `s_freeze` = 1.

**9. The hart that does not own the Protocol Block, in `rxarm` and `txframe`** (silent). A428 says of `rxwait` that it sets Z = 1 "without waiting", B216 of `pbread` and `pbwrite` that "neither stalls"; of `rxarm` and `txframe` only that they "do nothing" (A405, A428). **Taken: they do not wait either.** An instruction that does nothing for this hart has nothing to wait for.

**10. Whether `pbread` and `pbwrite` wait**: settled by B48, B51, B52 and B213 (the plain form repeats the access in the next tick, `.nb` never waits). I had chosen the same before I had the page. The mark is gone from the model.

**11. The count in the tick of a `tpre`** (silent). A99: "the unit restarts at ... `tpre`; the count drops on the last tick of each unit". **Taken: the tick of the `tpre` still belongs to the old unit; if it was its last tick the count drops, then the unit starts at 0 with the new n.** Coming from `tpre 0`, where every tick is a last tick, the count always drops. The other reading (no drop) moves the end of the period by one tick or one unit.

**12. When `djnz` branches** (silent). A116: "Decrement and branch". **Taken: when rd - 1 is not 0**, from the name and from O394 to O397 (a register of 8 gives "8 times"). So rd = 0 becomes 255 and branches.

**13. The PC after a `halt`** (silent). **Taken: the next word**, as after every instruction of one tick. The other reading is that it stays at the `halt`. The host can tell them apart: STATUS shows the PCs (A226, A228).

**14. The return address** (silent). A110 and A372 say how `ret` uses it, not what a call stores at the end of a segment. **Taken: the word that would follow by A371** (511 gives 0 and 1023 gives 512), also for `lcall`; `ret` leaves the return address as it is, so a second `ret` goes to the same place. A second call overwrites it ("one level", A110).

**15. What `tgeth` and `tgetl` read** (unclear). A106: "Read the timer"; A99: they "count units". **Taken: the count, which is what is left of the period, as it stands before this tick counts.** Another reading is the time that is over.

### Registers and flags

**16. The end at which `shin` takes the bit in** (silent). A119: "Shift one bit in"; A171: "l = LSB first". **Taken: `shin` shifts left and the pin goes into bit 0; `shin.lsb` shifts right and the pin goes into bit 7.** Only so do eight of them give the byte in the order that the name says, and it mirrors `shout`.

**17. Bits 5 to 7 of `gpi`** (silent). There are five general inputs (O210). **Taken: gpi0 to gpi4 in bits 0 to 4, the others 0.**

**18. `rd` when `rxb.nb` or `rxp.nb` finds nothing** (silent). A146 gives only Z = 1. **Taken: `rd` is kept.** The other reading is that it gets whatever the empty FIFO shows.

**19. A run bit that is cleared between the two clocks** (silent). A149 says that a load's late write "still lands" in a soft reset. **Taken: the byte of a load and a held `.h` write also land when only the run bit falls**, because they belong to an instruction that has run. T353 says that a stop takes effect in the clock it lands in, but only for the tick generator.

**20. `rxwait` and `rxbytes` on core 1**: settled by B896 (`rxwait` sets Z, `rxbytes` writes 0). I had chosen the same from A386. The mark is gone from the model.

**21. `rd` of a `pbread.nb` that would stall**: settled by B213 (it "does nothing") and B805 ("nothing changed"). I had chosen the same. The mark is gone from the model.

**22. Flags of instructions of which nothing is said** (silent). A144 lists what keeps Z and C. The list lacks `nop`, `halt`, `twait`, `twait.t`, `tset`, `tsetr`, `plaunch`, `plaunchr`, `pelsel`, `capon`, `capoff`, `rxarm`, `txframe`, `rxbytes`, `evs`, `evc`, `ldx`, `stx`, and it does not say that `shin`, the FIFO instructions and `rxwait`, which set Z, keep C. **Taken: a flag of which nothing is said is kept.**

**23. `twait.f.nb` with the generator stopped** (contradiction). T62, A115 and A420: "Z = 1 if none was pending"; T353: "Z = not `ready`", and T51 and T75: a stopped generator "is always ready". So a stopped generator gives Z = 1 by the first and Z = 0 by the second. **Taken: Z = 0 (T353)**, the exact definition, in line with `twait.f`, which goes on. A firmware that polls with `twait.f.nb` and forgot the `tfn` sees a tick every time.

**24. Z of a plain `pbread` or `pbwrite` of the hart that is not the owner** (unclear). B212: Z = 0 "when the access completes (also the blocking form)"; B215 and B216: for the other hart "both forms do nothing: `pbread` writes 0, the `.nb` form sets Z = 1, and neither stalls". **Taken: the plain forms keep Z for this hart**, because they "do nothing" and B216 names every exception. The other reading is that such an access counts as completed and gives Z = 0. (My first choice for the whole question, made without the page, was wrong in two of its cases: see [below](#where-the-model-is-not-blind).)

**25. The CRC step** (silent). A298 to A301 give the alignment, the polynomials and the start values, not the operation. **Taken: for each bit fed, the bit that leaves the register xor the new bit decides whether the polynomial is xored in after the shift.** With the values of A300 and A301 this gives the published check values of CRC-16/CCITT, CRC-15/CAN, CRC-16/USB and CRC-5/USB for "123456789".

### Pins, launcher, tick generator, memory

**26. `shout` and the enable bit** (silent). A118: "Shift one bit out"; A147 says that `rel` is "the open-drain form of `high`". O214: each pin is input, push-pull or open drain "per instruction". **Taken: `shout` is a `low` or a `high` of its pin, so it also enables the pin; with `.od` it is a `low` or a `rel`, so a 1 clears the enable bit and the output bit.** The other readings: plain `shout` leaves the enable bit; `.od` with a 1 leaves the output bit. In the UART example (O390 to O401) the pin is enabled before the first `shout`, so it does not tell.

**27. `twait.t` and a launch on the same pin in the same clock** (silent). A319 lets the launch win against "a plain write (`low`, `high`, `rel`, `shout`, `wrp`, `woe`)"; `twait.t` is not in that list. **Taken: the launch wins here too.**

**28. An enable launch that fires in the clock in which a `.h` write lands** (unclear). A323, I46 and O831 describe a launch that fires in the clock in which the `.h` instruction runs (clock A): it lasts one clock and is then undone. For one that fires in clock B nothing is said; "the clock between" of I43 and I44 can mean either clock. **Taken: "all eight land as they were when the instruction ran" (I46) holds here too, so the launch is lost at once and never seen.** For output bits both readings of "the clock between" give the same result, because the mask decides in both clocks. So the defect is a little wider than those three places say. (They cite the first entry of `errata.md`, a page that was not given to me.)

**29. The accumulator while the fraction is off** (unclear). T37: at the end of a period it becomes acc + k or acc + k - M; T24: with k = 0 or k >= M "the fraction is off and every period is N". **Taken: it keeps its value.** With k = 0 both say the same; with k >= M they differ, which can be seen only if k or M is written again without a new `tfn`.

**30. `tfk` or `tfm` in the clock in which a period ends** (unclear). T70: they "take effect at the next period end". **Taken: the period end of that very clock still uses the old values.** They are written at the edge that ends the clock.

**31. `tfn` with N = 0, and a tick in the clock of a `tfn`** (unclear). T267: "a start clears the pending tick"; T58: "N = 0 stops". **Taken: N = 0 clears a pending tick like every other `tfn`; a tick in the clock of the `tfn` is dropped; if another one was still pending in that clock the late flag is set (T269 read literally).** The other reading: N = 0 is no start and leaves the pending tick.

**32. A store that the frame buffer rule drops** (silent). A269 and A373: "dropped". **Taken: it takes one tick and asks for the port like any other store, can be refused and then waits**, only nothing is written (`q_mem_drop`). The other reading is that it never asks for the port.

**33. Bits 6 and 7 of `gpo`** (silent). There are six general outputs (O213). **Taken: gpo0 to gpo5 take bits 0 to 5.**

## Contradictions and gaps without effect on the model

Here the manual can be improved, but another place of it says clearly what is meant.

- **`ld` and `st` "never stall"** (B196, B197). A287 says that a refused one waits one tick and sets the steal flag. The model follows A287.
- **The encoding table is not complete.** A155 to A190 have no row for `rxp` and `txp` (only A383: "the host FIFO instructions with bit 2 set"), for `and` with bit 4 (only A145), for opcode 0xF and for the words of isa3.md. A192, which names what opcode 0xF holds, leaves out `pelper` (A337) as well as `pbread` and `pbwrite`.
- **What counts units** (A99): `tset`, `tsetr`, `twait`, `waitp.to`, `tgeth`, `tgetl`. `waitp2.to`, `waitm.to`, `waite.to`, the period event of `waite` and `twait.t` are missing; they follow from "as for `waitp`" (A122, I16) and "`twait`, and ..." (I11).
- **"Modulo 512"** (A207, `jtab`) and "511 is followed by 0" (A211: "a jump past word 511") are from the 512-word program. With ten PC bits they mean: bit 9 stays (A371).
- **The generator is "frozen otherwise, like the hart timer"** (T47). They are not alike: the timer counts ticks of the hart (A148), the generator counts clocks, also the other hart's, and a stop between the clocks costs it one (A420, T353).
- **`rxarm` "waiting while a frame is being sent"** and "arming is ignored while the transmitter is busy" (both A428). The first is the instruction, the second the unit. In the model the hart waits and the request leaves in the tick in which it ends. Whether the unit then ignores it (capture armed, A428), like a `txframe` while the receiver is armed, is not in the model.
- **Registers "are written at the clock edge that ends this clock"** (O252). A load (A285) and a `.h` write (I41) come one clock later.
- **A `twait` or a `.to` wait "ends at once"** (A97, A121, I18, O322) holds for `tpre 0` only (A99), see (7).

## How to connect the model

- **When to look.** `s_` is the state at the start of a clock of the hart (clock A), `n_` the state at the start of its next own clock, two clocks later. The `w_` inputs are read in clock A, but `w_mem_rdata`, `w_run_b` and `w_fire_b*` in clock B. The `q_` outputs are the requests of clock A.
- **Compare only where something is claimed.** Only when `defined` = 1: an undefined word runs in the model like a `nop`, which means nothing. A field (`q_fifo_data`, `q_mem_addr`, `q_arm_off`, ...) only when its request bit is 1. `n_tg_left` only when `n_tg_n` is not 0; `n_tg_acc` only when 0 < k < M (29).
- **States that a hart can be in.** The manual speaks only of these, and the model keeps them (proved, see below): `s_unit` is at most 2^n - 1; `s_tg_left` is 1 to 65,536 when N is not 0; no tick is pending when N = 0.
- **`s_tg_left`** is the number of clocks left of the period, the present one included, however the circuit counts them (T35 to T37 describe a down counter, a flag for the last clock and a one-clock extension).
- **Core 1.** `w_tx_busy`, `w_rx_busy`, `w_rx_good`, `w_rx_len` and `w_fb_locked` are 0, and `q_rx_arm`, `q_tx_frame`, `q_cap_on` and `q_cap_off` go nowhere (A386, B896).
- **Outside the model:** soft reset (A149), the debug unit (T353), the pads and their timing rule (A71, O268), the arbitration between the cores (A385), and what a unit does with a request (bit 6 of a delay line register, D54; the `err` flag of the launcher, A319; what a `pbread` pops, B206).

## What was checked

`isa_check.py` runs `isa_step.v` tick by tick in Icarus Verilog 11. The expected values are worked out by hand from the manual, and in a single-tick case everything that is not named must stand still, for all four values of Z and C.

| File | What it runs |
|---|---|
| `cases_1_alu.py` | immediate, ALU, branch and CRC instructions; the published CRC check values of "123456789" |
| `cases_2_time.py` | timer, prescaler, late flag, freeze, `twait`, `waitp`, `waitp2`, `waitm`, `waite`, event flags; the rule n <= P - 1 of P28 at its limit |
| `cases_3_pins.py` | pin instructions, `.h` writes, `twait.t`, launches in clock A and B |
| `cases_4_units.py` | FIFOs, shared memory, launcher, delay lines, capture, frame line, Protocol Block |
| `cases_5_ticks.py` | the tick generator clock by clock, and nine settings over 400 periods against the formula i N + floor(i k / M) of T21, which the model does not use |
| `cases_6_words.py` | all 65,536 words against the layouts of the manual, the same words on a stopped hart, and the UART program O390 to O401 with the byte of O406 |

Beside it, in `tmp/`:

- `props.py` proves general rules with Yosys, for every state and every word: a hart that does not run changes and asks nothing; a tick in which the hart stays moves only timer, generator and launches (A287); the late flags are sticky; the state ranges above are kept; one instruction asks for one thing and changes one register at most. Two false rules as a control are refuted.
- `plant.py` plants one fault at a time in a copy of the model (an operator, a constant, a bit index, a missing case label) and runs the cases on it. Of 515 faults the cases notice 510; for the other 5 Yosys proves that the outputs stay the same for every input (four default values that reach no output, and a constant above the top bit of a sum). An earlier run had found gaps that are closed now: the parity forms had no case with an even number of ones other than 0, two launch cases and one `pelsel` case were missing.
- `table.py` compares the [table above](#instruction-forms), which was typed by hand, with the decoder of the model for all 65,536 words: form, layout and number of words agree.
- `cites.py` prints the line of the manual behind each reference, to check the line numbers by eye.

All these programs start Icarus and Yosys with a limit of 2 GB and a time limit. An early version of `plant.py` had none: a planted fault turned the counter of a `generate` loop around, and the compiler took 40 GB before it was stopped.

These checks compare the model with my reading of the manual. They cannot find a place that I read wrongly twice.

## Where the model is not blind

The model and the choices 1 to 33 were written before anything was known of the circuit. Then the coordinator, who had first results of the proof, sent two points. They told me where the circuit and the model differ:

1. **Z of `pbread` and `pbwrite`.** He wrote that the plain forms, and `.nb` on the hart that is not the owner, are described in `pblock.md`, and gave me the page. I read its passages on these two instructions, on `.nb` and on the owner (with a few neighbouring lines) and corrected the model from B212 to B216. My two guesses had been wrong: the plain forms kept Z for the owner too (B212: Z = 0), and `.nb` gave Z = 0 on the hart that is not the owner (B216: Z = 1). Choice 24 as it stands now is the one case that the page leaves open.
2. **The ticks inside a prescaled unit under `.frz`.** He wrote that the manual does not say that they go on; so in the circuit they do. I did not change the model, because the text does not decide it: it is choice 34, and the proof will differ there.

I have not opened the circuit, its tests or its tools, and I have not seen a result of the proof beside these two points and the number of groups that passed (8 of 12 at that time).
