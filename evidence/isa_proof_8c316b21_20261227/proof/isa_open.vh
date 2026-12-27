// 설명서 표에 없는 명령 낱말(0 으로 적힌 비트가 1)을 표에 있는 낱말로 옮기는 함수: 회로가 그 비트를 무시하는지 증명한다
//
// The table of the manual prints some bits of a word as 0. clean(w) is the word with these bits set to 0. The claim of
// the runs with ALL_WORDS, for each of the 65,536 words w: the circuit does with w what the model says of clean(w).
// Three kinds of words have a field value that the table does not list; the claim for them is:
//   evs, evc with bit 10 = 0 (events 0 to 3)          nothing happens, as for nop
//   low, high, rel with bits 1:0 = 10                  as low
//   ALU words with bit 3 = 1 but for f = 2 and 3       the flags of the word with bit 3 = 0; rd is not written
  function [15:0] clean(input [15:0] w);
    casez (w)
      16'b0000_1???_????_0010:  clean = w & 16'hFF0F;     // twait.t: bits 7 to 4
      16'b0000_????_????_0011,                            // tgeth, tgetl, txframe, rxbytes: bits 8 to 4
      16'b0000_????_????_0100,
      16'b0000_????_????_1001,
      16'b0000_????_????_1011:  clean = w & 16'hFE0F;
      16'b0000_????_????_0111:  clean = w & 16'hF1FF;     // pelsel: bits 11 to 9
      16'b0000_????_????_1100:  clean = w & 16'hF07F;     // tpre: bits 11 to 7
      16'b0000_?1??_????_1101,                            // evs, evc of events 4 to 7: bits 11 and 7 to 4
      16'b0000_?1??_????_1110:  clean = w & 16'hF70F;
      16'b0000_?0??_????_1101,                            // evs, evc of events 0 to 3: nothing
      16'b0000_?0??_????_1110:  clean = 16'h0000;
      16'b0000_????_????_????:  clean = w & 16'hF00F;     // nop halt twait capon capoff rxarm rxwait: bits 11 to 4
      16'b0001_????_????_????,                            // ldi, addi, cmpi: bit 8
      16'b0010_????_????_????,
      16'b0011_????_????_????:  clean = w & 16'hFEFF;
      16'b0100_????_????_?11?:  clean = w & 16'hFE17;     // shl shr rlc rrc: bits 8 to 5 (and 3: flags only)
      16'b0100_????_????_?01?:  clean = w & 16'hFFDF;     // sub, and, sbc and their flags-only forms: bit 5
      16'b0100_????_????_????:  clean = w & 16'hFFD7;     // mov add or xor adc: bit 5 (and 3: flags only)
`ifndef OPEN_CONTROL                                       // the control: without this row D_defined must fail
      16'b0101_110?_????_????:  clean = 16'h5C00;         // ret: bits 8 to 0
`endif
      16'b0101_111?_????_????:  clean = w & 16'hFFC0;     // jtab: bits 5 to 0
      16'b0111_????_??00_0?10:  clean = w & 16'hF3F8;     // pin word 10: low
      16'b0111_????_??00_0???:  clean = w & 16'hF3FB;     // low high rel: bits 11, 10 and 2
      16'b0111_????_??01_0???:  clean = w & 16'hFFFC;     // shin: bits 1 and 0
      16'b0111_????_??10_????:  clean = w & 16'hFE39;     // wrp, woe: bits 8 to 6, 2 and 1
      16'b0111_????_??01_1???,                            // rdp, gpo, gpi: bits 8 to 6 and 2 to 0
      16'b0111_????_??11_????:  clean = w & 16'hFE38;
      16'b1000_????_??0?_0???:  clean = w & 16'hF1EF;     // waitp: bits 11 to 9 and 4
      16'b1000_????_??0?_1???:  clean = w & 16'hFFEF;     // waitm: bit 4
      16'b1000_????_??1?_1???:  clean = w & 16'hFE2E;     // waite: bits 8 to 6, 4 and 0
      16'b1010_????_????_????:  clean = w & 16'hFFC0;     // tsetr: bits 5 to 0
      16'b1011_????_????_????:  clean = w & 16'hFE07;     // rxb txb rxp txp: bits 8 to 3
      16'b1100_????_1???_????,                            // plaunchr, ld and st with [ra]: bits 6 to 3
      16'b1101_????_1???_????:  clean = w & 16'hFF87;
      16'b1110_????_??00_????:  clean = w & 16'hFE3F;     // crc: bits 8 to 6
      16'b1110_????_??01_????:  clean = w & 16'hFFF8;     // crcset, crcpoly: bits 2 to 0
      16'b1110_????_??10_????:  clean = w & 16'hFE38;     // crcgh, crcgl: bits 8 to 6 and 2 to 0
      default:                  clean = w;
    endcase
  endfunction
  // flags only (bit 3) on an ALU function for which the table has no such word
  function flags_only(input [15:0] w);
    flags_only = (w[15:12] == 4'h4) && w[3] && (w[2:1] != 2'b01);
  endfunction
