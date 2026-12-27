// 칩 맨 위(project.v)의 연결과, 증명 틀이 옮겨 적은 연결식(isa_world.vh)이 같은지 두 코어 모두에서 묻는 틀
//
// The proof of the core uses a few expressions that stand in src/project.v, src/pe_shm.v and src/pe_dly.v (address map
// of ld and st, the frame buffer rule, the grant of the SRAM, what dlyr reads). Here the whole chip is read, every
// register and input is free, and at the ports of each core and of the blocks beside it the copy must say the same.
`default_nettype none
module glue_core (
    input  wire dm_req, input wire dm_we, input wire dm_x, input wire [1:0] dm_page, input wire [7:0] dm_addr,
    input  wire fb_locked, input wire mem_refused, input wire dly_rcal, input wire [2:0] dly_sel,
    input  wire [22:0] pel_period, input wire [63:0] dly_regs, input wire [7:0] dly_cal,
    output wire dm_skip, output wire dm_gnt, output wire [7:0] dly_rdata,
    output wire [9:0] o_byte, output wire o_ask, output wire o_steal
);
`include "isa_world.vh"
  assign o_byte = mem_byte;  assign o_ask = mem_ask;  assign o_steal = mem_steal;
endmodule

module glue_proof (input wire clk, input wire rst_n, input wire ena, input wire [7:0] ui_in, input wire [7:0] uio_in);
  wire [7:0] uo_out, uio_out, uio_oe;
  `CHIP u_top (.clk(clk), .rst_n(rst_n), .ena(ena), .ui_in(ui_in), .uio_in(uio_in), .uo_out(uo_out), .uio_out(uio_out),
               .uio_oe(uio_oe));

  // ---- read inside the chip ----
  (* keep *) wire [7:0]  p_en_q;  // probe p_en_q u_top.u_dly.en_q
  (* keep *) wire        p_fine_q;  // probe p_fine_q u_top.u_dly.fine_q
  (* keep *) wire [47:0] p_tap_q;  // probe p_tap_q u_top.u_dly.tap_q
  (* keep *) wire [5:0]  p_cal;  // probe p_cal u_top.u_dly.cal
  (* keep *) wire        p_cal_ok;  // probe p_cal_ok u_top.u_dly.cal_ok
  (* keep *) wire [22:0] p_period;  // probe p_period u_top.pel_period
  (* keep *) wire        p_fb_ok;  // probe p_fb_ok u_top.fb_ok
  (* keep *) wire        p0_dm_req;  // probe p0_dm_req u_top.u_core.dm_req
  (* keep *) wire        p0_dm_we;  // probe p0_dm_we u_top.u_core.dm_we
  (* keep *) wire        p0_dm_x;  // probe p0_dm_x u_top.u_core.dm_x
  (* keep *) wire [1:0]  p0_dm_page;  // probe p0_dm_page u_top.u_core.dm_page
  (* keep *) wire [7:0]  p0_dm_addr;  // probe p0_dm_addr u_top.u_core.dm_addr
  (* keep *) wire [7:0]  p0_dm_wdata;  // probe p0_dm_wdata u_top.u_core.dm_wdata
  (* keep *) wire        p0_dm_skip;  // probe p0_dm_skip u_top.u_core.dm_skip
  (* keep *) wire        p0_dm_gnt;  // probe p0_dm_gnt u_top.u_core.dm_gnt
  (* keep *) wire [7:0]  p0_dm_rdata;  // probe p0_dm_rdata u_top.u_core.dm_rdata
  (* keep *) wire        p0_dm_io;  // probe p0_dm_io u_top.u_core.dm_io
  (* keep *) wire [7:0]  p0_dm_io_rdata;  // probe p0_dm_io_rdata u_top.u_core.dm_io_rdata
  (* keep *) wire        p0_dly_we;  // probe p0_dly_we u_top.u_core.dly_we
  (* keep *) wire [2:0]  p0_dly_sel;  // probe p0_dly_sel u_top.u_core.dly_sel
  (* keep *) wire        p0_dly_rcal;  // probe p0_dly_rcal u_top.u_core.dly_rcal
  (* keep *) wire [7:0]  p0_dly_rdata;  // probe p0_dly_rdata u_top.u_core.dly_rdata
  (* keep *) wire        p0_h_req;  // probe p0_h_req u_top.u_shm.h_req
  (* keep *) wire        p0_h_we;  // probe p0_h_we u_top.u_shm.h_we
  (* keep *) wire [9:0]  p0_h_addr;  // probe p0_h_addr u_top.u_shm.h_addr
  (* keep *) wire [7:0]  p0_h_wdata;  // probe p0_h_wdata u_top.u_shm.h_wdata
  (* keep *) wire        p0_h_gnt;  // probe p0_h_gnt u_top.u_shm.h_gnt
  (* keep *) wire [7:0]  p0_h_rdata;  // probe p0_h_rdata u_top.u_shm.h_rdata
  (* keep *) wire        p0_busy;  // probe p0_busy u_top.u_shm.busy_u
  (* keep *) wire        p0_steal;  // probe p0_steal u_top.u_shm.steal
  (* keep *) wire        p0_d_we;  // probe p0_d_we u_top.u_dly.we0
  (* keep *) wire [2:0]  p0_d_sel;  // probe p0_d_sel u_top.u_dly.sel0
  (* keep *) wire [7:0]  p0_d_wdata;  // probe p0_d_wdata u_top.u_dly.wdata0
  (* keep *) wire        p1_dm_req;  // probe p1_dm_req u_top.u_core1.dm_req
  (* keep *) wire        p1_dm_we;  // probe p1_dm_we u_top.u_core1.dm_we
  (* keep *) wire        p1_dm_x;  // probe p1_dm_x u_top.u_core1.dm_x
  (* keep *) wire [1:0]  p1_dm_page;  // probe p1_dm_page u_top.u_core1.dm_page
  (* keep *) wire [7:0]  p1_dm_addr;  // probe p1_dm_addr u_top.u_core1.dm_addr
  (* keep *) wire [7:0]  p1_dm_wdata;  // probe p1_dm_wdata u_top.u_core1.dm_wdata
  (* keep *) wire        p1_dm_skip;  // probe p1_dm_skip u_top.u_core1.dm_skip
  (* keep *) wire        p1_dm_gnt;  // probe p1_dm_gnt u_top.u_core1.dm_gnt
  (* keep *) wire [7:0]  p1_dm_rdata;  // probe p1_dm_rdata u_top.u_core1.dm_rdata
  (* keep *) wire        p1_dm_io;  // probe p1_dm_io u_top.u_core1.dm_io
  (* keep *) wire [7:0]  p1_dm_io_rdata;  // probe p1_dm_io_rdata u_top.u_core1.dm_io_rdata
  (* keep *) wire        p1_dly_we;  // probe p1_dly_we u_top.u_core1.dly_we
  (* keep *) wire [2:0]  p1_dly_sel;  // probe p1_dly_sel u_top.u_core1.dly_sel
  (* keep *) wire        p1_dly_rcal;  // probe p1_dly_rcal u_top.u_core1.dly_rcal
  (* keep *) wire [7:0]  p1_dly_rdata;  // probe p1_dly_rdata u_top.u_core1.dly_rdata
  (* keep *) wire        p1_h_req;  // probe p1_h_req u_top.u_shm1.h_req
  (* keep *) wire        p1_h_we;  // probe p1_h_we u_top.u_shm1.h_we
  (* keep *) wire [9:0]  p1_h_addr;  // probe p1_h_addr u_top.u_shm1.h_addr
  (* keep *) wire [7:0]  p1_h_wdata;  // probe p1_h_wdata u_top.u_shm1.h_wdata
  (* keep *) wire        p1_h_gnt;  // probe p1_h_gnt u_top.u_shm1.h_gnt
  (* keep *) wire [7:0]  p1_h_rdata;  // probe p1_h_rdata u_top.u_shm1.h_rdata
  (* keep *) wire        p1_busy;  // probe p1_busy u_top.u_shm1.busy_u
  (* keep *) wire        p1_steal;  // probe p1_steal u_top.u_shm1.steal
  (* keep *) wire        p1_d_we;  // probe p1_d_we u_top.u_dly.we1
  (* keep *) wire [2:0]  p1_d_sel;  // probe p1_d_sel u_top.u_dly.sel1
  (* keep *) wire [7:0]  p1_d_wdata;  // probe p1_d_wdata u_top.u_dly.wdata1

  // the eight delay line registers as dlyr reads them, and the calibration value (pe_dly.v)
  wire [63:0] regs;
  genvar i;
  generate for (i = 0; i < 8; i = i + 1) begin : g_regs
    assign regs[8*i +: 8] = {p_en_q[i], p_fine_q && (i == 0), p_tap_q[6*i +: 6]};
  end endgenerate
  wire [7:0]  cal_byte = {p_cal_ok, 1'b0, p_cal};

  // ---- core 0 ----
  wire        g0_skip, g0_gnt, g0_ask, g0_steal;
  wire [7:0]  g0_dly;
  wire [9:0]  g0_byte;
  glue_core g0 (.dm_req(p0_dm_req), .dm_we(p0_dm_we), .dm_x(p0_dm_x), .dm_page(p0_dm_page), .dm_addr(p0_dm_addr),
                .fb_locked(!p_fb_ok), .mem_refused(p0_busy), .dly_rcal(p0_dly_rcal), .dly_sel(p0_dly_sel),
                .pel_period(p_period), .dly_regs(regs), .dly_cal(cal_byte), .dm_skip(g0_skip), .dm_gnt(g0_gnt),
                .dly_rdata(g0_dly), .o_byte(g0_byte), .o_ask(g0_ask), .o_steal(g0_steal));
  always @* begin
    G0_skip:  assert (p0_dm_skip == g0_skip);
    G0_ask:   assert (p0_h_req == g0_ask && p0_h_we == p0_dm_we);
    G0_addr:  assert (p0_h_addr == g0_byte && p0_h_wdata == p0_dm_wdata);
    G0_gnt:   assert (p0_dm_gnt == g0_gnt && p0_h_gnt == g0_gnt);
    G0_steal: assert (p0_steal == g0_steal);
    G0_rdata: assert (p0_dm_rdata == p0_h_rdata);
    G0_dly:   assert (p0_dly_rdata == g0_dly);
    G0_dlyw:  assert (p0_d_we == p0_dly_we && p0_d_sel == p0_dly_sel && p0_d_wdata == p0_dm_wdata);
    G0_no_io: assert (!p0_dm_io && p0_dm_io_rdata == 8'd0);
  end

  // ---- core 1 ----
  wire        g1_skip, g1_gnt, g1_ask, g1_steal;
  wire [7:0]  g1_dly;
  wire [9:0]  g1_byte;
  glue_core g1 (.dm_req(p1_dm_req), .dm_we(p1_dm_we), .dm_x(p1_dm_x), .dm_page(p1_dm_page), .dm_addr(p1_dm_addr),
                .fb_locked(1'b0), .mem_refused(p1_busy), .dly_rcal(p1_dly_rcal), .dly_sel(p1_dly_sel),
                .pel_period(p_period), .dly_regs(regs), .dly_cal(cal_byte), .dm_skip(g1_skip), .dm_gnt(g1_gnt),
                .dly_rdata(g1_dly), .o_byte(g1_byte), .o_ask(g1_ask), .o_steal(g1_steal));
  always @* begin
    G1_skip:  assert (p1_dm_skip == g1_skip);
    G1_ask:   assert (p1_h_req == g1_ask && p1_h_we == p1_dm_we);
    G1_addr:  assert (p1_h_addr == g1_byte && p1_h_wdata == p1_dm_wdata);
    G1_gnt:   assert (p1_dm_gnt == g1_gnt && p1_h_gnt == g1_gnt);
    G1_steal: assert (p1_steal == g1_steal);
    G1_rdata: assert (p1_dm_rdata == p1_h_rdata);
    G1_dly:   assert (p1_dly_rdata == g1_dly);
    G1_dlyw:  assert (p1_d_we == p1_dly_we && p1_d_sel == p1_dly_sel && p1_d_wdata == p1_dm_wdata);
    G1_no_io: assert (!p1_dm_io && p1_dm_io_rdata == 8'd0);
  end
endmodule
