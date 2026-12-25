// SPWLOOP 시험 장비: SpaceWire Light spwstream(60 MHz)을 칩 P4/P5 -> 상대 din/sin, 상대 dout/sout -> 칩 P6/P7 로 잇고, PS(50 MHz) 쪽 FIFO·상태·오류 주입을 CDC 로 건네는 래퍼 블록
`timescale 1ns / 1ps
`default_nettype none

// The peer is test equipment outside the chip boundary (SpaceWire Light, LGPL-2.1-or-later,
// vendor/spacewire_light, unmodified). Clock pclk = 60 MHz (a multiple of 10 MHz as the codec
// needs, asynchronous to the 50 MHz chip clock). The AXI side (aclk = chip clock) sees:
//   ctrl[0] autostart, [1] linkstart, [2] linkdis, [3] peer reset (held while 1),
//   [4] rx hold (the peer stops reading its receive FIFO, F1),
//   arm_e1  (toggle): after the next character handed to the codec, wait 360 pclk (6 us) and
//                     invert D for 6 pclk (100 ns), not aligned to a bit (E1 of tb_spwloop.sv)
//   arm_e1b (toggle): after the next character handed to the codec, wait 360 pclk, then the
//                     next D rise (P of a 0x00 character), count 4 edges (F, D0, D1 end) and
//                     invert D and S for exactly the next cell (D2), until the next edge (E1b)
// The peer is held in reset outside pin preset 7 (en = 0).
module spw_peer_bridge (
    input  wire        aclk,
    input  wire        arstn,
    input  wire        pclk,
    input  wire        en,          // aclk: pin preset 7
    input  wire [4:0]  ctrl,        // aclk
    input  wire        arm_e1,      // aclk toggle
    input  wire        arm_e1b,     // aclk toggle
    // AXI side FIFOs (aclk)
    input  wire        tx_wr,
    input  wire [8:0]  tx_din,      // [8] flag (EOP/EEP: data bit 0), [7:0] data
    output wire        tx_full,
    input  wire        rx_rd,
    output wire [8:0]  rx_dout,
    output wire        rx_empty,
    output wire [2:0]  stat,        // aclk: {running, connecting, started}
    output reg  [31:0] errs,        // aclk: {cred, esc, disc, par} counts, 8 bits each
    output reg  [7:0]  inj_cnt,     // aclk: injections done
    // line side
    input  wire        din,         // chip P4 (D out)
    input  wire        sin,         // chip P5 (S out)
    output wire        dout,        // to chip P6, after injection
    output wire        sout,        // to chip P7, after injection
    output wire [7:0]  dbg          // pclk: for the ILA
);

  // ---- aclk -> pclk control
  // c_p: [2:0] autostart, linkstart, linkdis; [3] reset; [4] rx hold; [5] en; [6] arm_e1; [7] arm_e1b
  wire [7:0] c_p;
  xpm_cdc_array_single #(.DEST_SYNC_FF(3), .SRC_INPUT_REG(1), .WIDTH(8)) u_cdc_ctrl (
      .src_clk(aclk), .src_in({arm_e1b, arm_e1, en, ctrl[4:0]}), .dest_clk(pclk), .dest_out(c_p));
  wire p_auto = c_p[0], p_start = c_p[1], p_dis = c_p[2];
  wire p_hold = c_p[4];
  wire p_rst_req = c_p[3] | ~c_p[5];
  reg  [3:0] prst_sr = 4'hF;
  always @(posedge pclk) prst_sr <= {prst_sr[2:0], p_rst_req};
  wire prst = prst_sr[3];

  // ---- codec
  wire       txrdy, rxvalid, rxflag, started, connecting, running, errdisc, errpar, erresc, errcred;
  wire [7:0] rxdata;
  wire       s_do, s_so;
  reg        txwrite;
  wire [8:0] txq;
  wire       txq_empty;
  wire       rxq_full;
  wire       rxread = rxvalid && !rxq_full && !p_hold;

  spwstream #(.sysfreq(60.0e6), .rxfifosize_bits(6), .txfifosize_bits(11)) u_spw (
      .clk(pclk), .rxclk(pclk), .txclk(pclk), .rst(prst),
      .autostart(p_auto), .linkstart(p_start), .linkdis(p_dis), .txdivcnt(8'd5),
      .tick_in(1'b0), .ctrl_in(2'b00), .time_in(6'd0),
      .txwrite(txwrite), .txflag(txq[8]), .txdata(txq[7:0]), .txrdy(txrdy), .txhalff(),
      .tick_out(), .ctrl_out(), .time_out(),
      .rxvalid(rxvalid), .rxhalff(), .rxflag(rxflag), .rxdata(rxdata), .rxread(rxread),
      .started(started), .connecting(connecting), .running(running),
      .errdisc(errdisc), .errpar(errpar), .erresc(erresc), .errcred(errcred),
      .spw_di(din), .spw_si(sin), .spw_do(s_do), .spw_so(s_so));

  // TX: first-word-fall-through queue from the AXI side; one character per txrdy
  wire tx_take = !txq_empty && txrdy && !prst;
  always @(*) txwrite = tx_take;
  xpm_fifo_async #(.FIFO_WRITE_DEPTH(512), .WRITE_DATA_WIDTH(9), .READ_DATA_WIDTH(9),
                   .READ_MODE("fwft"), .FIFO_READ_LATENCY(0), .CDC_SYNC_STAGES(3)) u_txq (
      .rst(~arstn), .wr_clk(aclk), .wr_en(tx_wr), .din(tx_din), .full(tx_full),
      .rd_clk(pclk), .rd_en(tx_take), .dout(txq), .empty(txq_empty),
      .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0),
      .almost_full(), .prog_full(), .wr_data_count(), .overflow(), .wr_rst_busy(),
      .almost_empty(), .data_valid(), .dbiterr(), .prog_empty(), .rd_data_count(), .rd_rst_busy(),
      .sbiterr(), .underflow(), .wr_ack());

  // RX: everything the codec hands out (unless held) to the AXI side
  xpm_fifo_async #(.FIFO_WRITE_DEPTH(512), .WRITE_DATA_WIDTH(9), .READ_DATA_WIDTH(9),
                   .READ_MODE("fwft"), .FIFO_READ_LATENCY(0), .CDC_SYNC_STAGES(3)) u_rxq (
      .rst(~arstn), .wr_clk(pclk), .wr_en(rxread), .din({rxflag, rxdata}), .full(rxq_full),
      .rd_clk(aclk), .rd_en(rx_rd), .dout(rx_dout), .empty(rx_empty),
      .sleep(1'b0), .injectsbiterr(1'b0), .injectdbiterr(1'b0),
      .almost_full(), .prog_full(), .wr_data_count(), .overflow(), .wr_rst_busy(),
      .almost_empty(), .data_valid(), .dbiterr(), .prog_empty(), .rd_data_count(), .rd_rst_busy(),
      .sbiterr(), .underflow(), .wr_ack());

  // ---- error injection (pclk)
  reg        arm1_q = 1'b0, arm2_q = 1'b0;     // last seen toggles
  reg  [2:0] st = 3'd0;                        // 0 idle, 1 wait char, 2 wait 6 us, 3 inject E1, 4 wait D rise, 5 count edges, 6 invert cell
  reg        mode_b = 1'b0;
  reg  [8:0] cnt = 9'd0;
  reg  [2:0] edges = 3'd0;
  reg        inj_d = 1'b0, inj_s = 1'b0;
  reg        do_q = 1'b0, so_q = 1'b0;
  reg        done_t = 1'b0;                    // toggles once per injection
  wire       edge_now = (s_do != do_q) || (s_so != so_q);
  always @(posedge pclk) begin
    do_q <= s_do;
    so_q <= s_so;
    arm1_q <= c_p[6];
    arm2_q <= c_p[7];
    if (prst) begin
      st <= 3'd0; inj_d <= 1'b0; inj_s <= 1'b0;
    end else begin
      case (st)
        3'd0: if (c_p[7] != arm2_q) begin st <= 3'd1; mode_b <= 1'b1; end
              else if (c_p[6] != arm1_q) begin st <= 3'd1; mode_b <= 1'b0; end
        3'd1: if (tx_take) begin st <= 3'd2; cnt <= 9'd0; end
        3'd2: begin
                cnt <= cnt + 9'd1;
                if (cnt == 9'd359) begin
                  cnt <= 9'd0;
                  st <= mode_b ? 3'd4 : 3'd3;
                end
              end
        3'd3: begin                            // E1: D inverted for 6 pclk
                inj_d <= 1'b1;
                cnt <= cnt + 9'd1;
                if (cnt == 9'd5) begin inj_d <= 1'b0; st <= 3'd0; done_t <= ~done_t; end
              end
        3'd4: if (s_do && !do_q) begin st <= 3'd5; edges <= 3'd0; end
        3'd5: if (edge_now) begin
                if (edges == 3'd3) begin inj_d <= 1'b1; inj_s <= 1'b1; st <= 3'd6; end
                else edges <= edges + 3'd1;
              end
        3'd6: if (edge_now) begin inj_d <= 1'b0; inj_s <= 1'b0; st <= 3'd0; done_t <= ~done_t; end
        default: st <= 3'd0;
      endcase
    end
  end
  // the inverted cell must start on the same pclk as the peer's own edge: the XOR uses the
  // codec outputs directly and the inject flags set on the clock of the 4th edge
  wire inj_d_now = inj_d | ((st == 3'd5) && edge_now && (edges == 3'd3));
  wire inj_s_now = inj_s | ((st == 3'd5) && edge_now && (edges == 3'd3) && mode_b);
  assign dout = s_do ^ (inj_d_now & ~(st == 3'd6 && edge_now));
  assign sout = s_so ^ (inj_s_now & ~(st == 3'd6 && edge_now));

  assign dbg = {inj_d_now, inj_s_now, running, connecting, started, st};

  // ---- pclk -> aclk status and counters
  xpm_cdc_array_single #(.DEST_SYNC_FF(3), .SRC_INPUT_REG(1), .WIDTH(3)) u_cdc_stat (
      .src_clk(pclk), .src_in({running, connecting, started}), .dest_clk(aclk), .dest_out(stat));
  wire [4:0] ev;
  xpm_cdc_pulse #(.DEST_SYNC_FF(3), .REG_OUTPUT(1), .RST_USED(0)) u_p0 (.src_clk(pclk), .src_pulse(errpar),  .dest_clk(aclk), .dest_pulse(ev[0]), .src_rst(1'b0), .dest_rst(1'b0));
  xpm_cdc_pulse #(.DEST_SYNC_FF(3), .REG_OUTPUT(1), .RST_USED(0)) u_p1 (.src_clk(pclk), .src_pulse(errdisc), .dest_clk(aclk), .dest_pulse(ev[1]), .src_rst(1'b0), .dest_rst(1'b0));
  xpm_cdc_pulse #(.DEST_SYNC_FF(3), .REG_OUTPUT(1), .RST_USED(0)) u_p2 (.src_clk(pclk), .src_pulse(erresc),  .dest_clk(aclk), .dest_pulse(ev[2]), .src_rst(1'b0), .dest_rst(1'b0));
  xpm_cdc_pulse #(.DEST_SYNC_FF(3), .REG_OUTPUT(1), .RST_USED(0)) u_p3 (.src_clk(pclk), .src_pulse(errcred), .dest_clk(aclk), .dest_pulse(ev[3]), .src_rst(1'b0), .dest_rst(1'b0));
  wire done_a;
  xpm_cdc_single #(.DEST_SYNC_FF(3), .SRC_INPUT_REG(1)) u_cdc_done (.src_clk(pclk), .src_in(done_t), .dest_clk(aclk), .dest_out(done_a));
  reg done_q;
  always @(posedge aclk) begin
    if (!arstn || ctrl[3]) begin
      errs <= 32'd0; inj_cnt <= 8'd0; done_q <= done_a;
    end else begin
      done_q <= done_a;
      if (done_a != done_q) inj_cnt <= inj_cnt + 8'd1;
      if (ev[0]) errs[7:0]   <= errs[7:0] + 8'd1;
      if (ev[1]) errs[15:8]  <= errs[15:8] + 8'd1;
      if (ev[2]) errs[23:16] <= errs[23:16] + 8'd1;
      if (ev[3]) errs[31:24] <= errs[31:24] + 8'd1;
    end
  end

endmodule

`default_nettype wire
