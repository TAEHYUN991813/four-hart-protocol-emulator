// 프레임 사이에 설정한 주기와 폭으로 lane 값을 내는 주기 펄스와 프레임 뒤 최소 쉼 간격을 만드는 Protocol Block 하위 모듈
`default_nettype none

// Periodic pulse and gap between frames (PE_SU_ABSORB_PLAN 28.2, G8). A sub-module of the
// Protocol Block (pe_pblock): pe_pblock owns the pins and the frames, this module only says when a
// pulse is due and how long a new frame must wait. Every number is a setting (x_ registers,
// all 0 after reset and clear, and 0 means off); none is built in.
//
// Settings (docs/pblock.md, "Pulse sub-module"):
//   P (20 bits, clocks)  pulse period; 0 = no pulse
//   W (8 bits, clocks)   pulse width;  0 = no pulse
//   N (16 bits, clocks)  hold after the end of a frame (minimum gap before the next frame)
//   VAL[1:0]             lane 0 and lane 1 values during a pulse (p_val)
//   RS_TX, RS_RX, RS_WR  restart events: end of a sent frame (tx_end), start of a received
//                        frame (rising edge of rx_frame), a write to this module (x_we)
//
// Timer: cnt counts clocks. A clock with cnt = 0 follows reset, clear, a selected restart
// event and the start of a pulse. When cnt reaches P - 1 it stops there (the pulse is due)
// and the pulse starts in the next clock in which nothing holds it back: no pulse and no
// gap running (hc = 0), no frame being sent (tx_act), the pins free (idle_ok), no frame end
// in that clock. So with nothing in the way the first pulse clock is P clocks after a clock
// with cnt = 0, and pulses repeat every P clocks (every W + 1 when P <= W: two pulses never
// touch). The compare is an equality on 20 bits: a P written below the running count waits
// for the count to wrap (a restart on writes, RS_WR, avoids that).
//
// Hold counter: hc counts down one per clock; p_hold = (hc != 0). A pulse loads W (with
// pls = 1), a frame end loads N (with pls = 0, ending a pulse in progress). So p_hold is
// high for exactly W clocks of a pulse or N clocks after a frame end, and low for at least
// one clock between two such runs. p_drv = pls and hc != 0 and not tx_act: a frame being
// sent always wins, and a frame that starts during a pulse ends that pulse.
module pe_pulse (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       clear,      // soft reset: every register to its reset value
    input  wire       x_we,       // write x_wd to register x_addr (one clock)
    input  wire [5:0] x_addr,
    input  wire [7:0] x_wd,
    output reg  [7:0] x_rd,       // register x_addr, combinational
    input  wire       tx_act,     // pe_pblock is sending a frame
    input  wire       tx_end,     // last clock of a sent frame
    input  wire       rx_frame,   // a received frame is in progress
    input  wire       idle_ok,    // pe_pblock may drive the lanes with the pulse now
    output wire       p_drv,      // drive p_val on the lanes in this clock
    output wire [1:0] p_val,      // lane 0 and lane 1 values of the pulse
    output wire       p_hold      // a new frame must not start in this clock
`ifdef FORMAL
  , output wire [19:0] dbg_cnt,
    output wire [15:0] dbg_hc,
    output wire        dbg_pls,
    output wire [48:0] dbg_cfg,
    output wire        dbg_rxq
`endif
);

  localparam [5:0] A_PER0 = 6'd0, A_PER1 = 6'd1, A_PER2 = 6'd2, A_WID = 6'd3,
                   A_GAP0 = 6'd4, A_GAP1 = 6'd5, A_CTL = 6'd6;

  reg  [19:0] per;
  reg  [7:0]  wid;
  reg  [15:0] gap;
  reg  [4:0]  ctl;      // [1:0] VAL, [2] RS_TX, [3] RS_RX, [4] RS_WR
  reg  [19:0] cnt;
  reg  [15:0] hc;
  reg         pls;
  reg         rx_q;

  wire        due     = (per != 20'd0) && (wid != 8'd0) && (cnt == per - 20'd1);
  wire        rx_rise = rx_frame && !rx_q;
  wire        restart = (ctl[2] && tx_end) || (ctl[3] && rx_rise) || (ctl[4] && x_we);
  wire        fire    = due && (hc == 16'd0) && !tx_act && idle_ok && !tx_end;

  assign p_hold = (hc != 16'd0);
  assign p_drv  = pls && p_hold && !tx_act;
  assign p_val  = ctl[1:0];

  always @(*) begin
    case (x_addr)
      A_PER0:  x_rd = per[7:0];
      A_PER1:  x_rd = per[15:8];
      A_PER2:  x_rd = {4'd0, per[19:16]};
      A_WID:   x_rd = wid;
      A_GAP0:  x_rd = gap[7:0];
      A_GAP1:  x_rd = gap[15:8];
      A_CTL:   x_rd = {3'd0, ctl};
      default: x_rd = 8'd0;
    endcase
  end

  // Settings.
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      per <= 20'd0;
      wid <= 8'd0;
      gap <= 16'd0;
      ctl <= 5'd0;
    end else if (clear) begin
      per <= 20'd0;
      wid <= 8'd0;
      gap <= 16'd0;
      ctl <= 5'd0;
    end else if (x_we) begin
      case (x_addr)
        A_PER0:  per[7:0]   <= x_wd;
        A_PER1:  per[15:8]  <= x_wd;
        A_PER2:  per[19:16] <= x_wd[3:0];
        A_WID:   wid        <= x_wd;
        A_GAP0:  gap[7:0]   <= x_wd;
        A_GAP1:  gap[15:8]  <= x_wd;
        A_CTL:   ctl        <= x_wd[4:0];
        default: ;
      endcase
    end
  end

  // Timer, hold counter, pulse flag.
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      cnt  <= 20'd0;
      hc   <= 16'd0;
      pls  <= 1'b0;
      rx_q <= 1'b0;
    end else begin
      rx_q <= rx_frame;
      if (clear) begin
        cnt <= 20'd0;
        hc  <= 16'd0;
        pls <= 1'b0;
      end else begin
        // cnt: restart, start of a pulse, or count up to P - 1 and stay there.
        if (restart || fire) cnt <= 20'd0;
        else if (!due) cnt <= cnt + 20'd1;
        // hc and pls: a frame end starts the gap; a pulse starts with W; a frame being
        // sent ends a pulse; otherwise count down.
        if (tx_end) begin
          hc  <= gap;
          pls <= 1'b0;
        end else if (fire) begin
          hc  <= {8'd0, wid};
          pls <= 1'b1;
        end else if (tx_act && pls) begin
          hc  <= 16'd0;
          pls <= 1'b0;
        end else if (hc != 16'd0) begin
          hc  <= hc - 16'd1;
          if (hc == 16'd1) pls <= 1'b0;
        end
      end
    end
  end

`ifdef FORMAL
  assign dbg_cnt = cnt; assign dbg_hc = hc; assign dbg_pls = pls;
  assign dbg_cfg = {ctl, gap, wid, per}; assign dbg_rxq = rx_q;
`endif

endmodule
