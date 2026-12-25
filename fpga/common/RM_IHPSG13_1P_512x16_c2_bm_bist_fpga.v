// FPGA 와 XSim 에서 IHP 512x16 SRAM 매크로를 대신하는 block RAM 모델(포트 이름과 동작을 PDK 모델에 맞춤)
`default_nettype none

// Same ports and behaviour as the PDK functional model, including the BIST port: with
// A_BIST_EN = 1 address, data, mask, MEN, WEN and REN come from the A_BIST_* pins (the
// PDK model also takes the clock from A_BIST_CLK; the chip drives both clock pins from
// the same net, so this model keeps A_CLK), and the
// write bit mask A_BM (1 = write the bit; pe_shm writes single bytes with it): synchronous read, the output holds until the next access, a write shows
// the written word (A_REN=1). Contents start at 0 here; the chip's macro is unknown.
// It replaces the macro by module name, so each instance in the chip (u_prog.u_sram,
// the program memory, and u_capmem.u_sram, the deep capture memory) is one block RAM.
module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [8:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output reg  [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [8:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);

  reg [15:0] mem [0:511];
  integer i;
  initial begin
    for (i = 0; i < 512; i = i + 1) mem[i] = 16'd0;
    A_DOUT = 16'd0;
  end

  wire        men  = A_BIST_EN ? A_BIST_MEN  : A_MEN;
  wire        wen  = A_BIST_EN ? A_BIST_WEN  : A_WEN;
  wire        ren  = A_BIST_EN ? A_BIST_REN  : A_REN;
  wire [8:0]  addr = A_BIST_EN ? A_BIST_ADDR : A_ADDR;
  wire [15:0] din  = A_BIST_EN ? A_BIST_DIN  : A_DIN;
  wire [15:0] bm   = A_BIST_EN ? A_BIST_BM   : A_BM;

  always @(posedge A_CLK) begin
    if (men && wen) begin
      mem[addr] <= (mem[addr] & ~bm) | (din & bm);
      if (ren) A_DOUT <= (mem[addr] & ~bm) | (din & bm);
    end else if (men && ren) begin
      A_DOUT <= mem[addr];
    end
  end

  wire _unused = &{A_DLY, A_BIST_CLK, 1'b0};

endmodule
