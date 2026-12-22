// 코어 하나의 1 KB 공유 SRAM(data memory, frame buffer, 확장 영역)과 hart, host, 선로 장치 사이의 포트 중재기
`default_nettype none

// One 512 x 16 single-port SRAM per core. Byte address b (10 bits): word b[9:1], byte
// b[0] = 0 in bits 15:8, 1 in bits 7:0 (the frame buffer layout of the line units).
// Map of core 0: bytes 0x000-0x07F data memory, 0x200-0x27F the 128-byte frame buffer
// of the line units (ld/st 0x20-0x9F), the rest for later use.
//
// Every clock edge does at most one SRAM access. Priority at an edge:
//   1. power-up zero fill: the first 128 clocks after rst_n write 0 to words 0 to 63
//      (data memory) and 256 to 319 (frame buffer), which were reset flip-flops before.
//      The host cannot finish a DATA_W or a CTRL run in fewer clocks (SPI at most clk/8).
//   2. host (x_req): a host read or write that must happen at this edge (the SPI byte it
//      answers is loaded one clock later). A read of the word the host asked for ahead
//      (p_req, p_word) and that was read at a free edge needs no access (read-ahead).
//   3. line unit, urgent: the write queue is full or its head has waited QAGE clocks,
//      or the read cache has lacked the unit's word or the next one for LAGE clocks.
//   4. hart (h_req): the ld/st of the hart executing in this cycle, granted at the end
//      of the cycle (h_gnt). A load's byte comes out in the next cycle (h_rdata).
//   5. line unit write queue, then the host read-ahead, then the read cache fill.
// A hart request refused at its edge (by 1 to 3) is a steal: the hart stalls one tick
// (pe_core retries the instruction) and steal pulses for the sticky flag of the top
// level. h_gnt depends only on host and line-unit requests, never on what a hart did,
// so a hart's timing is exact whenever no steal happens.
//
// Line units (the shift unit SU in line mode, for 10BASE-T, USB and RMII frames) read and
// write the frame buffer through a read cache and a write queue of four words each: RMII at
// 100 Mbit/s moves one word every 8 clocks, and two harts doing ld/st back to back hold
// the port for at most 19 edges in the repository's firmware. A load and a host read see
// a word that is still in the write queue (forwarded), and a store or host write to such
// a word also changes its queued copy, so a read always returns the last write accepted
// for its word. A transmitter and a receiver never run at once (the top level arms one
// only while the other is idle and starts a transmitter only with the queue empty), so
// the cache does not look at the queue.
module pe_shm #(
    // The zero fill lasts 2^FILL clocks. Only formal/run_formal_shm.sh changes it (a
    // short fill, so its proofs reach the traffic after it in a few clocks); the chip
    // needs 7.
    parameter FILL = 7,
    // 0: no line unit on this instance (l_start, l_busy and w_we tied to 0 by the parent,
    // u_shm1). The write queue then never holds a word, so its count is the constant 0 and
    // synthesis drops the queue, the forwarding and their flip-flops.
    parameter LINE = 1
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,      // soft reset: the read cache stops (queued writes stay)
    // Hart port: the executing hart of this cycle.
    input  wire        h_req,
    input  wire        h_we,
    input  wire [9:0]  h_addr,
    input  wire [7:0]  h_wdata,
    output wire        h_gnt,
    output wire [7:0]  h_rdata,    // byte of the load granted at the last edge
    // Host port.
    input  wire        x_req,
    input  wire        x_we,
    input  wire [8:0]  x_word,
    input  wire [15:0] x_wdata,
    input  wire [15:0] x_bm,       // bit mask of a write (1 = write the bit)
    output wire [15:0] x_rdata,    // the word of the last host read, held
    input  wire        p_req,      // read-ahead: the host will read p_word
    input  wire [8:0]  p_word,
    // Line unit read (a transmitter): it reads l_raddr combinationally, word by word up.
    input  wire        l_start,    // first clock of a frame: the first word is l_sw
    input  wire [8:0]  l_sw,
    input  wire        l_busy,
    input  wire [8:0]  l_raddr,
    output wire [15:0] l_rdata,
    output wire        l_hit,      // l_raddr is in the cache (checks)
    // Line unit write (a receiver).
    input  wire        w_we,
    input  wire [5:0]  w_a6,       // frame buffer word 0x100 + w_a6
    input  wire [15:0] w_data,
    output wire        w_full,
    output wire        w_pend,     // words still in the queue
    // SRAM write at this edge (capview in pe_capture).
    output wire        s_wr,
    output wire [8:0]  s_word,
    output wire        steal,
    // BIST port of the macro (pe_mbist). bist_hold keeps the functional port idle (no
    // access reaches the macro) and drops the host read-ahead word, which the test
    // overwrites. All are 0 unless the host runs MBIST.
    input  wire        bist_en,
    input  wire        bist_hold,
    input  wire        bist_men,
    input  wire        bist_wen,
    input  wire        bist_ren,
    input  wire [8:0]  bist_addr,
    input  wire [15:0] bist_din,
    output wire [15:0] bist_dout   // A_DOUT of the macro
`ifdef FORMAL
    , output wire       dbg_init,  // zero fill under way
    output wire [2:0]   dbg_qn,    // words in the write queue
    output wire         dbg_pop,   // the queue head is written at this edge
    output wire         dbg_lmiss, // the cache lacks the unit's word or the next one
    output wire [8:0]   dbg_a0     // first word of the cache window
`endif
);

  localparam [2:0] QAGE = 3'd7;
  localparam [1:0] LAGE = 2'd3;

  // ---- power-up zero fill ----
  reg  [7:0]  ic;
  wire        init = !ic[FILL];

  // ---- line unit read cache: words a0 to a0 + 3 ----
  reg  [8:0]  a0;
  reg  [15:0] c0, c1, c2, c3;
  reg  [3:0]  v;
  reg  [1:0]  lage;
  wire [8:0]  ld_off  = l_raddr - a0;
  wire        shift   = l_busy && (ld_off == 9'd1);
  assign l_rdata = (ld_off == 9'd1) ? c1 : (ld_off == 9'd2) ? c2 : (ld_off == 9'd3) ? c3 : c0;
  assign l_hit   = (ld_off[8:2] == 7'd0) && v[ld_off[1:0]];
  wire [1:0]  lr_idx  = !v[0] ? 2'd0 : !v[1] ? 2'd1 : !v[2] ? 2'd2 : 2'd3;
  wire [8:0]  lr_word = a0 + {7'd0, lr_idx};
  wire        lr_need = l_busy && (v != 4'b1111);
  wire        lr_miss = l_busy && !(v[0] && v[1]);
  wire        lr_urg  = lr_miss && (lage == LAGE);

  // ---- line unit write queue, four words, head at 0 ----
  // The line units write only the frame buffer, words 0x100 to 0x13F: the port carries
  // bits 5:0 and FBW is added here, so a queued word keeps bits 5:0 only.
  localparam [2:0] FBW = 3'b100;
  wire [8:0]  w_word = {FBW, w_a6};
  reg  [5:0]  qw0, qw1, qw2, qw3;
  reg  [15:0] qd0, qd1, qd2, qd3;
  reg  [2:0]  qn_q;
  wire [2:0]  qn = LINE ? qn_q : 3'd0;
  reg  [2:0]  qage;
  assign w_full = (qn == 3'd4);
  assign w_pend = (qn != 3'd0);
  wire        wq_urg = w_full || (w_pend && qage == QAGE);

  // Queued entries that hold the hart's word and the host's word: the forwarding below
  // and the merge of a hart or host write (md0 to md3) use the same compares.
  function [3:0] qhit(input [8:0] wd, input [2:0] n,
                      input [8:0] w0, input [8:0] w1, input [8:0] w2, input [8:0] w3);
    qhit = {n > 3'd3 && w3 == wd, n > 3'd2 && w2 == wd, n > 3'd1 && w1 == wd,
            n > 3'd0 && w0 == wd};
  endfunction
  wire [3:0]  h_hit = qhit(h_addr[9:1], qn, {FBW, qw0}, {FBW, qw1}, {FBW, qw2}, {FBW, qw3});
  wire [3:0]  x_hit = qhit(x_word, qn, {FBW, qw0}, {FBW, qw1}, {FBW, qw2}, {FBW, qw3});
  // Newest queued word for an address (forwarding to loads and host reads).
  function [16:0] qfind(input [3:0] hit,
                        input [15:0] d0, input [15:0] d1, input [15:0] d2, input [15:0] d3);
    begin
      qfind = 17'd0;
      if (hit[0]) qfind = {1'b1, d0};
      if (hit[1]) qfind = {1'b1, d1};
      if (hit[2]) qfind = {1'b1, d2};
      if (hit[3]) qfind = {1'b1, d3};
    end
  endfunction
  wire [16:0] h_fwd = qfind(h_hit, qd0, qd1, qd2, qd3);
  wire [16:0] x_fwd = qfind(x_hit, qd0, qd1, qd2, qd3);

  // ---- host read-ahead buffer ----
  reg  [8:0]  pw;
  reg  [15:0] pd;
  reg         pv;
  wire        p_hit  = x_req && !x_we && pv && (pw == x_word);
  wire        p_need = p_req && !(pv && pw == p_word);

  // ---- arbitration for this edge ----
  wire sel_x  = !init && x_req && !p_hit;
  wire sel_wu = !init && !sel_x && wq_urg;
  wire sel_lu = !init && !sel_x && !wq_urg && lr_urg;
  wire busy_u = init || sel_x || wq_urg || lr_urg;
  wire sel_h  = !busy_u && h_req;
  wire sel_wq = !busy_u && !h_req && w_pend;
  wire sel_p  = !busy_u && !h_req && !w_pend && p_need;
  wire sel_lr = !busy_u && !h_req && !w_pend && !p_need && lr_need;
  assign h_gnt = sel_h;
  assign steal = h_req && !sel_h;

  reg         s_men, s_we;
  reg  [8:0]  s_addr;
  reg  [15:0] s_din, s_bm;
  always @* begin
    s_men  = 1'b0;
    s_we   = 1'b0;
    s_addr = 9'd0;
    s_din  = 16'd0;
    s_bm   = 16'hFFFF;
    if (init) begin
      s_men  = 1'b1;
      s_we   = 1'b1;
      s_addr = {ic[6], 2'b00, ic[5:0]};
    end else if (sel_x) begin
      s_men  = 1'b1;
      s_we   = x_we;
      s_addr = x_word;
      s_din  = x_wdata;
      s_bm   = x_bm;
    end else if (sel_wu || sel_wq) begin
      s_men  = 1'b1;
      s_we   = 1'b1;
      s_addr = {FBW, qw0};
      s_din  = qd0;
    end else if (sel_lu || sel_lr) begin
      s_men  = 1'b1;
      s_addr = lr_word;
    end else if (sel_h) begin
      s_men  = 1'b1;
      s_we   = h_we;
      s_addr = h_addr[9:1];
      s_din  = {h_wdata, h_wdata};
      s_bm   = h_addr[0] ? 16'h00FF : 16'hFF00;
    end else if (sel_p) begin
      s_men  = 1'b1;
      s_addr = p_word;
    end
  end
  assign s_wr   = s_men && s_we;
  assign s_word = s_addr;

  wire [15:0] dout;
  assign bist_dout = dout;
  pe_sram512bm u_sram (
      .clk  (clk),
      .men  (s_men && !bist_hold),
      .we   (s_we),
      .addr (s_addr),
      .wdata(s_din),
      .bm   (s_bm),
      .rdata(dout),
      .bist_en  (bist_en),
      .bist_men (bist_men),
      .bist_wen (bist_wen),
      .bist_ren (bist_ren),
      .bist_addr(bist_addr),
      .bist_din (bist_din)
  );

  // What the last edge read, so its word can be routed in this cycle.
  reg         lane, hf_v, x_sram, rd_l, rd_p;
  reg  [15:0] hf_d, xq;
  reg  [8:0]  rd_lw, rd_pw;
  wire [15:0] h_word = hf_v ? hf_d : dout;
  // A host read whose word was in the write queue has that word in xq already (loaded at
  // the read's edge); one that read the SRAM (x_sram) takes dout in its clock and keeps it
  // in xq.
  assign h_rdata = lane ? h_word[7:0] : h_word[15:8];
  assign x_rdata = x_sram ? dout : xq;

  wire        push = w_we && !w_full;
  wire        pop  = sel_wu || sel_wq;
  wire [2:0]  qslot = qn - {2'd0, pop};   // index the pushed word lands at
  // A hart or host write at this edge also goes into a queued copy of its word (the
  // queue writes it later and must not undo it).
  // (s_addr is h_addr[9:1] when sel_h and x_word when sel_x.)
  wire [3:0]  mhit = ({4{sel_h && h_we}} & h_hit) | ({4{sel_x && x_we}} & x_hit);
  wire [15:0] md0  = mhit[0] ? (qd0 & ~s_bm) | (s_din & s_bm) : qd0;
  wire [15:0] md1  = mhit[1] ? (qd1 & ~s_bm) | (s_din & s_bm) : qd1;
  wire [15:0] md2  = mhit[2] ? (qd2 & ~s_bm) | (s_din & s_bm) : qd2;
  wire [15:0] md3  = mhit[3] ? (qd3 & ~s_bm) | (s_din & s_bm) : qd3;

  // Next cache window: shift, then the word read at the last edge, then drop a word
  // written at this edge.
  wire [8:0]  a0_n  = shift ? a0 + 9'd1 : a0;
  wire [8:0]  f_off = rd_lw - a0_n;
  wire [8:0]  s_off = s_addr - a0_n;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ic   <= 8'd0;
      a0   <= 9'd0;
      c0   <= 16'd0; c1 <= 16'd0; c2 <= 16'd0; c3 <= 16'd0;
      v    <= 4'd0;
      lage <= 2'd0;
      qw0  <= 6'd0; qw1 <= 6'd0; qw2 <= 6'd0; qw3 <= 6'd0;
      qd0  <= 16'd0; qd1 <= 16'd0; qd2 <= 16'd0; qd3 <= 16'd0;
      qn_q <= 3'd0;
      qage <= 3'd0;
      pw   <= 9'd0;
      pd   <= 16'd0;
      pv   <= 1'b0;
      lane <= 1'b0;
      hf_v <= 1'b0;
      hf_d <= 16'd0;
      x_sram <= 1'b0;
      xq   <= 16'd0;
      rd_l <= 1'b0;
      rd_lw <= 9'd0;
      rd_p <= 1'b0;
      rd_pw <= 9'd0;
    end else begin
      if (init) ic <= ic + 8'd1;

      // Loads and host reads.
      lane <= h_addr[0];
      hf_v <= h_fwd[16];
      hf_d <= h_fwd[15:0];
      x_sram <= sel_x && !x_we && !x_fwd[16];
      if (x_sram) xq <= dout;
      if (sel_x && !x_we && x_fwd[16]) xq <= x_fwd[15:0];
      if (p_hit) xq <= pd;
      rd_l  <= sel_lu || sel_lr;
      rd_lw <= lr_word;
      // A receiver word for the same word pushed at the read-ahead edge is newer than
      // what the SRAM gives: that read-ahead is dropped.
      rd_p  <= sel_p && !(push && w_word == p_word);
      rd_pw <= p_word;

      // Read-ahead buffer: filled from the read of the last edge, dropped by a write of
      // its word (into the SRAM or into the queue).
      if (rd_p) begin
        pw <= rd_pw;
        pd <= dout;
        pv <= 1'b1;
      end
      if ((s_wr && s_addr == (rd_p ? rd_pw : pw)) || (push && w_word == (rd_p ? rd_pw : pw)))
        pv <= 1'b0;
      if (bist_hold) pv <= 1'b0;

      // Write queue: merge a write of this edge, pop the head, push at the tail.
      qd0 <= md0; qd1 <= md1; qd2 <= md2; qd3 <= md3;
      if (pop) begin
        qw0 <= qw1; qd0 <= md1;
        qw1 <= qw2; qd1 <= md2;
        qw2 <= qw3; qd2 <= md3;
      end
      if (push) begin
        case (qslot[1:0])
          2'd0: begin qw0 <= w_word[5:0]; qd0 <= w_data; end
          2'd1: begin qw1 <= w_word[5:0]; qd1 <= w_data; end
          2'd2: begin qw2 <= w_word[5:0]; qd2 <= w_data; end
          default: begin qw3 <= w_word[5:0]; qd3 <= w_data; end
        endcase
      end
      qn_q <= qn + {2'd0, push} - {2'd0, pop};
      if (pop || !w_pend) qage <= 3'd0;
      else if (qage != QAGE) qage <= qage + 3'd1;

      // Read cache.
      if (clear || l_start) begin
        a0   <= l_sw;
        v    <= 4'd0;
        lage <= 2'd0;
      end else begin
        if (!lr_miss) lage <= 2'd0;
        else if (lage != LAGE) lage <= lage + 2'd1;
        a0 <= a0_n;
        if (shift) begin
          c0 <= c1; c1 <= c2; c2 <= c3;
        end
        begin : fill
          reg [3:0] vn;
          vn = shift ? {1'b0, v[3:1]} : v;
          if (rd_l && f_off[8:2] == 7'd0) begin
            vn[f_off[1:0]] = 1'b1;
            case (f_off[1:0])
              2'd0: c0 <= dout;
              2'd1: c1 <= dout;
              2'd2: c2 <= dout;
              default: c3 <= dout;
            endcase
          end
          if (s_wr && s_off[8:2] == 7'd0) vn[s_off[1:0]] = 1'b0;
          v <= vn;
        end
      end
    end
  end

`ifdef FORMAL
  assign dbg_init = init;
  assign dbg_qn   = qn;
  assign dbg_pop  = pop;
  assign dbg_lmiss = lr_miss;
  assign dbg_a0   = a0;
`endif

endmodule

// 512 x 16 SRAM with bit mask and memory enable, the port pe_shm needs. A write does not
// change the read output (A_REN = 0 then), so the last read word stays on A_DOUT.
module pe_sram512bm (
    input  wire        clk,
    input  wire        men,
    input  wire        we,
    input  wire [8:0]  addr,
    input  wire [15:0] wdata,
    input  wire [15:0] bm,
    output wire [15:0] rdata,
    input  wire        bist_en,
    input  wire        bist_men,
    input  wire        bist_wen,
    input  wire        bist_ren,
    input  wire [8:0]  bist_addr,
    input  wire [15:0] bist_din
);

  // Clock buffer above the macro clock pins (hardening flow only, PE_DLY_CELLS):
  // src/config.json places sram_clkb next to A_CLK (MANUAL_GLOBAL_PLACEMENTS) and keeps
  // it through the resizer steps (RSZ_DONT_TOUCH_RX). CTS then sees its input as the macro
  // sink and drives the macro from a buffer a few um away, instead of one leaf buffer
  // spread over several macros. Any other synthesis or simulation: a wire.
  wire sram_clk;
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_buf_16 sram_clkb (.A(clk), .X(sram_clk));
`else
  assign sram_clk = clk;
`endif

  // Data input buffers (hardening flow only, PE_DLY_CELLS): one buf_4 in front of every
  // A_DIN and A_BIST_DIN pin, kept through synthesis (keep) but left to the resizer: with
  // don't-touch the post-placement repair stops (RSZ-3006, it cannot insert a buffer in
  // front of a don't-touch pin). The repair steps
  // do not take the macro's input slew limit (0.595 ns, slow corner) as a target, and some
  // drivers of these pins are one-size cells (o21ai_1, nand2_1) 100 um and more away on
  // Metal3; without a buffer the extracted slew reached 0.74 ns (run F5t-d66). Any other
  // synthesis or simulation: wires.
  wire [15:0] sram_din, sram_bdin;
`ifdef PE_DLY_CELLS
  genvar gb;
  generate
    for (gb = 0; gb < 16; gb = gb + 1) begin : g_dinb
      (* keep *) sg13cmos5l_buf_8 u_dinb  (.A(wdata[gb]),    .X(sram_din[gb]));
      (* keep *) sg13cmos5l_buf_8 u_bdinb (.A(bist_din[gb]), .X(sram_bdin[gb]));
    end
  endgenerate
`else
  assign sram_din  = wdata;
  assign sram_bdin = bist_din;
`endif

  // Control and address input buffers (hardening flow only, PE_DLY_CELLS): one buf_4 in
  // front of every other macro input that logic drives (A_MEN, A_WEN, A_REN, A_ADDR, A_BM,
  // A_BIST_EN, A_BIST_MEN, A_BIST_WEN, A_BIST_REN, A_BIST_ADDR), kept and left to the
  // resizer like the data buffers, for the same reason: on run 1ea8457 an o21ai_1 drove
  // u_shm1 A_WEN to 0.785 ns, on run 9fd0271 a buf_1 drove u_capmem A_BIST_ADDR[4] to
  // 1.25 ns (limit 0.595 ns, slow corner). Any other synthesis or simulation: wires.
  wire        ren = !we;
  wire        sram_men, sram_we, sram_ren, sram_ben, sram_bmen, sram_bwen, sram_bren;
  wire [8:0]  sram_addr, sram_baddr;
  wire [15:0] sram_bm;
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_buf_8 u_menb  (.A(men),      .X(sram_men));
  (* keep *) sg13cmos5l_buf_8 u_web   (.A(we),       .X(sram_we));
  (* keep *) sg13cmos5l_buf_4 u_renb  (.A(ren),      .X(sram_ren));
  (* keep *) sg13cmos5l_buf_8 u_benb  (.A(bist_en),  .X(sram_ben));
  (* keep *) sg13cmos5l_buf_8 u_bmenb (.A(bist_men), .X(sram_bmen));
  (* keep *) sg13cmos5l_buf_8 u_bwenb (.A(bist_wen), .X(sram_bwen));
  (* keep *) sg13cmos5l_buf_8 u_brenb (.A(bist_ren), .X(sram_bren));
  genvar ga;
  generate
    for (ga = 0; ga < 9; ga = ga + 1) begin : g_addrb
      (* keep *) sg13cmos5l_buf_8 u_ab  (.A(addr[ga]),      .X(sram_addr[ga]));
      (* keep *) sg13cmos5l_buf_8 u_bab (.A(bist_addr[ga]), .X(sram_baddr[ga]));
    end
    for (ga = 0; ga < 16; ga = ga + 1) begin : g_bmb
      (* keep *) sg13cmos5l_buf_4 u_bmb (.A(bm[ga]), .X(sram_bm[ga]));
    end
  endgenerate
`else
  assign sram_men   = men;
  assign sram_we    = we;
  assign sram_ren   = ren;
  assign sram_bm    = bm;
  assign sram_ben   = bist_en;
  assign sram_bmen  = bist_men;
  assign sram_bwen  = bist_wen;
  assign sram_bren  = bist_ren;
  assign sram_addr  = addr;
  assign sram_baddr = bist_addr;
`endif

  RM_IHPSG13_1P_512x16_c2_bm_bist u_sram (
      .A_CLK      (sram_clk),
      .A_MEN      (sram_men),
      .A_WEN      (sram_we),
      .A_REN      (sram_ren),
      .A_ADDR     (sram_addr),
      .A_DIN      (sram_din),
      .A_DLY      (1'b1),
      .A_DOUT     (rdata),
      .A_BM       (sram_bm),
      .A_BIST_CLK (sram_clk),
      .A_BIST_EN  (sram_ben),
      .A_BIST_MEN (sram_bmen),
      .A_BIST_WEN (sram_bwen),
      .A_BIST_REN (sram_bren),
      .A_BIST_ADDR(sram_baddr),
      .A_BIST_DIN (sram_bdin),
      .A_BIST_BM  (16'hFFFF)
  );

endmodule
