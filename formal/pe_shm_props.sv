// pe_shm(코어 공유 SRAM 중재기)를 임의의 word 하나에 대한 참조 모델과 비교해 읽기 값, hart 허가, queue 지연, 영채움을 증명하는 formal 래퍼
`default_nettype none

// Claims, for every word w of the SRAM (the solver picks w = tw in sram_track_stub.v):
//   READ   a granted load, a host read and the line-unit cache return the last write
//          accepted for w (hart store, host write, or the receiver's word entering the
//          write queue), or 0 for a word of the data memory or the frame buffer that has
//          not been written since reset (the zero fill).
//   GRANT  at an edge with no host request, no queued receiver word and no transmitter
//          running, a hart request is granted (a hart is only ever stalled by the host
//          or a line unit), and nothing is granted that was not asked for.
//   QUEUE  a word pushed into the write queue is written into the SRAM within NQ clocks.
//   CACHE  while a transmitter runs, the words it lacks (its current or next one) are
//          read into the cache within 10 clocks (per word: the transmitter moving on,
//          or a store into one of those two words, makes a word missing anew). With
//          both words missing the cache reads the first one twice (the urgent rule
//          picks the first invalid word while its read is still on the way), so two
//          words can take 9 clocks with a host request between (a BMC trace; one
//          word missing after a move, a transmitter's normal case, takes fewer).
//   FILL   the zero fill is over 128 clocks after reset.
// NOFILL leaves the zero fill out of the reference (no claim before the first write of a
// word), which spares the unbounded proof the 128-clock fill counter; the fill itself is
// then checked by BMC from reset (run_formal_shm.sh).
// Environment, as the top level guarantees: at most one host request in 8 clocks (one
// per SPI byte, and a byte takes at least 16 clocks in pe_hostif); no host request, no
// receiver word and no transmitter during the zero fill (all need host commands or a
// started hart, which take longer); a receiver never
// writes while a transmitter runs, and a transmitter starts with the queue empty (rx_own
// counts the queue in project.v); l_start is the first clock of l_busy; a transmitter
// moves on by at most one word every 8 clocks; a soft reset (clear) stops every
// transmitter, so l_busy is 0 the clock after clear.
module pe_shm_props #(
    parameter NQ   = 40,
    parameter FILL = 7      // zero fill of 2^FILL clocks (pe_shm parameter)
) (
    input wire        clk,
    input wire        rst_n,
    input wire        clear,
    input wire        h_req,
    input wire        h_we,
    input wire [9:0]  h_addr,
    input wire [7:0]  h_wdata,
    input wire        x_req,
    input wire        x_we,
    input wire [8:0]  x_word,
    input wire [15:0] x_wdata,
    input wire [15:0] x_bm,
    input wire        p_req,
    input wire [8:0]  p_word,
    input wire        l_start,
    input wire [8:0]  l_sw,
    input wire        l_busy,
    input wire [8:0]  l_raddr,
    input wire        w_we,
    input wire [5:0]  w_a6,    // a free input: the line units write the frame buffer only
    input wire [15:0] w_data,
    input wire        trk,
    input wire [8:0]  tw   // the word the SRAM model keeps, held constant
);

  wire        h_gnt, l_hit, w_full, w_pend, s_wr, steal, init, pop, lmiss;
  wire [7:0]  h_rdata;
  wire [15:0] x_rdata, l_rdata;
  wire [8:0]  s_word;
  wire [8:0]  wa0;       // first word of the cache window (pe_shm a0)
  wire [2:0]  qn;

  wire [15:0] bist_dout_unused;
  // The word a line unit writes: frame buffer word 0x100 + w_a6 (pe_shm adds FBW itself).
  wire [8:0]  w_word = {3'b100, w_a6};
  pe_shm #(.FILL(FILL)) dut (
      .clk(clk), .rst_n(rst_n), .clear(clear),
      .h_req(h_req), .h_we(h_we), .h_addr(h_addr), .h_wdata(h_wdata), .h_gnt(h_gnt), .h_rdata(h_rdata),
      .x_req(x_req), .x_we(x_we), .x_word(x_word), .x_wdata(x_wdata), .x_bm(x_bm), .x_rdata(x_rdata),
      .p_req(p_req), .p_word(p_word),
      .l_start(l_start), .l_sw(l_sw), .l_busy(l_busy), .l_raddr(l_raddr), .l_rdata(l_rdata), .l_hit(l_hit),
      .w_we(w_we), .w_a6(w_a6), .w_data(w_data), .w_full(w_full), .w_pend(w_pend),
      .s_wr(s_wr), .s_word(s_word), .steal(steal),
      // The BIST port is off (branch int6): these claims are about the functional port.
      // run_formal_por.sh proves on the chip that it is off until the host sends MBIST.
      .bist_en(1'b0), .bist_hold(1'b0), .bist_men(1'b0), .bist_wen(1'b0), .bist_ren(1'b0),
      .bist_addr(9'd0), .bist_din(16'd0), .bist_dout(bist_dout_unused),
      .dbg_init(init), .dbg_qn(qn), .dbg_pop(pop), .dbg_lmiss(lmiss), .dbg_a0(wa0)
  );

  reg first = 1'b1;
  reg x_q, lb_q, clr_q;
  reg [2:0] x_gap = 3'd7;  // clocks since the last host request, saturating at 7
  reg [8:0] tw_q;
  reg [8:0] lr_q;
  reg [2:0] lr_age;  // clocks since l_raddr last changed, saturating at 7
  reg [7:0] age;   // clocks since reset, saturating
  always @(posedge clk) begin
    first <= 1'b0;
    x_q   <= x_req;
    x_gap <= x_req ? 3'd0 : (x_gap == 3'd7) ? 3'd7 : x_gap + 3'd1;
    lb_q  <= l_busy;
    clr_q <= clear;
    tw_q  <= tw;
    lr_q  <= l_raddr;
    lr_age <= (l_raddr != lr_q) ? 3'd0 : (lr_age == 3'd7) ? 3'd7 : lr_age + 3'd1;
  end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) age <= 8'd0;
    else if (age != 8'hFF) age <= age + 8'd1;

  always @(*) begin
    if (first) assume (!rst_n);
    else begin
      assume (tw == tw_q);
      assume (!(x_req && x_gap != 3'd7));
      assume (!(x_req && init));
      assume (!(w_we && init));
      assume (!(l_busy && init));
      assume (l_start == (l_busy && !lb_q));
      if (l_busy) assume (!w_we);
      if (l_busy && !lb_q) assume (!w_pend);
      if (clr_q) assume (!l_busy);
      // A transmitter moves on by at most one word every 8 clocks (RMII at 100 Mbit/s;
      // 10BASE-T and USB are slower).
      if (l_raddr != lr_q) assume (lr_age == 3'd7);
      // Data abstraction: pe_shm only moves bytes (no arithmetic on them), so every data
      // byte is 0x00 or 0xFF here; byte lanes, masks and word order are still free. The
      // host's bit mask is one of the three it uses.
      assume (h_wdata == 8'h00 || h_wdata == 8'hFF);
      assume (x_wdata[15:8] == 8'h00 || x_wdata[15:8] == 8'hFF);
      assume (x_wdata[7:0] == 8'h00 || x_wdata[7:0] == 8'hFF);
      assume (w_data[15:8] == 8'h00 || w_data[15:8] == 8'hFF);
      assume (w_data[7:0] == 8'h00 || w_data[7:0] == 8'hFF);
      assume (x_bm == 16'hFFFF || x_bm == 16'hFF00 || x_bm == 16'h00FF);
    end
  end

  // Reference: the value of word tw by bit, and which bits are known. The zero fill
  // (pe_shm header) writes word {k[6], 0, 0, k[5:0]} in clock k after reset, k < 128: from
  // then on a word of the data memory or the frame buffer is known to be 0.
  wire [15:0] h_mask  = h_addr[0] ? 16'h00FF : 16'hFF00;
  wire [8:0]  fill_w  = {age[6], 2'b00, age[5:0]};
  reg  [15:0] mval, mknown;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      mval   <= 16'd0;
      mknown <= 16'h0000;
    end else begin
`ifndef NOFILL
      if (age < (8'd1 << FILL) && fill_w == tw) begin
        mval   <= 16'd0;
        mknown <= 16'hFFFF;
      end
`endif
      if (h_req && h_we && h_gnt && h_addr[9:1] == tw) begin
        mval   <= (mval & ~h_mask) | ({h_wdata, h_wdata} & h_mask);
        mknown <= mknown | h_mask;
      end
      if (x_req && x_we && x_word == tw) begin
        mval   <= (mval & ~x_bm) | (x_wdata & x_bm);
        mknown <= mknown | x_bm;
      end
      if (w_we && !w_full && w_word == tw) begin
        mval   <= w_data;
        mknown <= 16'hFFFF;
      end
    end
  end

  // Expected read data, taken at the edge of the read (before that edge's writes).
  reg        eh_v, ex_v;
  reg [7:0]  eh, ehk;
  reg [15:0] ex, exk;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      eh_v <= 1'b0;
      ex_v <= 1'b0;
      eh <= 8'd0; ehk <= 8'd0; ex <= 16'd0; exk <= 16'd0;
    end else begin
      eh_v <= h_req && !h_we && h_gnt && h_addr[9:1] == tw;
      eh   <= h_addr[0] ? mval[7:0] : mval[15:8];
      ehk  <= h_addr[0] ? mknown[7:0] : mknown[15:8];
      ex_v <= x_req && !x_we && x_word == tw;
      ex   <= mval;
      exk  <= mknown;
    end
  end

  // Cache: how long the first two words of the cache window (the unit's word and the
  // next one) have been incomplete. The count starts over when the window moves on or a
  // store hits one of those two words (the cache must then read a word again).
  // (pe_shm moves the window at the edge after l_raddr reaches its second word.)
  reg [3:0] miss_cnt;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) miss_cnt <= 4'd0;
    else if (!lmiss || l_start || init || (l_busy && l_raddr == wa0 + 9'd1) ||
             (s_wr && (s_word == wa0 || s_word == wa0 + 9'd1))) miss_cnt <= 4'd0;
    else if (miss_cnt != 4'hF) miss_cnt <= miss_cnt + 4'd1;

  // Queue token: one pushed word chosen by trk, followed to its write.
  reg       tk_on;
  reg [2:0] tk_pos;
  reg [6:0] tk_cnt;
  reg [8:0] tk_w;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      tk_on <= 1'b0; tk_pos <= 3'd0; tk_cnt <= 7'd0; tk_w <= 9'd0;
    end else if (tk_on) begin
      if (tk_cnt != 7'h7F) tk_cnt <= tk_cnt + 7'd1;
      if (pop) begin
        if (tk_pos == 3'd0) tk_on <= 1'b0;
        else tk_pos <= tk_pos - 3'd1;
      end
    end else if (trk && w_we && !w_full) begin
      tk_on  <= 1'b1;
      tk_pos <= qn - {2'd0, pop};
      tk_cnt <= 7'd0;
      tk_w   <= w_word;
    end
  end

  always @(*) begin
    if (rst_n && !first) begin
      // READ
      if (eh_v) assert (((h_rdata ^ eh) & ehk) == 8'd0);
      if (ex_v) assert (((x_rdata ^ ex) & exk) == 16'd0);
      if (l_busy && l_hit && l_raddr == tw) assert (((l_rdata ^ mval) & mknown) == 16'd0);
      // GRANT
      if (!init && !x_req && !w_pend && !l_busy) assert (h_gnt == h_req);
      assert (!h_gnt || h_req);
      assert (steal == (h_req && !h_gnt));
      // QUEUE
      assert (qn <= 3'd4);
      if (tk_on) assert (tk_cnt < NQ);
      if (tk_on && pop && tk_pos == 3'd0) assert (s_wr && s_word == tk_w);
      // CACHE: the missing words of the line unit are read within 10 clocks, whatever
      // the harts ask (the urgent rule after 3 clocks; the host at most once in 8).
      if (l_busy && !init) assert (miss_cnt < 4'd10);
      // FILL
      if (age >= (8'd1 << FILL)) assert (!init);
    end
  end

  // Strengthening for the unbounded proof (STRENGTHEN): the internal copies of word tw
  // agree with the model. run_formal_shm.sh connects these wires to pe_shm's registers
  // and the SRAM model ("sprobe NAME NET" lines) after flattening.
`ifdef STRENGTHEN
  // sprobe qa0  dut.qw0
  // sprobe qa1  dut.qw1
  // sprobe qa2  dut.qw2
  // sprobe qa3  dut.qw3
  // sprobe qd0  dut.qd0
  // sprobe qd1  dut.qd1
  // sprobe qd2  dut.qd2
  // sprobe qd3  dut.qd3
  // sprobe qage dut.qage
  // sprobe lage dut.lage
  // sprobe a0   dut.a0
  // sprobe cv   dut.v
  // sprobe c0   dut.c0
  // sprobe c1   dut.c1
  // sprobe c2   dut.c2
  // sprobe c3   dut.c3
  // sprobe pv   dut.pv
  // sprobe pw   dut.pw
  // sprobe pd   dut.pd
  // sprobe rdl  dut.rd_l
  // sprobe rdlw dut.rd_lw
  // sprobe rdp  dut.rd_p
  // sprobe rdpw dut.rd_pw
  // sprobe smem dut.u_sram.u_sram.mem
  // sprobe sdo  dut.u_sram.u_sram.dout
  // sprobe sst  dut.u_sram.u_sram.started
  // The queue keeps bits 5:0 of a word (frame buffer word 0x100 + qw); qwN is the 9-bit word.
  wire [5:0]  qa0, qa1, qa2, qa3;
  wire [8:0]  qw0 = {3'b100, qa0}, qw1 = {3'b100, qa1}, qw2 = {3'b100, qa2}, qw3 = {3'b100, qa3};
  wire [8:0]  a0, pw, rdlw, rdpw;
  wire [15:0] qd0, qd1, qd2, qd3, c0, c1, c2, c3, pd, smem, sdo;
  wire [2:0]  qage;
  wire [1:0]  lage;
  wire [3:0]  cv;
  wire        pv, rdl, rdp, sst;
  wire h0 = qn > 3'd0 && qw0 == tw, h1 = qn > 3'd1 && qw1 == tw;
  wire h2 = qn > 3'd2 && qw2 == tw, h3 = qn > 3'd3 && qw3 == tw;
  wire qhit = h0 || h1 || h2 || h3;
  wire [15:0] qnew = h3 ? qd3 : h2 ? qd2 : h1 ? qd1 : qd0;
  function ok(input [15:0] v);
    ok = ((v ^ mval) & mknown) == 16'd0;
  endfunction
  reg [3:0] hw;   // clocks the queue head has waited
  always @(posedge clk or negedge rst_n)
    if (!rst_n) hw <= 4'd0;
    else if (pop || !w_pend) hw <= 4'd0;
    else if (hw != 4'hF) hw <= hw + 4'd1;
  always @(*) begin
    if (rst_n && !first) begin
      assert (sst);
      if (qhit) assert (ok(qnew));
      else assert (ok(smem));
      if (cv[0] && a0 == tw && !qhit) assert (ok(c0));
      if (cv[1] && a0 + 9'd1 == tw && !qhit) assert (ok(c1));
      if (cv[2] && a0 + 9'd2 == tw && !qhit) assert (ok(c2));
      if (cv[3] && a0 + 9'd3 == tw && !qhit) assert (ok(c3));
      if (rdl && rdlw == tw && !qhit) assert (ok(sdo));
      if (pv && pw == tw) assert (!qhit && ok(pd));
      if (rdp && rdpw == tw) assert (!qhit && ok(sdo));
      if (l_busy && lb_q) assert (qn == 3'd0);
      assert (hw <= 4'd8);
      assert (hw == {1'b0, qage} || (qage == 3'd7 && hw == 4'd8 && x_q));
      // The followed word: still in the queue at its position, and each word ahead of it
      // left within 9 clocks (so NQ = 40 > 3 x 9 + 8).
      if (tk_on) begin
        assert (tk_pos < qn);
        assert ((tk_pos == 3'd0 ? qw0 : tk_pos == 3'd1 ? qw1 : tk_pos == 3'd2 ? qw2 : qw3) == tk_w);
        assert ({1'b0, tk_cnt} <= 8'd9 * (8'd3 - {5'd0, tk_pos}) + {4'd0, hw});
      end
      // Cache: a word missing for 3 clocks or more is urgent.
      if (!init && lmiss && miss_cnt >= 4'd3) assert (lage == 2'd3);
    end
  end
`endif

  // Reachability (false on purpose, must give a trace): a load of word tw granted while
  // a receiver word for tw waits in the queue, so the load is served by forwarding.
`ifdef REACH
  reg tw_queued;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) tw_queued <= 1'b0;
    else if (w_we && !w_full && w_word == tw) tw_queued <= 1'b1;
    else if (qn == 3'd0) tw_queued <= 1'b0;
  always @(*) if (rst_n && !first) assert (!(tw_queued && qn != 3'd0 && h_req && !h_we && h_gnt &&
                                            h_addr[9:1] == tw && (!pop || qn > 3'd1)));
`endif

endmodule
