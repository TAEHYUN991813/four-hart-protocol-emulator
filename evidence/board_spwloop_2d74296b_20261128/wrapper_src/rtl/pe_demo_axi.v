// ZCU104 PS가 AXI4-Lite로 칩의 host SPI, reset, 핀 경로 선택을 조종하게 하는 레지스터 블록
`timescale 1ns / 1ps
`default_nettype none

// Registers (32-bit, byte address):
//   0x00 CTRL  rw  [0] run (chip rst_n), [1] route_can (P0/P1 to J55-2/4 instead of
//                  J55-5/7), [5:2] gpi = ui_in[6:3], [8] cs_n (resets to 1),
//                  [9] usb_detach (J55-5/7 driven low: SE0, the host sees a disconnect),
//                  [14:11] SPI half period - 1 in clocks (0: the default 7, clk/16;
//                  3: clk/8, 2: clk/6, 1: clk/4)
//   0x04 SPI   w   [7:0] byte to send, starts one 8-bit transfer (mode 0, MSB first)
//              r   [7:0] last received byte, [8] busy
//   0x08 STAT  r   [7:0] uo_out, [15:8] uio_in, [23:16] uio_oe, [31:24] uio_out
//   0x0C ID    r   0x50E0DE01
//   0x10 TICK  r   free-running clock counter
//   0x14 DBG   r   [7:0] transfers done, [15:8] last byte sent, [16] miso now,
//                  [31:24] MISO samples that were 1 (all transfers, mod 256)
//   0x18 PADS  rw  [23:20] pin layer preset (wrapper, BENCH 3); pin layer of the bring-up: [7:0] level the host drives on P0..P7,
//                  [15:8] which of them it drives, [16] loop: P0 and P1 are modelled
//                  inside too (J55-2/4/5/7 released). A modelled pad reads the wired AND of
//                  the chip (uio_out where uio_oe) and the host (where driven), pulled up.
//                  [17] SPI master demonstration: P2 driven on J55 pad 7, P3 on pad 4.
//                  [18] SPI device demonstration: J55 pad 7 read as P2, pad 4 as P3
// SPWLOOP test equipment (map1c_f446_b1pb_s1m9u_spwloop, 2026-11-28; spw_peer_bridge.v):
//   0x20 PCTRL rw  [0] autostart, [1] linkstart, [2] linkdis, [3] peer reset (resets to 1),
//                  [4] rx hold; write 1 to [8] / [9]: arm E1 / E1b (one injection each)
//   0x24 PTX   w   [8:0] {flag, data} pushed to the peer's transmit queue; r [0] queue full
//   0x28 PRX   r   [9] valid, [8:0] {flag, data}; a read with valid pops the entry
//   0x2C PSTAT r   [2:0] {running, connecting, started}, [15:8] injections done
//   0x30 PERR  r   peer error counts {cred, esc, disc, par}, 8 bits each (cleared by reset)
module pe_demo_axi (
    (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 clk_i CLK",
       X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF S_AXI, ASSOCIATED_RESET rstn_i" *)
    input  wire        clk_i,
    (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 rstn_i RST",
       X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *)
    input  wire        rstn_i,

    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI AWADDR" *)
    input  wire [5:0]  s_axi_awaddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI AWVALID" *)
    input  wire        s_axi_awvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI AWREADY" *)
    output reg         s_axi_awready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI WDATA" *)
    input  wire [31:0] s_axi_wdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI WSTRB" *)
    input  wire [3:0]  s_axi_wstrb,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI WVALID" *)
    input  wire        s_axi_wvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI WREADY" *)
    output reg         s_axi_wready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI BRESP" *)
    output wire [1:0]  s_axi_bresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI BVALID" *)
    output reg         s_axi_bvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI BREADY" *)
    input  wire        s_axi_bready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI ARADDR" *)
    input  wire [5:0]  s_axi_araddr,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI ARVALID" *)
    input  wire        s_axi_arvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI ARREADY" *)
    output reg         s_axi_arready,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI RDATA" *)
    output reg  [31:0] s_axi_rdata,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI RRESP" *)
    output wire [1:0]  s_axi_rresp,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI RVALID" *)
    output reg         s_axi_rvalid,
    (* X_INTERFACE_INFO = "xilinx.com:interface:aximm:1.0 S_AXI RREADY" *)
    input  wire        s_axi_rready,

    output wire        run_o,
    output wire        route_can_o,
    output wire        usb_detach_o,
    output wire [3:0]  gpi_o,
    output wire [23:0] pads_o,
    output reg         sck_o,
    output wire        cs_n_o,
    output reg         mosi_o,
    input  wire        miso_i,
    input  wire [7:0]  uo_i,
    input  wire [7:0]  uio_in_i,
    input  wire [7:0]  uio_oe_i,
    input  wire [7:0]  uio_out_i,
    output wire [4:0]  pctrl_o,
    output reg         parm1_o,
    output reg         parm2_o,
    output wire        ptx_wr_o,
    output wire [8:0]  ptx_din_o,
    input  wire        ptx_full_i,
    output wire        prx_rd_o,
    input  wire [8:0]  prx_dout_i,
    input  wire        prx_empty_i,
    input  wire [2:0]  pstat_i,
    input  wire [31:0] perrs_i,
    input  wire [7:0]  pinj_i
);

  localparam SPI_HALF = 4'd7;          // default when CTRL[14:11] = 0

  assign s_axi_bresp = 2'b00;
  assign s_axi_rresp = 2'b00;

  reg  [31:0] ctrl_q;
  reg  [23:0] pads_q;
  reg  [4:0]  pctrl_q;
  reg  [31:0] tick_q;
  reg  [7:0]  tx_q, rx_q, last_rx_q;
  reg  [3:0]  div_q;
  wire [3:0]  spi_half;
  reg  [2:0]  bit_q;
  reg         busy_q, high_q;
  reg  [7:0]  xfer_cnt_q, last_tx_q, miso_ones_q;

  assign run_o       = ctrl_q[0];
  assign route_can_o = ctrl_q[1];
  assign gpi_o       = ctrl_q[5:2];
  assign spi_half    = (ctrl_q[14:11] == 4'd0) ? SPI_HALF : ctrl_q[14:11];
  assign pads_o      = pads_q;
  assign cs_n_o       = ctrl_q[8];
  assign usb_detach_o = ctrl_q[9];
  assign pctrl_o      = pctrl_q;

  wire wr_fire = s_axi_awvalid && s_axi_wvalid && !s_axi_bvalid && !s_axi_awready;
  wire spi_go  = wr_fire && (s_axi_awaddr[5:2] == 4'd1) && s_axi_wstrb[0] && !busy_q;
  assign ptx_wr_o  = wr_fire && (s_axi_awaddr[5:2] == 4'd9) && s_axi_wstrb[0] && !ptx_full_i;
  assign ptx_din_o = s_axi_wdata[8:0];
  wire rd_fire = s_axi_arvalid && !s_axi_rvalid && !s_axi_arready;
  assign prx_rd_o  = rd_fire && (s_axi_araddr[5:2] == 4'd10) && !prx_empty_i;

  // ---- write channel: accept address and data together, one response
  always @(posedge clk_i) begin
    if (!rstn_i) begin
      s_axi_awready <= 1'b0;
      s_axi_wready  <= 1'b0;
      s_axi_bvalid  <= 1'b0;
      ctrl_q        <= 32'h0000_0100;
      pads_q        <= 24'd0;
      pctrl_q       <= 5'h08;
      parm1_o       <= 1'b0;
      parm2_o       <= 1'b0;
    end else begin
      s_axi_awready <= 1'b0;
      s_axi_wready  <= 1'b0;
      if (wr_fire) begin
        s_axi_awready <= 1'b1;
        s_axi_wready  <= 1'b1;
        s_axi_bvalid  <= 1'b1;
        if (s_axi_awaddr[5:2] == 4'd0) begin
          if (s_axi_wstrb[0]) ctrl_q[7:0]  <= s_axi_wdata[7:0];
          if (s_axi_wstrb[1]) ctrl_q[15:8] <= s_axi_wdata[15:8];
        end
        if (s_axi_awaddr[5:2] == 4'd6) begin
          if (s_axi_wstrb[0]) pads_q[7:0]  <= s_axi_wdata[7:0];
          if (s_axi_wstrb[1]) pads_q[15:8] <= s_axi_wdata[15:8];
          if (s_axi_wstrb[2]) pads_q[23:16] <= s_axi_wdata[23:16];
        end
        if (s_axi_awaddr[5:2] == 4'd8) begin
          if (s_axi_wstrb[0]) pctrl_q <= s_axi_wdata[4:0];
          if (s_axi_wstrb[1] && s_axi_wdata[8]) parm1_o <= ~parm1_o;
          if (s_axi_wstrb[1] && s_axi_wdata[9]) parm2_o <= ~parm2_o;
        end
      end else if (s_axi_bvalid && s_axi_bready) begin
        s_axi_bvalid <= 1'b0;
      end
    end
  end

  // ---- read channel
  always @(posedge clk_i) begin
    if (!rstn_i) begin
      s_axi_arready <= 1'b0;
      s_axi_rvalid  <= 1'b0;
      s_axi_rdata   <= 32'd0;
    end else begin
      s_axi_arready <= 1'b0;
      if (rd_fire) begin
        s_axi_arready <= 1'b1;
        s_axi_rvalid  <= 1'b1;
        case (s_axi_araddr[5:2])
          4'd0:    s_axi_rdata <= ctrl_q;
          4'd1:    s_axi_rdata <= {23'd0, busy_q, last_rx_q};
          4'd2:    s_axi_rdata <= {uio_out_i, uio_oe_i, uio_in_i, uo_i};
          4'd3:    s_axi_rdata <= 32'h50E0_DE01;
          4'd4:    s_axi_rdata <= tick_q;
          4'd5:    s_axi_rdata <= {miso_ones_q, 7'd0, miso_i, last_tx_q, xfer_cnt_q};
          4'd6:    s_axi_rdata <= {8'd0, pads_q};
          4'd8:    s_axi_rdata <= {22'd0, parm2_o, parm1_o, 3'd0, pctrl_q};
          4'd9:    s_axi_rdata <= {31'd0, ptx_full_i};
          4'd10:   s_axi_rdata <= {22'd0, !prx_empty_i, prx_dout_i};
          4'd11:   s_axi_rdata <= {16'd0, pinj_i, 5'd0, pstat_i};
          4'd12:   s_axi_rdata <= perrs_i;
          default: s_axi_rdata <= 32'd0;
        endcase
      end else if (s_axi_rvalid && s_axi_rready) begin
        s_axi_rvalid <= 1'b0;
      end
    end
  end

  // ---- SPI master, same bit timing as fpga/common/pe_fpga_host.v: MOSI set while SCK is
  // low, MISO sampled at the SCK rise, SPI_HALF + 1 clocks per half period
  always @(posedge clk_i) begin
    if (!rstn_i) begin
      tick_q    <= 32'd0;
      sck_o     <= 1'b0;
      mosi_o    <= 1'b0;
      tx_q      <= 8'd0;
      rx_q      <= 8'd0;
      last_rx_q <= 8'd0;
      div_q     <= 4'd0;
      bit_q     <= 3'd0;
      busy_q    <= 1'b0;
      high_q    <= 1'b0;
      xfer_cnt_q  <= 8'd0;
      last_tx_q   <= 8'd0;
      miso_ones_q <= 8'd0;
    end else begin
      tick_q <= tick_q + 32'd1;
      if (spi_go) begin
        busy_q <= 1'b1;
        high_q <= 1'b0;
        div_q  <= 4'd0;
        bit_q  <= 3'd7;
        mosi_o <= s_axi_wdata[7];
        last_tx_q <= s_axi_wdata[7:0];
        tx_q   <= {s_axi_wdata[6:0], 1'b0};
      end else if (busy_q) begin
        div_q <= div_q + 4'd1;
        if (div_q == spi_half) begin
          div_q <= 4'd0;
          if (!high_q) begin
            sck_o  <= 1'b1;
            rx_q   <= {rx_q[6:0], miso_i};
            if (miso_i) miso_ones_q <= miso_ones_q + 8'd1;
            high_q <= 1'b1;
          end else begin
            sck_o  <= 1'b0;
            high_q <= 1'b0;
            if (bit_q == 3'd0) begin
              last_rx_q  <= rx_q;
              busy_q     <= 1'b0;
              xfer_cnt_q <= xfer_cnt_q + 8'd1;
            end else begin
              bit_q  <= bit_q - 3'd1;
              mosi_o <= tx_q[7];
              tx_q   <= {tx_q[6:0], 1'b0};
            end
          end
        end
      end
    end
  end

endmodule

`default_nettype wire
