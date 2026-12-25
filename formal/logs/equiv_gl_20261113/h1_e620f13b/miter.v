module top(
  input wire [0:0] \clk ,
  input wire [0:0] \ena ,
  input wire [0:0] \rst_n ,
  input wire [15:0] \u_capmem.u_sram.A_DOUT ,
  input wire [15:0] \u_prog.u_sram.A_DOUT ,
  input wire [15:0] \u_prog1.u_sram.A_DOUT ,
  input wire [15:0] \u_shm.u_sram.u_sram.A_DOUT ,
  input wire [15:0] \u_shm1.u_sram.u_sram.A_DOUT ,
  input wire [7:0] \ui_in ,
  input wire [7:0] \uio_in ,
  output wire bad, output wire cons);
  reg [2:0] steps = 3'd0;
  always @($global_clock) if (steps != 3'd7) steps <= steps + 3'd1;
  reg clk_r = 1'b0;
  always @($global_clock) clk_r <= ~clk_r;
  wire in_reset = (steps < 3'd3);
  wire compare = (steps > 3'd3);
  wire [13:0] gs;
  wire [4:0] ts;
  wire [8:0] \g.u_capmem.u_sram.A_ADDR , \t.u_capmem.u_sram.A_ADDR ;
  wire [8:0] \g.u_capmem.u_sram.A_BIST_ADDR , \t.u_capmem.u_sram.A_BIST_ADDR ;
  wire [15:0] \g.u_capmem.u_sram.A_BIST_BM , \t.u_capmem.u_sram.A_BIST_BM ;
  wire [0:0] \g.u_capmem.u_sram.A_BIST_CLK , \t.u_capmem.u_sram.A_BIST_CLK ;
  wire [15:0] \g.u_capmem.u_sram.A_BIST_DIN , \t.u_capmem.u_sram.A_BIST_DIN ;
  wire [0:0] \g.u_capmem.u_sram.A_BIST_EN , \t.u_capmem.u_sram.A_BIST_EN ;
  wire [0:0] \g.u_capmem.u_sram.A_BIST_MEN , \t.u_capmem.u_sram.A_BIST_MEN ;
  wire [0:0] \g.u_capmem.u_sram.A_BIST_REN , \t.u_capmem.u_sram.A_BIST_REN ;
  wire [0:0] \g.u_capmem.u_sram.A_BIST_WEN , \t.u_capmem.u_sram.A_BIST_WEN ;
  wire [15:0] \g.u_capmem.u_sram.A_BM , \t.u_capmem.u_sram.A_BM ;
  wire [0:0] \g.u_capmem.u_sram.A_CLK , \t.u_capmem.u_sram.A_CLK ;
  wire [15:0] \g.u_capmem.u_sram.A_DIN , \t.u_capmem.u_sram.A_DIN ;
  wire [0:0] \g.u_capmem.u_sram.A_DLY , \t.u_capmem.u_sram.A_DLY ;
  wire [0:0] \g.u_capmem.u_sram.A_MEN , \t.u_capmem.u_sram.A_MEN ;
  wire [0:0] \g.u_capmem.u_sram.A_REN , \t.u_capmem.u_sram.A_REN ;
  wire [0:0] \g.u_capmem.u_sram.A_WEN , \t.u_capmem.u_sram.A_WEN ;
  wire [9:0] \g.u_prog.u_sram.A_ADDR , \t.u_prog.u_sram.A_ADDR ;
  wire [9:0] \g.u_prog.u_sram.A_BIST_ADDR , \t.u_prog.u_sram.A_BIST_ADDR ;
  wire [15:0] \g.u_prog.u_sram.A_BIST_BM , \t.u_prog.u_sram.A_BIST_BM ;
  wire [0:0] \g.u_prog.u_sram.A_BIST_CLK , \t.u_prog.u_sram.A_BIST_CLK ;
  wire [15:0] \g.u_prog.u_sram.A_BIST_DIN , \t.u_prog.u_sram.A_BIST_DIN ;
  wire [0:0] \g.u_prog.u_sram.A_BIST_EN , \t.u_prog.u_sram.A_BIST_EN ;
  wire [0:0] \g.u_prog.u_sram.A_BIST_MEN , \t.u_prog.u_sram.A_BIST_MEN ;
  wire [0:0] \g.u_prog.u_sram.A_BIST_REN , \t.u_prog.u_sram.A_BIST_REN ;
  wire [0:0] \g.u_prog.u_sram.A_BIST_WEN , \t.u_prog.u_sram.A_BIST_WEN ;
  wire [15:0] \g.u_prog.u_sram.A_BM , \t.u_prog.u_sram.A_BM ;
  wire [0:0] \g.u_prog.u_sram.A_CLK , \t.u_prog.u_sram.A_CLK ;
  wire [15:0] \g.u_prog.u_sram.A_DIN , \t.u_prog.u_sram.A_DIN ;
  wire [0:0] \g.u_prog.u_sram.A_DLY , \t.u_prog.u_sram.A_DLY ;
  wire [0:0] \g.u_prog.u_sram.A_MEN , \t.u_prog.u_sram.A_MEN ;
  wire [0:0] \g.u_prog.u_sram.A_REN , \t.u_prog.u_sram.A_REN ;
  wire [0:0] \g.u_prog.u_sram.A_WEN , \t.u_prog.u_sram.A_WEN ;
  wire [9:0] \g.u_prog1.u_sram.A_ADDR , \t.u_prog1.u_sram.A_ADDR ;
  wire [9:0] \g.u_prog1.u_sram.A_BIST_ADDR , \t.u_prog1.u_sram.A_BIST_ADDR ;
  wire [15:0] \g.u_prog1.u_sram.A_BIST_BM , \t.u_prog1.u_sram.A_BIST_BM ;
  wire [0:0] \g.u_prog1.u_sram.A_BIST_CLK , \t.u_prog1.u_sram.A_BIST_CLK ;
  wire [15:0] \g.u_prog1.u_sram.A_BIST_DIN , \t.u_prog1.u_sram.A_BIST_DIN ;
  wire [0:0] \g.u_prog1.u_sram.A_BIST_EN , \t.u_prog1.u_sram.A_BIST_EN ;
  wire [0:0] \g.u_prog1.u_sram.A_BIST_MEN , \t.u_prog1.u_sram.A_BIST_MEN ;
  wire [0:0] \g.u_prog1.u_sram.A_BIST_REN , \t.u_prog1.u_sram.A_BIST_REN ;
  wire [0:0] \g.u_prog1.u_sram.A_BIST_WEN , \t.u_prog1.u_sram.A_BIST_WEN ;
  wire [15:0] \g.u_prog1.u_sram.A_BM , \t.u_prog1.u_sram.A_BM ;
  wire [0:0] \g.u_prog1.u_sram.A_CLK , \t.u_prog1.u_sram.A_CLK ;
  wire [15:0] \g.u_prog1.u_sram.A_DIN , \t.u_prog1.u_sram.A_DIN ;
  wire [0:0] \g.u_prog1.u_sram.A_DLY , \t.u_prog1.u_sram.A_DLY ;
  wire [0:0] \g.u_prog1.u_sram.A_MEN , \t.u_prog1.u_sram.A_MEN ;
  wire [0:0] \g.u_prog1.u_sram.A_REN , \t.u_prog1.u_sram.A_REN ;
  wire [0:0] \g.u_prog1.u_sram.A_WEN , \t.u_prog1.u_sram.A_WEN ;
  wire [8:0] \g.u_shm.u_sram.u_sram.A_ADDR , \t.u_shm.u_sram.u_sram.A_ADDR ;
  wire [8:0] \g.u_shm.u_sram.u_sram.A_BIST_ADDR , \t.u_shm.u_sram.u_sram.A_BIST_ADDR ;
  wire [15:0] \g.u_shm.u_sram.u_sram.A_BIST_BM , \t.u_shm.u_sram.u_sram.A_BIST_BM ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_BIST_CLK , \t.u_shm.u_sram.u_sram.A_BIST_CLK ;
  wire [15:0] \g.u_shm.u_sram.u_sram.A_BIST_DIN , \t.u_shm.u_sram.u_sram.A_BIST_DIN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_BIST_EN , \t.u_shm.u_sram.u_sram.A_BIST_EN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_BIST_MEN , \t.u_shm.u_sram.u_sram.A_BIST_MEN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_BIST_REN , \t.u_shm.u_sram.u_sram.A_BIST_REN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_BIST_WEN , \t.u_shm.u_sram.u_sram.A_BIST_WEN ;
  wire [15:0] \g.u_shm.u_sram.u_sram.A_BM , \t.u_shm.u_sram.u_sram.A_BM ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_CLK , \t.u_shm.u_sram.u_sram.A_CLK ;
  wire [15:0] \g.u_shm.u_sram.u_sram.A_DIN , \t.u_shm.u_sram.u_sram.A_DIN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_DLY , \t.u_shm.u_sram.u_sram.A_DLY ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_MEN , \t.u_shm.u_sram.u_sram.A_MEN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_REN , \t.u_shm.u_sram.u_sram.A_REN ;
  wire [0:0] \g.u_shm.u_sram.u_sram.A_WEN , \t.u_shm.u_sram.u_sram.A_WEN ;
  wire [8:0] \g.u_shm1.u_sram.u_sram.A_ADDR , \t.u_shm1.u_sram.u_sram.A_ADDR ;
  wire [8:0] \g.u_shm1.u_sram.u_sram.A_BIST_ADDR , \t.u_shm1.u_sram.u_sram.A_BIST_ADDR ;
  wire [15:0] \g.u_shm1.u_sram.u_sram.A_BIST_BM , \t.u_shm1.u_sram.u_sram.A_BIST_BM ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_BIST_CLK , \t.u_shm1.u_sram.u_sram.A_BIST_CLK ;
  wire [15:0] \g.u_shm1.u_sram.u_sram.A_BIST_DIN , \t.u_shm1.u_sram.u_sram.A_BIST_DIN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_BIST_EN , \t.u_shm1.u_sram.u_sram.A_BIST_EN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_BIST_MEN , \t.u_shm1.u_sram.u_sram.A_BIST_MEN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_BIST_REN , \t.u_shm1.u_sram.u_sram.A_BIST_REN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_BIST_WEN , \t.u_shm1.u_sram.u_sram.A_BIST_WEN ;
  wire [15:0] \g.u_shm1.u_sram.u_sram.A_BM , \t.u_shm1.u_sram.u_sram.A_BM ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_CLK , \t.u_shm1.u_sram.u_sram.A_CLK ;
  wire [15:0] \g.u_shm1.u_sram.u_sram.A_DIN , \t.u_shm1.u_sram.u_sram.A_DIN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_DLY , \t.u_shm1.u_sram.u_sram.A_DLY ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_MEN , \t.u_shm1.u_sram.u_sram.A_MEN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_REN , \t.u_shm1.u_sram.u_sram.A_REN ;
  wire [0:0] \g.u_shm1.u_sram.u_sram.A_WEN , \t.u_shm1.u_sram.u_sram.A_WEN ;
  wire [7:0] \g.uio_oe , \t.uio_oe ;
  wire [7:0] \g.uio_out , \t.uio_out ;
  wire [7:0] \g.uo_out , \t.uo_out ;
  gold u_gold (
    .\clk (clk_r),
    .\ena (\ena ),
    .\rst_n ((\rst_n & ~in_reset)),
    .\u_capmem.u_sram.A_DOUT (\u_capmem.u_sram.A_DOUT ),
    .\u_prog.u_sram.A_DOUT (\u_prog.u_sram.A_DOUT ),
    .\u_prog1.u_sram.A_DOUT (\u_prog1.u_sram.A_DOUT ),
    .\u_shm.u_sram.u_sram.A_DOUT (\u_shm.u_sram.u_sram.A_DOUT ),
    .\u_shm1.u_sram.u_sram.A_DOUT (\u_shm1.u_sram.u_sram.A_DOUT ),
    .\ui_in (\ui_in ),
    .\uio_in (\uio_in ),
    .\u_capmem.u_sram.A_ADDR (\g.u_capmem.u_sram.A_ADDR ),
    .\u_capmem.u_sram.A_BIST_ADDR (\g.u_capmem.u_sram.A_BIST_ADDR ),
    .\u_capmem.u_sram.A_BIST_BM (\g.u_capmem.u_sram.A_BIST_BM ),
    .\u_capmem.u_sram.A_BIST_CLK (\g.u_capmem.u_sram.A_BIST_CLK ),
    .\u_capmem.u_sram.A_BIST_DIN (\g.u_capmem.u_sram.A_BIST_DIN ),
    .\u_capmem.u_sram.A_BIST_EN (\g.u_capmem.u_sram.A_BIST_EN ),
    .\u_capmem.u_sram.A_BIST_MEN (\g.u_capmem.u_sram.A_BIST_MEN ),
    .\u_capmem.u_sram.A_BIST_REN (\g.u_capmem.u_sram.A_BIST_REN ),
    .\u_capmem.u_sram.A_BIST_WEN (\g.u_capmem.u_sram.A_BIST_WEN ),
    .\u_capmem.u_sram.A_BM (\g.u_capmem.u_sram.A_BM ),
    .\u_capmem.u_sram.A_CLK (\g.u_capmem.u_sram.A_CLK ),
    .\u_capmem.u_sram.A_DIN (\g.u_capmem.u_sram.A_DIN ),
    .\u_capmem.u_sram.A_DLY (\g.u_capmem.u_sram.A_DLY ),
    .\u_capmem.u_sram.A_MEN (\g.u_capmem.u_sram.A_MEN ),
    .\u_capmem.u_sram.A_REN (\g.u_capmem.u_sram.A_REN ),
    .\u_capmem.u_sram.A_WEN (\g.u_capmem.u_sram.A_WEN ),
    .\u_prog.u_sram.A_ADDR (\g.u_prog.u_sram.A_ADDR ),
    .\u_prog.u_sram.A_BIST_ADDR (\g.u_prog.u_sram.A_BIST_ADDR ),
    .\u_prog.u_sram.A_BIST_BM (\g.u_prog.u_sram.A_BIST_BM ),
    .\u_prog.u_sram.A_BIST_CLK (\g.u_prog.u_sram.A_BIST_CLK ),
    .\u_prog.u_sram.A_BIST_DIN (\g.u_prog.u_sram.A_BIST_DIN ),
    .\u_prog.u_sram.A_BIST_EN (\g.u_prog.u_sram.A_BIST_EN ),
    .\u_prog.u_sram.A_BIST_MEN (\g.u_prog.u_sram.A_BIST_MEN ),
    .\u_prog.u_sram.A_BIST_REN (\g.u_prog.u_sram.A_BIST_REN ),
    .\u_prog.u_sram.A_BIST_WEN (\g.u_prog.u_sram.A_BIST_WEN ),
    .\u_prog.u_sram.A_BM (\g.u_prog.u_sram.A_BM ),
    .\u_prog.u_sram.A_CLK (\g.u_prog.u_sram.A_CLK ),
    .\u_prog.u_sram.A_DIN (\g.u_prog.u_sram.A_DIN ),
    .\u_prog.u_sram.A_DLY (\g.u_prog.u_sram.A_DLY ),
    .\u_prog.u_sram.A_MEN (\g.u_prog.u_sram.A_MEN ),
    .\u_prog.u_sram.A_REN (\g.u_prog.u_sram.A_REN ),
    .\u_prog.u_sram.A_WEN (\g.u_prog.u_sram.A_WEN ),
    .\u_prog1.u_sram.A_ADDR (\g.u_prog1.u_sram.A_ADDR ),
    .\u_prog1.u_sram.A_BIST_ADDR (\g.u_prog1.u_sram.A_BIST_ADDR ),
    .\u_prog1.u_sram.A_BIST_BM (\g.u_prog1.u_sram.A_BIST_BM ),
    .\u_prog1.u_sram.A_BIST_CLK (\g.u_prog1.u_sram.A_BIST_CLK ),
    .\u_prog1.u_sram.A_BIST_DIN (\g.u_prog1.u_sram.A_BIST_DIN ),
    .\u_prog1.u_sram.A_BIST_EN (\g.u_prog1.u_sram.A_BIST_EN ),
    .\u_prog1.u_sram.A_BIST_MEN (\g.u_prog1.u_sram.A_BIST_MEN ),
    .\u_prog1.u_sram.A_BIST_REN (\g.u_prog1.u_sram.A_BIST_REN ),
    .\u_prog1.u_sram.A_BIST_WEN (\g.u_prog1.u_sram.A_BIST_WEN ),
    .\u_prog1.u_sram.A_BM (\g.u_prog1.u_sram.A_BM ),
    .\u_prog1.u_sram.A_CLK (\g.u_prog1.u_sram.A_CLK ),
    .\u_prog1.u_sram.A_DIN (\g.u_prog1.u_sram.A_DIN ),
    .\u_prog1.u_sram.A_DLY (\g.u_prog1.u_sram.A_DLY ),
    .\u_prog1.u_sram.A_MEN (\g.u_prog1.u_sram.A_MEN ),
    .\u_prog1.u_sram.A_REN (\g.u_prog1.u_sram.A_REN ),
    .\u_prog1.u_sram.A_WEN (\g.u_prog1.u_sram.A_WEN ),
    .\u_shm.u_sram.u_sram.A_ADDR (\g.u_shm.u_sram.u_sram.A_ADDR ),
    .\u_shm.u_sram.u_sram.A_BIST_ADDR (\g.u_shm.u_sram.u_sram.A_BIST_ADDR ),
    .\u_shm.u_sram.u_sram.A_BIST_BM (\g.u_shm.u_sram.u_sram.A_BIST_BM ),
    .\u_shm.u_sram.u_sram.A_BIST_CLK (\g.u_shm.u_sram.u_sram.A_BIST_CLK ),
    .\u_shm.u_sram.u_sram.A_BIST_DIN (\g.u_shm.u_sram.u_sram.A_BIST_DIN ),
    .\u_shm.u_sram.u_sram.A_BIST_EN (\g.u_shm.u_sram.u_sram.A_BIST_EN ),
    .\u_shm.u_sram.u_sram.A_BIST_MEN (\g.u_shm.u_sram.u_sram.A_BIST_MEN ),
    .\u_shm.u_sram.u_sram.A_BIST_REN (\g.u_shm.u_sram.u_sram.A_BIST_REN ),
    .\u_shm.u_sram.u_sram.A_BIST_WEN (\g.u_shm.u_sram.u_sram.A_BIST_WEN ),
    .\u_shm.u_sram.u_sram.A_BM (\g.u_shm.u_sram.u_sram.A_BM ),
    .\u_shm.u_sram.u_sram.A_CLK (\g.u_shm.u_sram.u_sram.A_CLK ),
    .\u_shm.u_sram.u_sram.A_DIN (\g.u_shm.u_sram.u_sram.A_DIN ),
    .\u_shm.u_sram.u_sram.A_DLY (\g.u_shm.u_sram.u_sram.A_DLY ),
    .\u_shm.u_sram.u_sram.A_MEN (\g.u_shm.u_sram.u_sram.A_MEN ),
    .\u_shm.u_sram.u_sram.A_REN (\g.u_shm.u_sram.u_sram.A_REN ),
    .\u_shm.u_sram.u_sram.A_WEN (\g.u_shm.u_sram.u_sram.A_WEN ),
    .\u_shm1.u_sram.u_sram.A_ADDR (\g.u_shm1.u_sram.u_sram.A_ADDR ),
    .\u_shm1.u_sram.u_sram.A_BIST_ADDR (\g.u_shm1.u_sram.u_sram.A_BIST_ADDR ),
    .\u_shm1.u_sram.u_sram.A_BIST_BM (\g.u_shm1.u_sram.u_sram.A_BIST_BM ),
    .\u_shm1.u_sram.u_sram.A_BIST_CLK (\g.u_shm1.u_sram.u_sram.A_BIST_CLK ),
    .\u_shm1.u_sram.u_sram.A_BIST_DIN (\g.u_shm1.u_sram.u_sram.A_BIST_DIN ),
    .\u_shm1.u_sram.u_sram.A_BIST_EN (\g.u_shm1.u_sram.u_sram.A_BIST_EN ),
    .\u_shm1.u_sram.u_sram.A_BIST_MEN (\g.u_shm1.u_sram.u_sram.A_BIST_MEN ),
    .\u_shm1.u_sram.u_sram.A_BIST_REN (\g.u_shm1.u_sram.u_sram.A_BIST_REN ),
    .\u_shm1.u_sram.u_sram.A_BIST_WEN (\g.u_shm1.u_sram.u_sram.A_BIST_WEN ),
    .\u_shm1.u_sram.u_sram.A_BM (\g.u_shm1.u_sram.u_sram.A_BM ),
    .\u_shm1.u_sram.u_sram.A_CLK (\g.u_shm1.u_sram.u_sram.A_CLK ),
    .\u_shm1.u_sram.u_sram.A_DIN (\g.u_shm1.u_sram.u_sram.A_DIN ),
    .\u_shm1.u_sram.u_sram.A_DLY (\g.u_shm1.u_sram.u_sram.A_DLY ),
    .\u_shm1.u_sram.u_sram.A_MEN (\g.u_shm1.u_sram.u_sram.A_MEN ),
    .\u_shm1.u_sram.u_sram.A_REN (\g.u_shm1.u_sram.u_sram.A_REN ),
    .\u_shm1.u_sram.u_sram.A_WEN (\g.u_shm1.u_sram.u_sram.A_WEN ),
    .\uio_oe (\g.uio_oe ),
    .\uio_out (\g.uio_out ),
    .\uo_out (\g.uo_out ),
    .lemma_state(gs)
  );
  gate u_gate (
    .\clk (clk_r),
    .\ena (\ena ),
    .\rst_n ((\rst_n & ~in_reset)),
    .\u_capmem.u_sram.A_DOUT (\u_capmem.u_sram.A_DOUT ),
    .\u_prog.u_sram.A_DOUT (\u_prog.u_sram.A_DOUT ),
    .\u_prog1.u_sram.A_DOUT (\u_prog1.u_sram.A_DOUT ),
    .\u_shm.u_sram.u_sram.A_DOUT (\u_shm.u_sram.u_sram.A_DOUT ),
    .\u_shm1.u_sram.u_sram.A_DOUT (\u_shm1.u_sram.u_sram.A_DOUT ),
    .\ui_in (\ui_in ),
    .\uio_in (\uio_in ),
    .\u_capmem.u_sram.A_ADDR (\t.u_capmem.u_sram.A_ADDR ),
    .\u_capmem.u_sram.A_BIST_ADDR (\t.u_capmem.u_sram.A_BIST_ADDR ),
    .\u_capmem.u_sram.A_BIST_BM (\t.u_capmem.u_sram.A_BIST_BM ),
    .\u_capmem.u_sram.A_BIST_CLK (\t.u_capmem.u_sram.A_BIST_CLK ),
    .\u_capmem.u_sram.A_BIST_DIN (\t.u_capmem.u_sram.A_BIST_DIN ),
    .\u_capmem.u_sram.A_BIST_EN (\t.u_capmem.u_sram.A_BIST_EN ),
    .\u_capmem.u_sram.A_BIST_MEN (\t.u_capmem.u_sram.A_BIST_MEN ),
    .\u_capmem.u_sram.A_BIST_REN (\t.u_capmem.u_sram.A_BIST_REN ),
    .\u_capmem.u_sram.A_BIST_WEN (\t.u_capmem.u_sram.A_BIST_WEN ),
    .\u_capmem.u_sram.A_BM (\t.u_capmem.u_sram.A_BM ),
    .\u_capmem.u_sram.A_CLK (\t.u_capmem.u_sram.A_CLK ),
    .\u_capmem.u_sram.A_DIN (\t.u_capmem.u_sram.A_DIN ),
    .\u_capmem.u_sram.A_DLY (\t.u_capmem.u_sram.A_DLY ),
    .\u_capmem.u_sram.A_MEN (\t.u_capmem.u_sram.A_MEN ),
    .\u_capmem.u_sram.A_REN (\t.u_capmem.u_sram.A_REN ),
    .\u_capmem.u_sram.A_WEN (\t.u_capmem.u_sram.A_WEN ),
    .\u_prog.u_sram.A_ADDR (\t.u_prog.u_sram.A_ADDR ),
    .\u_prog.u_sram.A_BIST_ADDR (\t.u_prog.u_sram.A_BIST_ADDR ),
    .\u_prog.u_sram.A_BIST_BM (\t.u_prog.u_sram.A_BIST_BM ),
    .\u_prog.u_sram.A_BIST_CLK (\t.u_prog.u_sram.A_BIST_CLK ),
    .\u_prog.u_sram.A_BIST_DIN (\t.u_prog.u_sram.A_BIST_DIN ),
    .\u_prog.u_sram.A_BIST_EN (\t.u_prog.u_sram.A_BIST_EN ),
    .\u_prog.u_sram.A_BIST_MEN (\t.u_prog.u_sram.A_BIST_MEN ),
    .\u_prog.u_sram.A_BIST_REN (\t.u_prog.u_sram.A_BIST_REN ),
    .\u_prog.u_sram.A_BIST_WEN (\t.u_prog.u_sram.A_BIST_WEN ),
    .\u_prog.u_sram.A_BM (\t.u_prog.u_sram.A_BM ),
    .\u_prog.u_sram.A_CLK (\t.u_prog.u_sram.A_CLK ),
    .\u_prog.u_sram.A_DIN (\t.u_prog.u_sram.A_DIN ),
    .\u_prog.u_sram.A_DLY (\t.u_prog.u_sram.A_DLY ),
    .\u_prog.u_sram.A_MEN (\t.u_prog.u_sram.A_MEN ),
    .\u_prog.u_sram.A_REN (\t.u_prog.u_sram.A_REN ),
    .\u_prog.u_sram.A_WEN (\t.u_prog.u_sram.A_WEN ),
    .\u_prog1.u_sram.A_ADDR (\t.u_prog1.u_sram.A_ADDR ),
    .\u_prog1.u_sram.A_BIST_ADDR (\t.u_prog1.u_sram.A_BIST_ADDR ),
    .\u_prog1.u_sram.A_BIST_BM (\t.u_prog1.u_sram.A_BIST_BM ),
    .\u_prog1.u_sram.A_BIST_CLK (\t.u_prog1.u_sram.A_BIST_CLK ),
    .\u_prog1.u_sram.A_BIST_DIN (\t.u_prog1.u_sram.A_BIST_DIN ),
    .\u_prog1.u_sram.A_BIST_EN (\t.u_prog1.u_sram.A_BIST_EN ),
    .\u_prog1.u_sram.A_BIST_MEN (\t.u_prog1.u_sram.A_BIST_MEN ),
    .\u_prog1.u_sram.A_BIST_REN (\t.u_prog1.u_sram.A_BIST_REN ),
    .\u_prog1.u_sram.A_BIST_WEN (\t.u_prog1.u_sram.A_BIST_WEN ),
    .\u_prog1.u_sram.A_BM (\t.u_prog1.u_sram.A_BM ),
    .\u_prog1.u_sram.A_CLK (\t.u_prog1.u_sram.A_CLK ),
    .\u_prog1.u_sram.A_DIN (\t.u_prog1.u_sram.A_DIN ),
    .\u_prog1.u_sram.A_DLY (\t.u_prog1.u_sram.A_DLY ),
    .\u_prog1.u_sram.A_MEN (\t.u_prog1.u_sram.A_MEN ),
    .\u_prog1.u_sram.A_REN (\t.u_prog1.u_sram.A_REN ),
    .\u_prog1.u_sram.A_WEN (\t.u_prog1.u_sram.A_WEN ),
    .\u_shm.u_sram.u_sram.A_ADDR (\t.u_shm.u_sram.u_sram.A_ADDR ),
    .\u_shm.u_sram.u_sram.A_BIST_ADDR (\t.u_shm.u_sram.u_sram.A_BIST_ADDR ),
    .\u_shm.u_sram.u_sram.A_BIST_BM (\t.u_shm.u_sram.u_sram.A_BIST_BM ),
    .\u_shm.u_sram.u_sram.A_BIST_CLK (\t.u_shm.u_sram.u_sram.A_BIST_CLK ),
    .\u_shm.u_sram.u_sram.A_BIST_DIN (\t.u_shm.u_sram.u_sram.A_BIST_DIN ),
    .\u_shm.u_sram.u_sram.A_BIST_EN (\t.u_shm.u_sram.u_sram.A_BIST_EN ),
    .\u_shm.u_sram.u_sram.A_BIST_MEN (\t.u_shm.u_sram.u_sram.A_BIST_MEN ),
    .\u_shm.u_sram.u_sram.A_BIST_REN (\t.u_shm.u_sram.u_sram.A_BIST_REN ),
    .\u_shm.u_sram.u_sram.A_BIST_WEN (\t.u_shm.u_sram.u_sram.A_BIST_WEN ),
    .\u_shm.u_sram.u_sram.A_BM (\t.u_shm.u_sram.u_sram.A_BM ),
    .\u_shm.u_sram.u_sram.A_CLK (\t.u_shm.u_sram.u_sram.A_CLK ),
    .\u_shm.u_sram.u_sram.A_DIN (\t.u_shm.u_sram.u_sram.A_DIN ),
    .\u_shm.u_sram.u_sram.A_DLY (\t.u_shm.u_sram.u_sram.A_DLY ),
    .\u_shm.u_sram.u_sram.A_MEN (\t.u_shm.u_sram.u_sram.A_MEN ),
    .\u_shm.u_sram.u_sram.A_REN (\t.u_shm.u_sram.u_sram.A_REN ),
    .\u_shm.u_sram.u_sram.A_WEN (\t.u_shm.u_sram.u_sram.A_WEN ),
    .\u_shm1.u_sram.u_sram.A_ADDR (\t.u_shm1.u_sram.u_sram.A_ADDR ),
    .\u_shm1.u_sram.u_sram.A_BIST_ADDR (\t.u_shm1.u_sram.u_sram.A_BIST_ADDR ),
    .\u_shm1.u_sram.u_sram.A_BIST_BM (\t.u_shm1.u_sram.u_sram.A_BIST_BM ),
    .\u_shm1.u_sram.u_sram.A_BIST_CLK (\t.u_shm1.u_sram.u_sram.A_BIST_CLK ),
    .\u_shm1.u_sram.u_sram.A_BIST_DIN (\t.u_shm1.u_sram.u_sram.A_BIST_DIN ),
    .\u_shm1.u_sram.u_sram.A_BIST_EN (\t.u_shm1.u_sram.u_sram.A_BIST_EN ),
    .\u_shm1.u_sram.u_sram.A_BIST_MEN (\t.u_shm1.u_sram.u_sram.A_BIST_MEN ),
    .\u_shm1.u_sram.u_sram.A_BIST_REN (\t.u_shm1.u_sram.u_sram.A_BIST_REN ),
    .\u_shm1.u_sram.u_sram.A_BIST_WEN (\t.u_shm1.u_sram.u_sram.A_BIST_WEN ),
    .\u_shm1.u_sram.u_sram.A_BM (\t.u_shm1.u_sram.u_sram.A_BM ),
    .\u_shm1.u_sram.u_sram.A_CLK (\t.u_shm1.u_sram.u_sram.A_CLK ),
    .\u_shm1.u_sram.u_sram.A_DIN (\t.u_shm1.u_sram.u_sram.A_DIN ),
    .\u_shm1.u_sram.u_sram.A_DLY (\t.u_shm1.u_sram.u_sram.A_DLY ),
    .\u_shm1.u_sram.u_sram.A_MEN (\t.u_shm1.u_sram.u_sram.A_MEN ),
    .\u_shm1.u_sram.u_sram.A_REN (\t.u_shm1.u_sram.u_sram.A_REN ),
    .\u_shm1.u_sram.u_sram.A_WEN (\t.u_shm1.u_sram.u_sram.A_WEN ),
    .\uio_oe (\t.uio_oe ),
    .\uio_out (\t.uio_out ),
    .\uo_out (\t.uo_out ),
    .lemma_state(ts)
  );
  assign bad = (compare & ((\g.uio_oe  != \t.uio_oe ) | (\g.uio_out  != \t.uio_out ) | (\g.uo_out  != \t.uo_out ))) | ((\g.u_capmem.u_sram.A_ADDR  != \t.u_capmem.u_sram.A_ADDR ) | (\g.u_capmem.u_sram.A_BIST_ADDR  != \t.u_capmem.u_sram.A_BIST_ADDR ) | (\g.u_capmem.u_sram.A_BIST_BM  != \t.u_capmem.u_sram.A_BIST_BM ) | (\g.u_capmem.u_sram.A_BIST_CLK  != \t.u_capmem.u_sram.A_BIST_CLK ) | (\g.u_capmem.u_sram.A_BIST_DIN  != \t.u_capmem.u_sram.A_BIST_DIN ) | (\g.u_capmem.u_sram.A_BIST_EN  != \t.u_capmem.u_sram.A_BIST_EN ) | (\g.u_capmem.u_sram.A_BIST_MEN  != \t.u_capmem.u_sram.A_BIST_MEN ) | (\g.u_capmem.u_sram.A_BIST_REN  != \t.u_capmem.u_sram.A_BIST_REN ) | (\g.u_capmem.u_sram.A_BIST_WEN  != \t.u_capmem.u_sram.A_BIST_WEN ) | (\g.u_capmem.u_sram.A_BM  != \t.u_capmem.u_sram.A_BM ) | (\g.u_capmem.u_sram.A_CLK  != \t.u_capmem.u_sram.A_CLK ) | (\g.u_capmem.u_sram.A_DIN  != \t.u_capmem.u_sram.A_DIN ) | (\g.u_capmem.u_sram.A_DLY  != \t.u_capmem.u_sram.A_DLY ) | (\g.u_capmem.u_sram.A_MEN  != \t.u_capmem.u_sram.A_MEN ) | (\g.u_capmem.u_sram.A_REN  != \t.u_capmem.u_sram.A_REN ) | (\g.u_capmem.u_sram.A_WEN  != \t.u_capmem.u_sram.A_WEN ) | (\g.u_prog.u_sram.A_ADDR  != \t.u_prog.u_sram.A_ADDR ) | (\g.u_prog.u_sram.A_BIST_ADDR  != \t.u_prog.u_sram.A_BIST_ADDR ) | (\g.u_prog.u_sram.A_BIST_BM  != \t.u_prog.u_sram.A_BIST_BM ) | (\g.u_prog.u_sram.A_BIST_CLK  != \t.u_prog.u_sram.A_BIST_CLK ) | (\g.u_prog.u_sram.A_BIST_DIN  != \t.u_prog.u_sram.A_BIST_DIN ) | (\g.u_prog.u_sram.A_BIST_EN  != \t.u_prog.u_sram.A_BIST_EN ) | (\g.u_prog.u_sram.A_BIST_MEN  != \t.u_prog.u_sram.A_BIST_MEN ) | (\g.u_prog.u_sram.A_BIST_REN  != \t.u_prog.u_sram.A_BIST_REN ) | (\g.u_prog.u_sram.A_BIST_WEN  != \t.u_prog.u_sram.A_BIST_WEN ) | (\g.u_prog.u_sram.A_BM  != \t.u_prog.u_sram.A_BM ) | (\g.u_prog.u_sram.A_CLK  != \t.u_prog.u_sram.A_CLK ) | (\g.u_prog.u_sram.A_DIN  != \t.u_prog.u_sram.A_DIN ) | (\g.u_prog.u_sram.A_DLY  != \t.u_prog.u_sram.A_DLY ) | (\g.u_prog.u_sram.A_MEN  != \t.u_prog.u_sram.A_MEN ) | (\g.u_prog.u_sram.A_REN  != \t.u_prog.u_sram.A_REN ) | (\g.u_prog.u_sram.A_WEN  != \t.u_prog.u_sram.A_WEN ) | (\g.u_prog1.u_sram.A_ADDR  != \t.u_prog1.u_sram.A_ADDR ) | (\g.u_prog1.u_sram.A_BIST_ADDR  != \t.u_prog1.u_sram.A_BIST_ADDR ) | (\g.u_prog1.u_sram.A_BIST_BM  != \t.u_prog1.u_sram.A_BIST_BM ) | (\g.u_prog1.u_sram.A_BIST_CLK  != \t.u_prog1.u_sram.A_BIST_CLK ) | (\g.u_prog1.u_sram.A_BIST_DIN  != \t.u_prog1.u_sram.A_BIST_DIN ) | (\g.u_prog1.u_sram.A_BIST_EN  != \t.u_prog1.u_sram.A_BIST_EN ) | (\g.u_prog1.u_sram.A_BIST_MEN  != \t.u_prog1.u_sram.A_BIST_MEN ) | (\g.u_prog1.u_sram.A_BIST_REN  != \t.u_prog1.u_sram.A_BIST_REN ) | (\g.u_prog1.u_sram.A_BIST_WEN  != \t.u_prog1.u_sram.A_BIST_WEN ) | (\g.u_prog1.u_sram.A_BM  != \t.u_prog1.u_sram.A_BM ) | (\g.u_prog1.u_sram.A_CLK  != \t.u_prog1.u_sram.A_CLK ) | (\g.u_prog1.u_sram.A_DIN  != \t.u_prog1.u_sram.A_DIN ) | (\g.u_prog1.u_sram.A_DLY  != \t.u_prog1.u_sram.A_DLY ) | (\g.u_prog1.u_sram.A_MEN  != \t.u_prog1.u_sram.A_MEN ) | (\g.u_prog1.u_sram.A_REN  != \t.u_prog1.u_sram.A_REN ) | (\g.u_prog1.u_sram.A_WEN  != \t.u_prog1.u_sram.A_WEN ) | (\g.u_shm.u_sram.u_sram.A_ADDR  != \t.u_shm.u_sram.u_sram.A_ADDR ) | (\g.u_shm.u_sram.u_sram.A_BIST_ADDR  != \t.u_shm.u_sram.u_sram.A_BIST_ADDR ) | (\g.u_shm.u_sram.u_sram.A_BIST_BM  != \t.u_shm.u_sram.u_sram.A_BIST_BM ) | (\g.u_shm.u_sram.u_sram.A_BIST_CLK  != \t.u_shm.u_sram.u_sram.A_BIST_CLK ) | (\g.u_shm.u_sram.u_sram.A_BIST_DIN  != \t.u_shm.u_sram.u_sram.A_BIST_DIN ) | (\g.u_shm.u_sram.u_sram.A_BIST_EN  != \t.u_shm.u_sram.u_sram.A_BIST_EN ) | (\g.u_shm.u_sram.u_sram.A_BIST_MEN  != \t.u_shm.u_sram.u_sram.A_BIST_MEN ) | (\g.u_shm.u_sram.u_sram.A_BIST_REN  != \t.u_shm.u_sram.u_sram.A_BIST_REN ) | (\g.u_shm.u_sram.u_sram.A_BIST_WEN  != \t.u_shm.u_sram.u_sram.A_BIST_WEN ) | (\g.u_shm.u_sram.u_sram.A_BM  != \t.u_shm.u_sram.u_sram.A_BM ) | (\g.u_shm.u_sram.u_sram.A_CLK  != \t.u_shm.u_sram.u_sram.A_CLK ) | (\g.u_shm.u_sram.u_sram.A_DIN  != \t.u_shm.u_sram.u_sram.A_DIN ) | (\g.u_shm.u_sram.u_sram.A_DLY  != \t.u_shm.u_sram.u_sram.A_DLY ) | (\g.u_shm.u_sram.u_sram.A_MEN  != \t.u_shm.u_sram.u_sram.A_MEN ) | (\g.u_shm.u_sram.u_sram.A_REN  != \t.u_shm.u_sram.u_sram.A_REN ) | (\g.u_shm.u_sram.u_sram.A_WEN  != \t.u_shm.u_sram.u_sram.A_WEN ) | (\g.u_shm1.u_sram.u_sram.A_ADDR  != \t.u_shm1.u_sram.u_sram.A_ADDR ) | (\g.u_shm1.u_sram.u_sram.A_BIST_ADDR  != \t.u_shm1.u_sram.u_sram.A_BIST_ADDR ) | (\g.u_shm1.u_sram.u_sram.A_BIST_BM  != \t.u_shm1.u_sram.u_sram.A_BIST_BM ) | (\g.u_shm1.u_sram.u_sram.A_BIST_CLK  != \t.u_shm1.u_sram.u_sram.A_BIST_CLK ) | (\g.u_shm1.u_sram.u_sram.A_BIST_DIN  != \t.u_shm1.u_sram.u_sram.A_BIST_DIN ) | (\g.u_shm1.u_sram.u_sram.A_BIST_EN  != \t.u_shm1.u_sram.u_sram.A_BIST_EN ) | (\g.u_shm1.u_sram.u_sram.A_BIST_MEN  != \t.u_shm1.u_sram.u_sram.A_BIST_MEN ) | (\g.u_shm1.u_sram.u_sram.A_BIST_REN  != \t.u_shm1.u_sram.u_sram.A_BIST_REN ) | (\g.u_shm1.u_sram.u_sram.A_BIST_WEN  != \t.u_shm1.u_sram.u_sram.A_BIST_WEN ) | (\g.u_shm1.u_sram.u_sram.A_BM  != \t.u_shm1.u_sram.u_sram.A_BM ) | (\g.u_shm1.u_sram.u_sram.A_CLK  != \t.u_shm1.u_sram.u_sram.A_CLK ) | (\g.u_shm1.u_sram.u_sram.A_DIN  != \t.u_shm1.u_sram.u_sram.A_DIN ) | (\g.u_shm1.u_sram.u_sram.A_DLY  != \t.u_shm1.u_sram.u_sram.A_DLY ) | (\g.u_shm1.u_sram.u_sram.A_MEN  != \t.u_shm1.u_sram.u_sram.A_MEN ) | (\g.u_shm1.u_sram.u_sram.A_REN  != \t.u_shm1.u_sram.u_sram.A_REN ) | (\g.u_shm1.u_sram.u_sram.A_WEN  != \t.u_shm1.u_sram.u_sram.A_WEN ));
  assign cons = (!$onehot(gs[4:0])) | (!$onehot(gs[8:5])) | ((gs[13:9] != ts[4:0]));
endmodule
