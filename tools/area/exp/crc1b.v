// 면적 실험: 선로 CRC 의 1 비트 단계(32 비트, 설정 다항식)
module crc1b (input [31:0] c, input [31:0] p, input b, output [31:0] o);
  assign o = (c >> 1) ^ ((c[0] ^ b) ? p : 32'd0);
endmodule
