// 칩 맞은편 보드에서 UART 에코, SPI 슬레이브, I2C 슬레이브 역할을 하는 시험 상대 회로
`default_nettype none

// All inputs are oversampled by clk. Lines:
//   P0 chip TX, P1 chip RX, P2 SCK, P3 MOSI, P4 MISO, P5 CS_N, P6 SCL, P7 SDA
module pe_peer #(
    parameter UART_DIV = 400,
    parameter [6:0] I2C_ADDR = 7'h42
) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] pins_i,
    output wire [7:0] pins_o,
    output wire [7:0] pins_oe,
    output reg  [15:0] uart_count,
    output reg  [15:0] spi_count,
    output reg  [15:0] i2c_count,
    output wire [3:0] i2c_state
);

  reg [7:0] s1, s2, s3;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      s1 <= 8'hFF;
      s2 <= 8'hFF;
      s3 <= 8'hFF;
    end else begin
      s1 <= pins_i;
      s2 <= s1;
      s3 <= s2;
    end
  end

  // UART: every received byte comes back plus one.
  reg  [15:0] urx_div, utx_div;
  reg  [3:0]  urx_bit, utx_bit;
  reg  [7:0]  urx_sr;
  reg  [9:0]  utx_sr;
  reg         urx_busy, utx_busy, utx_line;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      urx_div    <= 16'd0;
      utx_div    <= 16'd0;
      urx_bit    <= 4'd0;
      utx_bit    <= 4'd0;
      urx_sr     <= 8'd0;
      utx_sr     <= 10'h3FF;
      urx_busy   <= 1'b0;
      utx_busy   <= 1'b0;
      utx_line   <= 1'b1;
      uart_count <= 16'd0;
    end else begin
      if (!urx_busy) begin
        if (!s2[0]) begin
          urx_busy <= 1'b1;
          urx_bit  <= 4'd0;
          urx_div  <= UART_DIV + UART_DIV / 2;
        end
      end else if (urx_div != 16'd0) begin
        urx_div <= urx_div - 16'd1;
      end else if (urx_bit == 4'd8) begin
        urx_busy <= 1'b0;
        if (s2[0]) begin
          utx_sr     <= {1'b1, urx_sr + 8'd1, 1'b0};
          utx_busy   <= 1'b1;
          utx_bit    <= 4'd0;
          utx_div    <= 16'd0;
          uart_count <= uart_count + 16'd1;
        end
      end else begin
        urx_sr  <= {s2[0], urx_sr[7:1]};
        urx_bit <= urx_bit + 4'd1;
        urx_div <= UART_DIV - 1;
      end

      if (utx_busy) begin
        if (utx_div != 16'd0) begin
          utx_div <= utx_div - 16'd1;
        end else begin
          utx_line <= utx_sr[0];
          utx_sr   <= {1'b1, utx_sr[9:1]};
          utx_div  <= UART_DIV - 1;
          utx_bit  <= utx_bit + 4'd1;
          if (utx_bit == 4'd10) utx_busy <= 1'b0;
        end
      end
    end
  end

  // SPI mode 0 slave: answers the inverse of the previous byte, 0xA5 for the first one.
  reg [7:0] spi_tx, spi_rx, spi_next;
  reg [2:0] spi_bit;
  wire spi_sel  = !s2[5];
  wire spi_rise = s2[2] && !s3[2];
  wire spi_fall = !s2[2] && s3[2];
  wire spi_cs_fall = !s2[5] && s3[5];

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      spi_tx    <= 8'hA5;
      spi_rx    <= 8'd0;
      spi_next  <= 8'hA5;
      spi_bit   <= 3'd0;
      spi_count <= 16'd0;
    end else if (spi_cs_fall) begin
      spi_tx   <= 8'hA5;
      spi_next <= 8'hA5;
      spi_bit  <= 3'd0;
    end else if (spi_sel) begin
      if (spi_rise) begin
        spi_rx  <= {spi_rx[6:0], s2[3]};
        spi_bit <= spi_bit + 3'd1;
        if (spi_bit == 3'd7) begin
          spi_next  <= ~{spi_rx[6:0], s2[3]};
          spi_count <= spi_count + 16'd1;
        end
      end
      if (spi_fall) begin
        if (spi_bit == 3'd0) spi_tx <= spi_next;
        else spi_tx <= {spi_tx[6:0], 1'b0};
      end
    end
  end

  // I2C slave with a two byte memory.
  localparam I_IDLE = 4'd0, I_ADDR = 4'd1, I_ADDR_ACK = 4'd2, I_WRITE = 4'd3, I_WRITE_ACK = 4'd4,
             I_READ = 4'd5, I_READ_ACK = 4'd6, I_SKIP = 4'd7;

  reg [3:0] ist;
  reg [2:0] ibit;
  reg [3:0] icnt;
  reg [7:0] isr;
  reg       idx, rw, sda_low;
  reg [7:0] mem0, mem1;

  wire scl      = s2[6];
  wire sda      = s2[7];
  wire scl_rise = s2[6] && !s3[6];
  wire scl_fall = !s2[6] && s3[6];
  wire start    = scl && s3[7] && !s2[7];
  wire stop     = scl && !s3[7] && s2[7];

  assign i2c_state = ist;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ist       <= I_IDLE;
      ibit      <= 3'd0;
      icnt      <= 4'd0;
      isr       <= 8'd0;
      idx       <= 1'b0;
      rw        <= 1'b0;
      sda_low   <= 1'b0;
      mem0      <= 8'd0;
      mem1      <= 8'd0;
      i2c_count <= 16'd0;
    end else if (start) begin
      ist     <= I_ADDR;
      icnt    <= 4'd0;
      idx     <= 1'b0;
      sda_low <= 1'b0;
    end else if (stop) begin
      ist     <= I_IDLE;
      sda_low <= 1'b0;
    end else begin
      case (ist)
        I_ADDR, I_WRITE: begin
          if (scl_rise) begin
            isr  <= {isr[6:0], sda};
            icnt <= icnt + 4'd1;
          end
          if (scl_fall && icnt == 4'd8) begin
            if (ist == I_ADDR) begin
              if (isr[7:1] == I2C_ADDR) begin
                sda_low <= 1'b1;
                rw      <= isr[0];
                ist     <= I_ADDR_ACK;
              end else begin
                ist <= I_SKIP;
              end
            end else begin
              if (idx) mem1 <= isr;
              else mem0 <= isr;
              idx       <= !idx;
              i2c_count <= i2c_count + 16'd1;
              sda_low   <= 1'b1;
              ist       <= I_WRITE_ACK;
            end
          end
        end

        I_ADDR_ACK: begin
          if (scl_fall) begin
            ibit <= 3'd7;
            if (rw) begin
              isr     <= {mem0[6:0], 1'b0};
              sda_low <= !mem0[7];
              idx     <= 1'b1;
              ist     <= I_READ;
            end else begin
              sda_low <= 1'b0;
              icnt    <= 4'd0;
              ist     <= I_WRITE;
            end
          end
        end

        I_WRITE_ACK: begin
          if (scl_fall) begin
            sda_low <= 1'b0;
            icnt    <= 4'd0;
            ist     <= I_WRITE;
          end
        end

        I_READ: begin
          if (scl_fall) begin
            if (ibit == 3'd0) begin
              sda_low <= 1'b0;
              ist     <= I_READ_ACK;
            end else begin
              ibit    <= ibit - 3'd1;
              sda_low <= !isr[7];
              isr     <= {isr[6:0], 1'b0};
            end
          end
        end

        I_READ_ACK: begin
          if (scl_rise) rw <= sda;  // rw reused: 1 = master NACK
          if (scl_fall) begin
            if (rw) begin
              ist <= I_SKIP;
            end else begin
              ibit    <= 3'd7;
              isr     <= {mem1[6:0], 1'b0};
              sda_low <= !mem1[7];
              i2c_count <= i2c_count + 16'd1;
              ist     <= I_READ;
            end
          end
        end

        default: ;
      endcase
    end
  end

  assign pins_o  = {7'd0, 1'b0} | (spi_tx[7] ? 8'h10 : 8'h00) | (utx_line ? 8'h02 : 8'h00);
  assign pins_oe = {sda_low, 1'b0, 1'b0, spi_sel, 3'b000, 1'b0} | 8'h02;

endmodule

`default_nettype wire
