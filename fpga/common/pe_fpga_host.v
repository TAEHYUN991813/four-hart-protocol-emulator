// FPGA 시험에서 호스트 역할을 하며 ROM 스크립트대로 SPI 명령을 보내고 응답을 판정하는 시퀀서
`default_nettype none

// Script word = {op[3:0], arg[11:0]}
//   0 END      count one pass and restart from word 0
//   1 CS_LOW
//   2 CS_HIGH
//   3 XFER     send arg[7:0], keep the received byte
//   4 EXPECT   count a failure unless the kept byte equals arg[7:0]
//   5 WAIT     wait arg * 256 clocks
//   6 NONZERO  count a failure if the kept byte is zero
//   7 SECTION  show arg[7:0] on the section output
//   8 HALT     count one pass and stop here until reset
//   9 JMODE    jump to arg[9:0] when the mode input equals arg[11:10]
module pe_fpga_host (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [1:0]  mode,
    output reg         sck,
    output reg         cs_n,
    output reg         mosi,
    input  wire        miso,
    output reg  [31:0] pass_count,
    output reg  [31:0] fail_count,
    output reg  [7:0]  section,
    output reg  [7:0]  last_rx,
    output reg  [7:0]  fail_section,
    output reg  [7:0]  fail_got,
    output reg  [7:0]  fail_want
);

  localparam SPI_HALF = 5'd7;

  localparam S_FETCH = 3'd0, S_BIT_LOW = 3'd1, S_BIT_HIGH = 3'd2, S_CS = 3'd3, S_WAIT = 3'd4;

  (* rom_style = "block" *) reg [15:0] rom [0:8191];
  initial $readmemh("host_script.hex", rom);

  reg [15:0] word;
  reg [12:0] pc;
  reg [2:0]  state;
  reg        word_valid;
  reg        halted;
  reg [4:0]  div;
  reg [2:0]  bitn;
  reg [7:0]  tx, rx;
  reg [19:0] wait_cnt;

  always @(posedge clk) word <= rom[pc];

  wire [3:0]  op  = word[15:12];
  wire [11:0] arg = word[11:0];

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sck          <= 1'b0;
      cs_n         <= 1'b1;
      mosi         <= 1'b0;
      pass_count   <= 32'd0;
      fail_count   <= 32'd0;
      section      <= 8'd0;
      last_rx      <= 8'd0;
      fail_section <= 8'd0;
      fail_got     <= 8'd0;
      fail_want    <= 8'd0;
      pc           <= 13'd0;
      state        <= S_FETCH;
      word_valid   <= 1'b0;
      halted       <= 1'b0;
      div          <= 5'd0;
      bitn         <= 3'd0;
      tx           <= 8'd0;
      rx           <= 8'd0;
      wait_cnt     <= 20'd0;
    end else begin
      case (state)
        S_FETCH: begin
          word_valid <= !word_valid;
          if (word_valid) begin
            word_valid <= 1'b0;
            pc         <= pc + 13'd1;
            case (op)
              4'd0: begin
                pass_count <= pass_count + 32'd1;
                pc         <= 13'd0;
              end
              4'd1: begin
                cs_n  <= 1'b0;
                div   <= 5'd0;
                state <= S_CS;
              end
              4'd2: begin
                cs_n  <= 1'b1;
                div   <= 5'd0;
                state <= S_CS;
              end
              4'd3: begin
                tx    <= {arg[6:0], 1'b0};
                mosi  <= arg[7];
                bitn  <= 3'd7;
                div   <= 5'd0;
                state <= S_BIT_LOW;
              end
              4'd4: begin
                if (last_rx != arg[7:0]) begin
                  fail_count   <= fail_count + 32'd1;
                  fail_section <= section;
                  fail_got     <= last_rx;
                  fail_want    <= arg[7:0];
                end
              end
              4'd5: begin
                wait_cnt <= {arg, 8'd0};
                state    <= S_WAIT;
              end
              4'd6: begin
                if (last_rx == 8'd0) begin
                  fail_count   <= fail_count + 32'd1;
                  fail_section <= section;
                  fail_got     <= 8'd0;
                  fail_want    <= 8'd0;
                end
              end
              4'd7: section <= arg[7:0];
              4'd8: begin
                if (!halted) pass_count <= pass_count + 32'd1;
                halted <= 1'b1;
                pc     <= pc;
              end
              4'd9: if (mode == arg[11:10]) pc <= {3'd0, arg[9:0]};
              default: ;
            endcase
          end
        end

        S_CS: begin
          div <= div + 5'd1;
          if (div == SPI_HALF) state <= S_FETCH;
        end

        S_BIT_LOW: begin
          div <= div + 5'd1;
          if (div == SPI_HALF) begin
            div   <= 5'd0;
            sck   <= 1'b1;
            rx    <= {rx[6:0], miso};
            state <= S_BIT_HIGH;
          end
        end

        S_BIT_HIGH: begin
          div <= div + 5'd1;
          if (div == SPI_HALF) begin
            div <= 5'd0;
            sck <= 1'b0;
            if (bitn == 3'd0) begin
              last_rx <= rx;
              state   <= S_FETCH;
            end else begin
              bitn  <= bitn - 3'd1;
              mosi  <= tx[7];
              tx    <= {tx[6:0], 1'b0};
              state <= S_BIT_LOW;
            end
          end
        end

        S_WAIT: begin
          wait_cnt <= wait_cnt - 20'd1;
          if (wait_cnt == 20'd0) state <= S_FETCH;
        end

        default: state <= S_FETCH;
      endcase
    end
  end

endmodule
