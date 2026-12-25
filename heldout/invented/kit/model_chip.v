// 칩 자리에 서는 빈 블록: 노드 모형이 m_oe 와 m_out 으로 여덟 핀을 움직임 (./run model)
`default_nettype none
module tt_um_taehyun9999_protocol_emulator (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
  reg [7:0] m_oe = 0, m_out = 0;
  assign uio_oe = m_oe;
  assign uio_out = m_out;
  assign uo_out = 8'd0;
endmodule
