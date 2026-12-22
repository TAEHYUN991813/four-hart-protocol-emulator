// 면적 실험: hart CRC 명령의 8 단 xor 사슬(폭 16, 반사 선택 포함)
module crcchain16 (input [15:0] q, input [15:0] p, input [7:0] rd, input [2:0] n, input rf, output reg [15:0] o);
  reg [15:0] ci, cp, sh; reg [7:0] rdr, d; integer i;
  always @* begin
    for (i=0;i<8;i=i+1) rdr[i]=rd[7-i];
    d = rf ? (rdr >> (3'd7-n)) : rd;
    for (i=0;i<16;i=i+1) begin ci[i]=rf?q[15-i]:q[i]; cp[i]=rf?p[15-i]:p[i]; end
    sh=ci;
    for (i=7;i>=0;i=i-1) if (i<=n) sh={sh[14:0],1'b0}^((sh[15]^d[i])?cp:{16{1'b0}});
    for (i=0;i<16;i=i+1) o[i]=rf?sh[15-i]:sh[i];
  end
endmodule
