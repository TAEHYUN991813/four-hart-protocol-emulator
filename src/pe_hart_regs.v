// 하드웨어 스레드 하나의 PC, 타이머, 플래그 상태를 보관하는 레지스터 묶음
`default_nettype none

// Architectural state of one hart. The next-state logic is shared and lives in pe_core.
// late is sticky: a twait found its period already over. Only clear resets it.
// psc is the timer prescale (unit 2^psc ticks), pre counts the ticks of the unit.
module pe_hart_regs (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,
    input  wire [9:0]  clear_pc,
    input  wire        we,
    input  wire [9:0]  pc_d,
    input  wire [9:0]  lr_d,
    input  wire [15:0] tmr_d,
    input  wire [15:0] per_d,
    input  wire        frozen_d,
    input  wire        z_d,
    input  wire        c_d,
    input  wire        halted_d,
    input  wire        late_d,
    input  wire [15:0] crc_d,
    input  wire [15:0] poly_d,
    input  wire [2:0]  psc_d,
    input  wire [6:0]  pre_d,
    output reg  [9:0]  pc,
    output reg  [9:0]  lr,
    output reg  [15:0] tmr,
    output reg  [15:0] per,
    output reg         frozen,
    output reg         z,
    output reg         c,
    output reg         halted,
    output reg         late,
    output reg  [15:0] crc,
    output reg  [15:0] poly,
    output reg  [2:0]  psc,
    output reg  [6:0]  pre
);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pc     <= 10'd0;
      lr     <= 10'd0;
      tmr    <= 16'd0;
      per    <= 16'd0;
      frozen <= 1'b0;
      z      <= 1'b0;
      c      <= 1'b0;
      halted <= 1'b0;
      late   <= 1'b0;
      crc    <= 16'd0;
      poly   <= 16'd0;
      psc    <= 3'd0;
      pre    <= 7'd0;
    end else if (clear) begin
      pc     <= clear_pc;
      lr     <= 10'd0;
      tmr    <= 16'd0;
      per    <= 16'd0;
      frozen <= 1'b0;
      z      <= 1'b0;
      c      <= 1'b0;
      halted <= 1'b0;
      late   <= 1'b0;
      crc    <= 16'd0;
      poly   <= 16'd0;
      psc    <= 3'd0;
      pre    <= 7'd0;
    end else if (we) begin
      pc     <= pc_d;
      lr     <= lr_d;
      tmr    <= tmr_d;
      per    <= per_d;
      frozen <= frozen_d;
      z      <= z_d;
      c      <= c_d;
      halted <= halted_d;
      late   <= late_d;
      crc    <= crc_d;
      poly   <= poly_d;
      psc    <= psc_d;
      pre    <= pre_d;
    end
  end

endmodule
