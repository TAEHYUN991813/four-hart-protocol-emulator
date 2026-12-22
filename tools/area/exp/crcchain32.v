// 면적 실험: hart CRC 명령의 8 단 xor 사슬(폭 32, 반사 선택 포함)
module crcchain32 (input [31:0] q, input [31:0] p, input [7:0] rd, input [2:0] n, input rf, output reg [31:0] o);
  reg [31:0] ci, cp, sh; reg [7:0] rdr, d; integer i;
  always @* begin
    for (i=0;i<8;i=i+1) rdr[i]=rd[7-i];
    d = rf ? (rdr >> (3'd7-n)) : rd;
    for (i=0;i<32;i=i+1) begin ci[i]=rf?q[31-i]:q[i]; cp[i]=rf?p[31-i]:p[i]; end
    sh=ci;
    for (i=7;i>=0;i=i-1) if (i<=n) sh={sh[30:0],1'b0}^((sh[31]^d[i])?cp:{32{1'b0}});
    for (i=0;i<32;i=i+1) o[i]=rf?sh[31-i]:sh[i];
  end
endmodule
