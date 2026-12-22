// shift 장치(pe_pblock)를 단독으로 시험하는 wrapper: hart 포트, 2단 synchronizer, pull-up 이 있는 8 핀 bus
`default_nettype none
`timescale 1ns / 1ps

// The SU alone, as test/test_su.py drives it. The hart port is driven by the test (one
// access per tick, as the owner hart would), the pins pass the same two flip-flop
// synchronizer as the chip's protocol pins (src/project.v), and a released line floats
// high like a line with a pull-up. pin_out/pin_oe are the SU's own flip-flops: in the chip
// they become one more driver of the pad registers' wired AND (docs/pblock.md, Integration).
module tb_su ();

`ifndef NODUMP
  initial begin
    $dumpfile("tb_su.fst");
    $dumpvars(0, tb_su);
    #1;
  end
`endif

  reg        clk;
  reg        rst_n;
  reg        clear;
  reg        wr;
  reg        rd;
  reg  [4:0] sel;
  reg  [7:0] wdata;
  wire [7:0] rdata;
  wire       stall;
  reg  [7:0] ext_out;
  reg  [7:0] ext_oe;
  wire [7:0] pin_out;
  wire [7:0] pin_q, pin_x;          // the SU's rising- and falling-edge parts
  assign pin_out = pin_q ^ pin_x;   // the pin value, as the chip's pad output will be
  wire [7:0] pin_oe;

  // Line mode (pe_pblock step 1): the host preset port, the frame start, and a 64-word frame
  // buffer that the test fills and reads through mem_* (the unit's writes land in it too).
  reg        sl_v = 1'b0, sl_b = 1'b0;   // symbol-layer stand-in: the next transmit bit (test_su_line race test)
  wire       st_req;
  reg        cfg_we = 1'b0, fb_go = 1'b0, fb_wbusy = 1'b0, rx_start = 1'b0, mem_we = 1'b0;
  reg  [3:0] cfg_sel = 4'd0;
  reg  [7:0] cfg_d = 8'd0, fb_len = 8'd0;
  reg  [5:0] mem_addr = 6'd0;
  reg  [15:0] mem_wdata = 16'd0;
  wire [5:0] fb_raddr, fb_waddr;
  wire [15:0] fb_wdata;
  wire       fb_busy, fb_we, crc_ok;
  wire [10:0] rx_len;
  reg  [15:0] fbmem [0:63];
  wire [15:0] mem_rdata = fbmem[mem_addr];
  always @(posedge clk) begin
    if (mem_we) fbmem[mem_addr] <= mem_wdata;
    else if (fb_we && !fb_wbusy) fbmem[fb_waddr] <= fb_wdata;
  end

  // The chip drives enabled pins, the test drives ext_*, released lines float high.
  wire [7:0] bus = (pin_out & pin_oe) | (ext_out & ext_oe & ~pin_oe) | (~pin_oe & ~ext_oe);

  reg [7:0] pins_m, pins_s;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pins_m <= 8'd0;
      pins_s <= 8'd0;
    end else begin
      pins_m <= bus;
      pins_s <= pins_m;
    end
  end
  // falling-edge synchronizer of the same lines (G5 edge timing), as in project.v
  reg [7:0] pins_fm, pins_fs;
  always @(negedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pins_fm <= 8'd0;
      pins_fs <= 8'd0;
    end else begin
      pins_fm <= bus;
      pins_fs <= pins_fm;
    end
  end

  wire p0 = bus[0];
  wire p1 = bus[1];
  wire p2 = bus[2];
  wire p3 = bus[3];
  wire p4 = bus[4];
  wire p5 = bus[5];
  wire p6 = bus[6];
  wire p7 = bus[7];

  // PINS bits 7 (rel_idle) and 3 (lead1) were unused before 2026-11-24: a write with one of
  // them set is printed, so a run shows whether any firmware or test still writes them
  // (PE_SU_ABSORB_PLAN 19.10; the chip bench tb.v has the same watch).
  always @(posedge clk)
    if (rst_n && wr && !stall && sel == 5'd1 && (wdata & 8'h88) != 8'd0)
      $display("PE_SU_PINS_B73 tb_su.dut t=%0t PINS=%02x", $time, wdata);

  // W01 or W11 = 0 in table mode with a unit of at least two clocks (half-clock units: four)
  // means a one-segment bit since 2026-11-24; before, 0 meant 256 units. A run shows whether
  // any firmware or test relies on the old meaning (PE_SU_ABSORB_PLAN 19.10; the chip bench
  // tb.v has the same watch).
  // Sampled where a bit starts (t_bit), with the settings that bit uses: a table-mode bit whose
  // W[b][1] is 0 with a unit of at least two clocks (half-clock units in force: four). Every
  // such bit is counted (w0_long_n, read by test_su's positive control); one line is printed
  // per frame. Hermes G4 review: the frame-start sample missed DIVI or W changed in a frame.
  integer w0_long_n = 0;
  reg     w0_said = 1'b0;
  wire    w0_long = dut.t_bit && dut.tbl && dut.nb_kind != 2'd3 &&
                    ((dut.nb_cur[0] ? dut.w11 : dut.w01) == 8'd0) &&
                    (dut.hme ? (dut.divi == 8'd0 || dut.divi >= 8'd4) : (dut.divi != 8'd1));
  always @(posedge clk) begin
    if (!dut.act && !dut.t_bit) w0_said <= 1'b0;
    if (rst_n && w0_long) begin
      w0_long_n = w0_long_n + 1;
      if (!w0_said)
        $display("PE_SU_W0_LONG tb_su.dut t=%0t W01=%02x W11=%02x DIVI=%02x hm=%0d", $time,
                 dut.w01, dut.w11, dut.divi, dut.hme);
      w0_said <= 1'b1;
    end
  end

`ifndef SU_ADV_VAL
`define SU_ADV_VAL 1
`endif
  pe_pblock #(.ADV(`SU_ADV_VAL)) dut (
      .clk    (clk),
      .rst_n  (rst_n),
      .clear  (clear),
      .page_clr(1'b0),
      .x_we(), .x_idx(), .x_wd(), .x_rd(8'd0),
      .fr_v(), .fr_d(), .fr_idx(), .fr_start(), .fr_end(), .fr_ln(), .fr_drop(1'b0), .fr_hit(4'd0), .fr_rearm(1'b0), .fr_lev(1'b0),
      .pl_tx_act(), .pl_tx_end(), .pl_rx_frame(), .pl_idle_ok(), .p_drv(1'b0), .p_val(2'd0), .p_hold(1'b0), .sb_v(), .sb(), .s_sync(), .sy_v(1'b0), .sy_d(10'd0), .st_req(st_req), .sl_v(sl_v), .sl_b(sl_b),
      .wr     (wr),
      .rd     (rd),
      .sel    (sel),
      .wdata  (wdata),
      .rdata  (rdata),
      .stall  (stall),
      .pins_in(pins_s),
      .pins_pre(pins_m),
      .pins_fin(pins_fs),
      .pin_out(pin_q),
      .pin_oe (pin_oe),
      .pin_x  (pin_x),
      .cfg_we (cfg_we), .cfg_hold(1'b0),
      .cfg_sel(cfg_sel),
      .cfg_d  (cfg_d),
      .fb_go  (fb_go),
      .fb_len (fb_len),
      .fb_raddr(fb_raddr),
      .fb_rdata(fbmem[fb_raddr]),
      .fb_hit (1'b1),
      .fb_busy(fb_busy),
      .fb_we  (fb_we),
      .fb_waddr(fb_waddr),
      .fb_wdata(fb_wdata),
      .fb_wbusy(fb_wbusy),
      .rx_start(rx_start),
      .rx_on   (1'b1),
      .rx_len (rx_len),
      .crc_ok (crc_ok),
      .lm_tx  (),
      .lm_rx  ()
  );

endmodule
