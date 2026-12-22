// 범용 line unit 의 수신 엔진: 반 clock 표본, 세 가지 clock recovery, line code 역표, destuff, 구분자 탐색, 끝 조건, 바이트 조립과 frame buffer 쓰기, CRC 검사, 판정을 설정으로 묶는 장치
`default_nettype none

// Receive engine of pe_line (design LINE_UNIT_DESIGN_20261124, 4.6, 4.10). No protocol name or
// constant: every value comes from the settings or, for the end-of-frame decision rows, from
// the frame buffer (design change (A) of 2026-11-24: frame-level settings live in the buffer).
//
// Samples: two inputs sampled at both clock edges (two synchronizer flip-flops each), so each
// clock gives two samples, half a clock apart; s_two = 1 uses two inputs as one 2-bit symbol.
// Recovery (s_rcm):
//   0 phase realign: a phase ph advances by s_step per half clock modulo s_mod; a change of
//     the edge input sets ph = s_ph0; a sample whose phase is in [s_wlo, s_whi) decides a bit
//   1 interval: half clocks since the last counted edge; an edge at least s_ivmin and at most
//     s_ivmax after it is a counted edge and decides a bit (later than s_ivmax: resync);
//     an edge closer than s_ivgl is ignored (glitch)
//   2 strobe: a bit at every change of in0 ^ in1 (two-wire data/strobe), or (s_sync) every
//     s_ph0 + 1 clocks after the start delimiter
// Decode: table rtab, 16 entries of 3 bits {special, valid, bit} addressed by
// {sample (2), previous sample (2)}.
// Delimiter: at least s_hualt alternating bits, then the last s_hulen bits equal s_hupat.
// End: s_enlow samples with both inputs low, or s_enq half clocks without a counted edge, or
// s_enh decisions with the qualifier (in1) low; whichever is on.
// Bytes: LSB first (s_msb: MSB first), two bytes per word written at the odd byte, a last odd
// byte flushed with a zero low byte; at most s_rxmax bytes stored, len counts to 2047.
module pe_line_rx (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,
    input  wire        arm,
    output reg         own,
    output reg         done,
    output reg         ok,
    output reg  [10:0] len,
    // pins
    input  wire [1:0]  pin,
    // settings
    input  wire [1:0]  s_rcm,
    input  wire        s_sync,
    input  wire        s_two,
    input  wire [4:0]  s_ph0,
    input  wire [4:0]  s_step,
    input  wire [4:0]  s_mod,
    input  wire [4:0]  s_wlo,
    input  wire [4:0]  s_whi,
    input  wire [4:0]  s_ivmin,
    input  wire [4:0]  s_ivmax,
    input  wire [2:0]  s_ivgl,
    input  wire [47:0] s_rtab,
    input  wire [1:0]  s_strule,
    input  wire [3:0]  s_stn,
    input  wire [6:0]  s_hualt,
    input  wire [11:0] s_hupat,
    input  wire [3:0]  s_hulen,
    input  wire [5:0]  s_enlow,
    input  wire [5:0]  s_enq,
    input  wire [1:0]  s_enh,
    input  wire        s_msb,
    input  wire [6:0]  s_rxmax,
    input  wire [5:0]  s_rsn,
    input  wire [7:0]  s_skval,
    input  wire        s_skon,
    input  wire [1:0]  s_ckskip,
    input  wire [2:0]  s_fln,
    input  wire        s_flon,
    input  wire [47:0] mac,
    // frame buffer
    output reg         we,
    output reg  [5:0]  waddr,
    output reg  [15:0] wdata,
    input  wire        wbusy,
    // decision rows read from the buffer at the end (word dec_addr)
    output reg  [5:0]  dec_addr,
    input  wire [15:0] dec_word,
    // crc engine
    output wire        crc_start,
    output wire        crc_step,
    output wire        crc_bit,
    input  wire        crc_ok
);

  // ---------------- samples ----------------
  reg [1:0] ra_m, ra_s, rb_m, rb_s, pv;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin ra_m <= 2'd0; ra_s <= 2'd0; end else begin ra_m <= pin; ra_s <= ra_m; end
  always @(negedge clk or negedge rst_n)
    if (!rst_n) begin rb_m <= 2'd0; rb_s <= 2'd0; end else begin rb_m <= pin; rb_s <= rb_m; end

  // ---------------- state ----------------
  localparam [1:0] IDLE = 2'd0, HUNT = 2'd1, DATA = 2'd2, DEC = 2'd3;
  reg  [1:0]  st;
  reg  [4:0]  ph;
  reg  [5:0]  since;
  reg  [6:0]  alt;
  reg  [11:0] hist;
  reg  [7:0]  sr;
  reg  [2:0]  bitn;
  reg  [3:0]  run;
  reg  [5:0]  lowc, quiet, rsc;
  reg  [1:0]  hyst;
  reg         lastbit;
  reg  [7:0]  first;
  reg         flt_ok;
  reg  [2:0]  dstep;

  // two half-clock samples of this clock, earlier first
  wire [1:0] s0 = rb_s, s1 = ra_s;
  wire       ch0 = s0[0] != pv[0];
  wire       ch1 = s1[0] != s0[0];
  wire [4:0] ph_a = ch0 ? s_ph0 : (ph + s_step >= s_mod ? ph + s_step - s_mod : ph + s_step);
  wire [4:0] ph_b = ch1 ? s_ph0 : (ph_a + s_step >= s_mod ? ph_a + s_step - s_mod : ph_a + s_step);
  wire       d_a = s_rcm == 2'd0 && ph_a >= s_wlo && ph_a < s_whi;
  wire       d_b = s_rcm == 2'd0 && ph_b >= s_wlo && ph_b < s_whi;
  wire       iv_a = s_rcm == 2'd1 && ch0 && since + 6'd1 >= {1'b0, s_ivmin} && since + 6'd1 <= {1'b0, s_ivmax};
  wire       iv_b = s_rcm == 2'd1 && ch1 && since + 6'd2 >= {1'b0, s_ivmin} && since + 6'd2 <= {1'b0, s_ivmax};
  wire       gl   = s_rcm == 2'd1 && (ch0 || ch1) && since < {3'd0, s_ivgl};
  wire       ds_a = s_rcm == 2'd2 && !s_sync && (^s0) != (^pv);
  wire       dec_a = d_a || iv_a || ds_a;
  wire       dec_b = d_b || iv_b;
  wire [3:0] ta_a = {s0, pv};
  wire [3:0] ta_b = {s1, s0};
  wire [2:0] code_a = s_rtab[3*ta_a +: 3];
  wire [2:0] code_b = s_rtab[3*ta_b +: 3];
  wire       dv  = dec_b ? code_b[1] : code_a[1];
  wire       db  = s_rcm == 2'd2 ? s0[0] : (dec_b ? code_b[0] : code_a[0]);
  wire       dsp = dec_b ? code_b[2] : code_a[2];
  wire       dec = (dec_a || dec_b) && dv;
  // stuffing
  wire       same = s_strule == 2'd0 ? (db == lastbit) : s_strule == 2'd1 ? db : !db;
  wire       stuffed = s_strule != 2'd3 && run == s_stn;
  // byte end
  wire       byte_end = dec && !stuffed && bitn == 3'd7;
  wire [7:0] byte_n = s_msb ? {sr[6:0], db} : {db, sr[7:1]};
  wire [10:0] len_n = len == 11'd2047 ? len : len + 11'd1;
  wire       ended = (s_enlow != 6'd0 && lowc == s_enlow) || (s_enq != 6'd0 && quiet == s_enq) ||
                     (s_enh != 2'd0 && hyst == s_enh);
  wire       hunt_hit = alt >= s_hualt && ((hist ^ s_hupat) & ~(12'hFFF << s_hulen)) == 12'd0;

  assign crc_start = st == HUNT && hunt_hit && dec;
  assign crc_step  = st == DATA && dec && !stuffed && len >= {9'd0, s_ckskip};
  assign crc_bit   = db;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      st <= IDLE; own <= 1'b0; done <= 1'b0; ok <= 1'b0; len <= 11'd0; pv <= 2'd0; ph <= 5'd0;
      since <= 6'd0; alt <= 7'd0; hist <= 12'd0; sr <= 8'd0; bitn <= 3'd0; run <= 4'd0;
      lowc <= 6'd0; quiet <= 6'd0; rsc <= 6'd0; hyst <= 2'd0; lastbit <= 1'b0; first <= 8'd0;
      flt_ok <= 1'b1; we <= 1'b0; waddr <= 6'd0; wdata <= 16'd0; dec_addr <= 6'd0; dstep <= 3'd0;
    end else if (clear) begin
      st <= IDLE; own <= 1'b0; done <= 1'b0; ok <= 1'b0; len <= 11'd0; we <= 1'b0;
    end else begin
      pv    <= s1;
      ph    <= ph_b;
      since <= (ch0 || ch1) && !gl ? 6'd0 : (since == 6'd63 ? since : since + 6'd2);
      if (!wbusy) we <= 1'b0;
      case (st)
        IDLE: if (arm) begin st <= HUNT; own <= 1'b1; done <= 1'b0; ok <= 1'b0; len <= 11'd0;
                              alt <= 7'd0; rsc <= 6'd0; end
        HUNT: begin
          if (dec) begin
            hist <= {hist[10:0], db};
            alt  <= (db != lastbit) ? (alt == 7'd127 ? alt : alt + 7'd1) : 7'd0;
            lastbit <= db;
            rsc  <= dsp ? rsc + 6'd1 : 6'd0;
            if (hunt_hit) begin st <= DATA; bitn <= 3'd0; run <= 4'd0; flt_ok <= 1'b1; end
            if (s_rsn != 6'd0 && dsp && rsc + 6'd1 == s_rsn) begin st <= IDLE; own <= 1'b0; done <= 1'b1; end
          end
        end
        DATA: begin
          lowc  <= s0 == 2'b00 && s1 == 2'b00 ? lowc + 6'd1 : 6'd0;
          quiet <= dec ? 6'd0 : quiet + 6'd1;
          hyst  <= (dec && !s1[1]) ? hyst + 2'd1 : (dec ? 2'd0 : hyst);
          if (dec) begin
            lastbit <= db;
            run <= same ? run + 4'd1 : 4'd0;
            if (!stuffed) begin
              sr <= byte_n; bitn <= bitn + 3'd1;
              if (byte_end) begin
                len <= len_n;
                if (len == 11'd0) first <= byte_n;
                if (s_flon && len < {8'd0, s_fln})
                  flt_ok <= flt_ok && (byte_n == mac[8*len[2:0] +: 8] || byte_n == 8'hFF);
                if (len < {4'd0, s_rxmax}) begin
                  if (len[0]) begin we <= 1'b1; waddr <= len[6:1]; wdata <= {wdata[15:8], byte_n}; end
                  else wdata <= {byte_n, 8'd0};
                end
              end
            end
          end
          if (ended) begin st <= DEC; dstep <= 3'd0; dec_addr <= 6'd60;
            if (len[0] && len <= {4'd0, s_rxmax}) begin we <= 1'b1; waddr <= len[6:1]; end end
        end
        DEC: begin
          // decision rows: {mask/value of the first byte, minimum length, equal, crc on}
          dstep <= dstep + 3'd1; dec_addr <= dec_addr + 6'd1;
          if (dstep != 3'd0 && ((first & dec_word[15:8]) == dec_word[7:0])) begin
            ok <= flt_ok && (!dec_word[0] || crc_ok);
          end
          if (dstep == 3'd3) begin
            if (s_skon && first == s_skval && ok) begin st <= HUNT; alt <= 7'd0; end
            else begin st <= IDLE; own <= 1'b0; done <= 1'b1; end
          end
        end
      endcase
    end
  end

endmodule
