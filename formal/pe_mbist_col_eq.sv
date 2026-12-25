// MBIST collar v2(하강 edge 출력단)가 매 상승 edge 직전 v1 collar(7633460)와 같은 BIST 핀을 내고 syndrome 은 매 step 같으며 리셋 중 핀이 0 임을 clk2fflogic 로 증명하는 miter
`default_nettype none

// The collar of 7633460 (pe_mbist_col_v1, renamed by run_formal_mbist_col2.sh) and the collar
// of this tree (pe_mbist_col, falling-edge output stage) with the same inputs. Modelled with
// clk2fflogic: one step per clock edge, clk an input that toggles every step, so the
// falling-edge stage and the asynchronous reset are timed exactly.
//
// Assumptions (the chip): reset in the first step; en, run, alg and allbg come from rising-
// edge flip-flops of pe_mbist and change only in a step in which clk rose; rst_n (rst_s in
// the chip) may fall in any step and rises only in a step in which clk rose; in reset the
// controller gives no run and no enable. dout (A_DOUT) and syn_in may change in any step.
//
// Claims:
// 1. Pins: in every step with clk low (the half clock before a rising edge, when a macro
//    samples) A_BIST_MEN, WEN, REN, ADDR and DIN of both collars are equal.
// 2. Syndrome: syn_out of both collars is equal in every step.
// 3. Reset: while rst_n is low the pins of the new collar are all 0.
module pe_mbist_col_eq #(
    parameter BIG = 1'b1
) (
    input wire        clk,
    input wire        rst_n,
    input wire        en,
    input wire        run,
    input wire        alg,
    input wire        allbg,
    input wire [15:0] dout,
    input wire [15:0] syn_in
);

  wire        m1, w1, r1, m2, w2, r2;
  wire [9:0]  a1, a2;
  wire [15:0] d1, d2, s1, s2;

  pe_mbist_col_v1 #(.BIG(BIG)) c1 (.clk(clk), .rst_n(rst_n), .en(en), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(m1), .bist_wen(w1), .bist_ren(r1), .bist_addr(a1), .bist_din(d1),
      .dout(dout), .syn_in(syn_in), .syn_out(s1));
  pe_mbist_col #(.BIG(BIG)) c2 (.clk(clk), .rst_n(rst_n), .en(en), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(m2), .bist_wen(w2), .bist_ren(r2), .bist_addr(a2), .bist_din(d2),
      .dout(dout), .syn_in(syn_in), .syn_out(s2));

  // Internal state of both collars, connected by run_formal_mbist_col2.sh after flatten
  // ("mprobe NAME NET"): the strengthening invariant that the two sequencers and compare
  // stages hold the same values (true from reset; without it the induction can start from
  // two different sequencer states that give the same pins while run is 0).
  // mprobe p1_bg c1.bg
  // mprobe p1_el c1.el
  // mprobe p1_op c1.op
  // mprobe p1_addr c1.addr
  // mprobe p1_rd c1.c_rd
  // mprobe p1_x c1.c_x
  // mprobe p1_cbg c1.c_bg
  // mprobe p2_bg c2.bg
  // mprobe p2_el c2.el
  // mprobe p2_op c2.op
  // mprobe p2_addr c2.addr
  // mprobe p2_rd c2.c_rd
  // mprobe p2_y c2.y
  // mprobe p2_cbg c2.c_bg
  wire [2:0] p1_bg, p1_el, p1_op, p1_cbg, p2_bg, p2_el, p2_op, p2_cbg;
  wire [9:0] p1_addr, p2_addr;
  wire       p1_rd, p1_x, p2_rd, p2_y;

  reg init = 1'b1;
  always @($global_clock) init <= 1'b0;

  always @($global_clock) begin
    if (init) assume (!rst_n);
    if (!init) begin
      assume (clk != $past(clk));
      if (!(clk && !$past(clk)))
        assume (en == $past(en) && run == $past(run) && alg == $past(alg) && allbg == $past(allbg));
      if (rst_n && !$past(rst_n)) assume (clk && !$past(clk));
    end
    if (!rst_n) assume (!run && !en);
  end

  always @(*) begin
    if (!init) begin
      if (!clk) assert (m1 == m2 && w1 == w2 && r1 == r2 && a1 == a2 && d1 == d2);
      assert (s1 == s2);
      if (!rst_n) assert (!m2 && !w2 && !r2 && a2 == 10'd0 && d2 == 16'd0);
      // invariant
      // (the collar of this tree has no c_x since 1ea8457 (68ef865): a compared read takes
      // x as y of the element now, so v1's c_x equals c2.y whenever a read is compared)
      assert (p1_bg == p2_bg && p1_el == p2_el && p1_op == p2_op && p1_addr == p2_addr &&
              p1_rd == p2_rd && (!p1_rd || p1_x == p2_y) && p1_cbg == p2_cbg);
    end
  end

endmodule
