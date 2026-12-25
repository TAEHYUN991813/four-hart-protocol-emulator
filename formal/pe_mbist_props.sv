// MBIST(pe_mbist 제어기 + 매크로별 collar pe_mbist_col 5개)의 성질(끝나면 반드시 done, A_BIST_EN 전환 전후 무동작, 쉬면 핀 0, 주소 범위, 결과 일관성, collar 핀 = 제어기 순서, syndrome)을 k-induction 으로 증명하는 래퍼
`default_nettype none

// The controller and the five collars, chained as in src/project.v (0 -> 1 -> 2 and 3 -> 4,
// the two ends ORed into the controller's syn). Every input is free: start, cfg, rd_idx and
// the read data of all five macros in every clock. The only assumption is that the first
// clock is in reset.
//
// 1. Termination: while busy, rank (a function of the state) falls in every clock, and it
//    is 0 only in the last busy state (exit), so a run ends within its starting rank, and
//    busy falls only with done set. In the run state rank follows the sequencer position
//    {background, element, address progress, operation}, which must grow in every clock.
// 2. Datasheet rule, on each macro's own BIST pins: when A_BIST_EN of a macro changes between
//    two clocks, neither clock has a BIST access on that macro and its functional port is
//    held in both.
// 3. Idle: no BIST_EN, no hold, no access on any macro. At most one BIST_EN.
// 4. An access on macro i only in the run state, with mac = i and BIST_EN i set, read or write.
// 5. A 512-word macro never sees an address above 511.
// 6. Results: fail is set exactly when a failing read was counted; the first failure's
//    address and syndrome do not change after it until the next start.
// 7. The macro under test gets the operation of the controller's sequencer in every run
//    clock: access, write or read, address and data as the shared bus of the controller
//    before the collars (605dee8: men = run, wen = run & w, addr, din = pattern(bg) ^ x).
// 8. Syndrome: the controller gets, in each clock, the read data of the macro under test XOR
//    the word expected for the read issued in the previous clock if there was one, else 0.
// The state invariants at the end strengthen the induction; the lockstep ones say that the
// collar of the macro under test holds the controller's sequencer state, and the others 0.
module pe_mbist_props (
    input wire        clk,
    input wire        rst_n,
    input wire        start,
    input wire [7:0]  cfg,
    input wire [3:0]  rd_idx,
    input wire [79:0] dout
);

  localparam S_IDLE = 3'd0, S_HOLD = 3'd1, S_ENTER = 3'd2, S_RUN = 3'd3, S_LEAVE = 3'd4,
             S_EXIT = 3'd5;
  localparam [4:0] BIG = 5'b01001;

  wire [7:0]  rd_byte;
  wire        busy, done, run, alg_o, allbg_o;
  wire [4:0]  bist_en, func_hold;
  wire [15:0] syn;
  wire [2:0]  st, mac, bg, el, op;
  wire        alg, allbg, big, fail;
  wire [15:0] fcnt, fsyn;
  wire [9:0]  saddr, faddr;

  pe_mbist #(.NMAC(5), .BIG(BIG)) dut (
      .clk(clk), .rst_n(rst_n), .start(start), .cfg(cfg), .rd_idx(rd_idx), .rd_byte(rd_byte),
      .busy(busy), .done(done), .bist_en(bist_en), .func_hold(func_hold), .bist_run(run),
      .bist_alg(alg_o), .bist_allbg(allbg_o), .syn(syn),
      .dbg_st(st), .dbg_mac(mac), .dbg_alg(alg), .dbg_allbg(allbg), .dbg_big(big), .dbg_bg(bg),
      .dbg_el(el), .dbg_op(op), .dbg_addr(saddr), .dbg_fail(fail), .dbg_fcnt(fcnt),
      .dbg_faddr(faddr), .dbg_fsyn(fsyn));

  // Collar i drives macro i: men[i], wen[i], ren[i], ca[10 i +: 10], cd[16 i +: 16].
  wire [4:0]  men, wen, ren;
  wire [49:0] ca;
  wire [79:0] cd, cs;
  pe_mbist_col #(.BIG(BIG[0])) col0 (.clk(clk), .rst_n(rst_n), .en(bist_en[0]), .run(run),
      .alg(alg_o), .allbg(allbg_o), .bist_men(men[0]), .bist_wen(wen[0]), .bist_ren(ren[0]),
      .bist_addr(ca[0 +: 10]), .bist_din(cd[0 +: 16]), .dout(dout[0 +: 16]),
      .syn_in(16'd0), .syn_out(cs[0 +: 16]));
  pe_mbist_col #(.BIG(BIG[1])) col1 (.clk(clk), .rst_n(rst_n), .en(bist_en[1]), .run(run),
      .alg(alg_o), .allbg(allbg_o), .bist_men(men[1]), .bist_wen(wen[1]), .bist_ren(ren[1]),
      .bist_addr(ca[10 +: 10]), .bist_din(cd[16 +: 16]), .dout(dout[16 +: 16]),
      .syn_in(cs[0 +: 16]), .syn_out(cs[16 +: 16]));
  pe_mbist_col #(.BIG(BIG[2])) col2 (.clk(clk), .rst_n(rst_n), .en(bist_en[2]), .run(run),
      .alg(alg_o), .allbg(allbg_o), .bist_men(men[2]), .bist_wen(wen[2]), .bist_ren(ren[2]),
      .bist_addr(ca[20 +: 10]), .bist_din(cd[32 +: 16]), .dout(dout[32 +: 16]),
      .syn_in(cs[16 +: 16]), .syn_out(cs[32 +: 16]));
  pe_mbist_col #(.BIG(BIG[3])) col3 (.clk(clk), .rst_n(rst_n), .en(bist_en[3]), .run(run),
      .alg(alg_o), .allbg(allbg_o), .bist_men(men[3]), .bist_wen(wen[3]), .bist_ren(ren[3]),
      .bist_addr(ca[30 +: 10]), .bist_din(cd[48 +: 16]), .dout(dout[48 +: 16]),
      .syn_in(16'd0), .syn_out(cs[48 +: 16]));
  pe_mbist_col #(.BIG(BIG[4])) col4 (.clk(clk), .rst_n(rst_n), .en(bist_en[4]), .run(run),
      .alg(alg_o), .allbg(allbg_o), .bist_men(men[4]), .bist_wen(wen[4]), .bist_ren(ren[4]),
      .bist_addr(ca[40 +: 10]), .bist_din(cd[64 +: 16]), .dout(dout[64 +: 16]),
      .syn_in(cs[48 +: 16]), .syn_out(cs[64 +: 16]));
  assign syn = cs[32 +: 16] | cs[64 +: 16];

  // Internal nets, connected by run_formal_mbist.sh after flatten ("mprobe NAME NET").
  // mprobe p0_bg col0.bg
  // mprobe p0_el col0.el
  // mprobe p0_op col0.op
  // mprobe p0_rd col0.c_rd
  // mprobe p0_x col0.c_x
  // mprobe p0_cbg col0.c_bg
  // mprobe p1_bg col1.bg
  // mprobe p1_el col1.el
  // mprobe p1_op col1.op
  // mprobe p1_rd col1.c_rd
  // mprobe p1_x col1.c_x
  // mprobe p1_cbg col1.c_bg
  // mprobe p2_bg col2.bg
  // mprobe p2_el col2.el
  // mprobe p2_op col2.op
  // mprobe p2_rd col2.c_rd
  // mprobe p2_x col2.c_x
  // mprobe p2_cbg col2.c_bg
  // mprobe p3_bg col3.bg
  // mprobe p3_el col3.el
  // mprobe p3_op col3.op
  // mprobe p3_rd col3.c_rd
  // mprobe p3_x col3.c_x
  // mprobe p3_cbg col3.c_bg
  // mprobe p4_bg col4.bg
  // mprobe p4_el col4.el
  // mprobe p4_op col4.op
  // mprobe p4_rd col4.c_rd
  // mprobe p4_x col4.c_x
  // mprobe p4_cbg col4.c_bg
  // mprobe q_rd dut.c_rd
  // mprobe q_cbg dut.c_bg
  wire [2:0] p0_bg, p0_el, p0_op, p0_cbg, p1_bg, p1_el, p1_op, p1_cbg, p2_bg, p2_el, p2_op,
             p2_cbg, p3_bg, p3_el, p3_op, p3_cbg, p4_bg, p4_el, p4_op, p4_cbg, q_cbg;
  wire       p0_rd, p0_x, p1_rd, p1_x, p2_rd, p2_x, p3_rd, p3_x, p4_rd, p4_x, q_rd;
  wire [14:0] pbg  = {p4_bg, p3_bg, p2_bg, p1_bg, p0_bg};
  wire [14:0] pel  = {p4_el, p3_el, p2_el, p1_el, p0_el};
  wire [14:0] pop  = {p4_op, p3_op, p2_op, p1_op, p0_op};
  wire [14:0] pcbg = {p4_cbg, p3_cbg, p2_cbg, p1_cbg, p0_cbg};
  wire [4:0]  prd  = {p4_rd, p3_rd, p2_rd, p1_rd, p0_rd};
  wire [4:0]  px   = {p4_x, p3_x, p2_x, p1_x, p0_x};

  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  function [15:0] pattern(input [2:0] b);
    case (b)
      3'd1:    pattern = 16'h5555;
      3'd2:    pattern = 16'h3333;
      3'd3:    pattern = 16'h0F0F;
      3'd4:    pattern = 16'h00FF;
      default: pattern = 16'h0000;
    endcase
  endfunction

  // The operation of the controller's sequencer, rebuilt from its state (the shared bus of
  // 605dee8: write in element 0 and at the write steps, x = y XOR the inverting step).
  wire        srun   = (st == S_RUN);
  wire        mid    = (el != 3'd0) && (el != 3'd5);
  wire        y      = (el == 3'd2) || (el == 3'd4);
  wire        w_now  = (el == 3'd0) || (mid && (alg ? (op == 3'd2 || op == 3'd4) : (op == 3'd1)));
  wire        x_now  = mid && (y ^ (alg ? (op == 3'd4) : (op == 3'd1)));
  wire [15:0] exp_now = pattern(bg) ^ {16{x_now}};

  // Sequencer position and rank, rebuilt from the state.
  wire        down   = (el == 3'd3) || (el == 3'd4);
  wire [9:0]  amax   = big ? 10'd1023 : 10'd511;
  wire [9:0]  prog   = down ? amax - saddr : saddr;
  wire [18:0] pos    = {bg, el, prog, op};
  wire [20:0] rank   = (st == S_HOLD)  ? 21'h7FFFF + 21'd4 :
                       (st == S_ENTER) ? 21'h7FFFF + 21'd3 :
                       (st == S_RUN)   ? 21'h7FFFF - {2'b0, pos} + 21'd2 :
                       (st == S_LEAVE) ? 21'd1 : 21'd0;
  wire [2:0]  opmax  = !mid ? 3'd0 : (alg ? 3'd4 : 3'd1);

  // Previous-clock copies.
  reg         busy_q, run_q, fail_q, start_ok_q, rd_q, x_q;
  reg  [4:0]  en_q, hold_q, men_q;
  reg  [20:0] rank_q;
  reg  [18:0] pos_q;
  reg  [9:0]  faddr_q;
  reg  [15:0] fsyn_q, exp_q;
  reg  [2:0]  bg_q;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      busy_q <= 1'b0; run_q <= 1'b0; fail_q <= 1'b0; start_ok_q <= 1'b0; rd_q <= 1'b0;
      x_q <= 1'b0; en_q <= 5'd0; hold_q <= 5'd0; men_q <= 5'd0; rank_q <= 21'd0;
      pos_q <= 19'd0; faddr_q <= 10'd0; fsyn_q <= 16'd0; exp_q <= 16'd0; bg_q <= 3'd0;
    end else begin
      busy_q <= busy; run_q <= srun; fail_q <= fail;
      start_ok_q <= !busy && start && cfg[2:0] < 3'd5;
      rd_q <= srun && !w_now; x_q <= x_now; exp_q <= exp_now; bg_q <= bg;
      en_q <= bist_en; hold_q <= func_hold; men_q <= men; rank_q <= rank; pos_q <= pos;
      faddr_q <= faddr; fsyn_q <= fsyn;
    end
  end

  integer i;
  always @(*) begin
    if (rst_n && !init) begin
      // 1. termination
      if (busy_q && busy) assert (rank < rank_q);
      if (run_q && srun) assert (pos > pos_q);
      if (busy_q && !busy) assert (done);
      if (busy) assert (!done);
      // 2. datasheet rule around A_BIST_EN, on each macro's pins
      for (i = 0; i < 5; i = i + 1)
        if (bist_en[i] != en_q[i]) assert (!men_q[i] && !men[i] && hold_q[i] && func_hold[i]);
      // 3. idle, one macro at a time
      if (!busy) assert (bist_en == 5'd0 && func_hold == 5'd0 && men == 5'd0);
      assert ((bist_en & (bist_en - 5'd1)) == 5'd0);
      assert ((bist_en & ~func_hold) == 5'd0);
      // 4. accesses
      for (i = 0; i < 5; i = i + 1) begin
        if (men[i]) assert (srun && mac == i && bist_en[i] && (wen[i] != ren[i]));
        if (!men[i]) assert (!wen[i] && !ren[i]);
      end
      // 5. address range
      for (i = 0; i < 5; i = i + 1)
        if (men[i] && !BIG[i]) assert (!ca[10 * i + 9]);
      // 6. results
      assert (fail == (fcnt != 16'd0));
      if (fail_q && fail && !start_ok_q) assert (faddr == faddr_q && fsyn == fsyn_q);
      // 7. the macro under test gets the sequencer's operation in every run clock
      if (srun) assert (men[mac] && wen[mac] == w_now && ca[10 * mac +: 10] == saddr &&
                        cd[16 * mac +: 16] == exp_now);
      // 8. syndrome of the read issued in the previous clock
      assert (syn == ({16{rd_q}} & (dout[16 * mac +: 16] ^ exp_q)));
      // invariants
      if (busy) assert (mac < 3'd5 && big == BIG[mac] && el <= 3'd5 && op <= opmax);
      if (busy) assert (allbg ? bg <= 3'd4 : bg == 3'd0);
      if (busy) assert (saddr <= amax);
      if (busy) assert (func_hold == (5'd1 << mac));
      if (busy) assert (bist_en == ((st == S_ENTER || st == S_RUN || st == S_LEAVE) ? (5'd1 << mac) : 5'd0));
      if (st == S_HOLD || st == S_ENTER) assert (bg == 3'd0 && el == 3'd0 && op == 3'd0 && saddr == 10'd0);
      assert (st <= S_EXIT);
      // c_bg of pe_mbist is derived from the sequencer since 1ea8457 (68ef865): it is the
      // background of the read compared in this clock, so it is claimed only with a read.
      assert (q_rd == rd_q);
      if (q_rd) assert (q_cbg == bg_q);
      if (rd_q) assert (busy);
      // lockstep: the collar of the macro under test (and for one clock after its BIST_EN
      // falls) holds the controller's sequencer state; every other collar holds 0
      for (i = 0; i < 5; i = i + 1) begin
        if (bist_en[i] || en_q[i])
          assert (pbg[3 * i +: 3] == bg && pel[3 * i +: 3] == el && pop[3 * i +: 3] == op &&
                  ca[10 * i +: 10] == saddr);
        else
          assert (pbg[3 * i +: 3] == 3'd0 && pel[3 * i +: 3] == 3'd0 && pop[3 * i +: 3] == 3'd0 &&
                  ca[10 * i +: 10] == 10'd0);
        assert (prd[i] == (rd_q && en_q[i]));
        if (en_q[i]) assert (pcbg[3 * i +: 3] == bg_q && px[i] == x_q);
      end
    end
  end

endmodule
