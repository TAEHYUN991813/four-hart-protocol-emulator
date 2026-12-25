module top(
  input wire [0:0] \clk ,
  input wire [0:0] \ena ,
  input wire [0:0] \rst_n ,
  input wire [7:0] \ui_in ,
  input wire [7:0] \uio_in ,
  output wire bad, output wire cons);
  reg [2:0] steps = 3'd0;
  always @($global_clock) if (steps != 3'd7) steps <= steps + 3'd1;
  reg clk_r = 1'b0;
  always @($global_clock) clk_r <= ~clk_r;
  wire in_reset = (steps < 3'd3);
  wire compare = (steps > 3'd3);
  wire [4:0] gs; wire [4:0] ts;
  wire [7:0] \g.uio_oe , \t.uio_oe ;
  wire [7:0] \g.uio_out , \t.uio_out ;
  wire [7:0] \g.uo_out , \t.uo_out ;
  gold u_gold (
    .\clk (clk_r),
    .\ena (\ena ),
    .\rst_n ((\rst_n & ~in_reset)),
    .\ui_in (\ui_in ),
    .\uio_in (\uio_in ),
    .\uio_oe (\g.uio_oe ),
    .\uio_out (\g.uio_out ),
    .\uo_out (\g.uo_out ),
    .lemma_state(gs)
  );
  gate u_gate (
    .\clk (clk_r),
    .\ena (\ena ),
    .\rst_n ((\rst_n & ~in_reset)),
    .\ui_in (\ui_in ),
    .\uio_in (\uio_in ),
    .\uio_oe (\t.uio_oe ),
    .\uio_out (\t.uio_out ),
    .\uo_out (\t.uo_out ),
    .lemma_state(ts)
  );
  assign bad = compare & ((\g.uio_oe  != \t.uio_oe ) | (\g.uio_out  != \t.uio_out ) | (\g.uo_out  != \t.uo_out ));
  assign cons = (gs != ts);
endmodule
