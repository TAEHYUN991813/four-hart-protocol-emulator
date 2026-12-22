// 면적 실험(안 2): clocked 모드 전용 "clock 마다 lane 당 1 비트" 송수신 경로와 설정형 CRC(폭 32, 다항식 레지스터, clock 당 1~4 비트)
module hs_path_rmii_opt2 (
  input  wire clk, input wire rst_n,
  input  wire en, input wire [1:0] lanes,          // 0: 1 lane, 1: 2, 2: 4
  input  wire lsb,
  // TX: FIFO head (8 bits) and its valid; pop one clock before the last symbol
  input  wire [7:0] thead, input wire tv, output wire tpop,
  output reg  [3:0] tx_lanes, output reg tx_on,
  // RX: lane inputs (after the synchronizer) and a frame enable input (e.g. CRS_DV, generic)
  input  wire [3:0] rx_lanes, input wire rx_en,
  output reg  [7:0] rbyte, output reg rpush,
  // CRC: polynomial, init, width 32, bits per clock = lane count, on the TX or the RX stream
  input  wire [31:0] poly, input wire [31:0] cinit, input wire crc_rx, input wire crc_clr,
  output reg  [31:0] crc
);
  wire [2:0] nb = (lanes == 2'd0) ? 3'd1 : (lanes == 2'd1) ? 3'd2 : 3'd4;
  reg  [7:0] tsr; reg [3:0] tcnt;       // bits left in the TX byte
  assign tpop = en && tv && (tcnt <= {1'b0, nb});
  wire [3:0] tnow = lsb ? tsr[3:0] : {tsr[4], tsr[5], tsr[6], tsr[7]};
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin tsr <= 0; tcnt <= 0; tx_lanes <= 0; tx_on <= 0; end
    else if (!en) begin tcnt <= 0; tx_on <= 0; tx_lanes <= 0; end
    else begin
      tx_on <= (tcnt != 0) || tv;
      if (tcnt != 0) begin
        tx_lanes <= tnow & ((4'd1 << nb) - 4'd1);
        tsr  <= lsb ? tsr >> nb : tsr << nb;
        tcnt <= tcnt - {1'b0, nb};
      end
      if (tpop) begin tsr <= thead; tcnt <= 4'd8; end
    end
  reg [7:0] rsr; reg [3:0] rcnt;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin rsr <= 0; rcnt <= 0; rbyte <= 0; rpush <= 0; end
    else begin
      rpush <= 1'b0;
      if (!en || !rx_en) rcnt <= 0;
      else begin
        rsr <= lsb ? ({rx_lanes, rsr[7:4]} >> (4 - nb)) | (rsr >> nb) : (rsr << nb) | ({4'd0, rx_lanes} & ((8'd1 << nb) - 1));
        rcnt <= rcnt + {1'b0, nb};
        if (rcnt + nb >= 8) begin rpush <= 1'b1; rbyte <= rsr; rcnt <= 0; end
      end
    end
  // CRC, up to 4 bits per clock, LSB of the stream first, configurable polynomial
  wire [3:0] cb = crc_rx ? rx_lanes : tx_lanes;
  reg [31:0] c; integer i;
  always @* begin
    c = crc;
    for (i = 0; i < 4; i = i + 1)
      if (i < nb) c = (c >> 1) ^ (((c[0] ^ cb[i]) != 0) ? poly : 32'd0);
  end
  always @(posedge clk or negedge rst_n)
    if (!rst_n) crc <= 0;
    else if (crc_clr) crc <= cinit;
    else if (en && (crc_rx ? rx_en : tx_on)) crc <= c;
endmodule
