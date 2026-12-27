// 코어 단자와 설명서의 낱말 사이의 연결: 칩 맨 위(project.v)에 있는 연결식을 그대로 옮긴 것
//
// The manual speaks of bytes of the 1 KB shared SRAM and of delay line registers; the core gives an address with a
// page and a select. The few gates between the two stand in src/project.v. They are copied here (the copy is checked
// against project.v itself by run_glue.sh).

  // project.v 225 to 231 (core 0) and 571 to 573 (core 1, where nothing is dropped: fb_locked = 0)
  wire        dm_ram   = (dm_addr[7:5] == 3'd0) || (dm_addr >= 8'hA0);
  wire        dm_fb    = dm_x ? dm_page[1] : !dm_ram;
  wire [7:0]  fb_off   = dm_addr - 8'h20;
  assign      dm_skip  = dm_we && dm_fb && fb_locked;
  wire [9:0]  mem_byte = dm_x ? {dm_page, dm_addr} : dm_ram ? {3'b000, dm_addr[6:0]} : {2'b10, fb_off};
  // project.v 232, pe_shm.v 170 to 177: the SRAM is asked; it grants the edge unless somebody else has it
  wire        mem_ask   = dm_req && !dm_skip;
  assign      dm_gnt    = mem_ask && !mem_refused;
  wire        mem_steal = mem_ask && !dm_gnt;

  // pe_dly.v 189 to 192 and project.v 268 to 275
  wire        dly_per   = dly_rcal && !dly_sel[2] && dly_sel[1:0] != 2'd0;
  assign      dly_rdata = dly_per ? (!dly_sel[1] ? pel_period[7:0] :
                                     !dly_sel[0] ? pel_period[15:8] : {1'b0, pel_period[22:16]}) :
                          dly_rcal ? dly_cal : dly_regs[8*dly_sel +: 8];
