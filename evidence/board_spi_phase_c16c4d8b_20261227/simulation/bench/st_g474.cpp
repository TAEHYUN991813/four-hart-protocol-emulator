// G474 호스트 프로그램(g474/main_phase.c)을 PC 용으로 그대로 컴파일해, 레지스터 모형(RCC, GPIO, LPUART1, SPI1, DMA1)과 시뮬레이션 칩에 붙여 돌리는 시험대
// Copy of selftune_director_20261226/sim/st_g474.cpp; new: the clock phase comes from bit CPHA of SPI1_CR1 and has to be the one of the command.
// The source of the host program is the one that would be flashed; only REG() is replaced (build_sim.sh host): every register access calls mock_reg().
// The model checks what the program sets: clock tree, wait states, baud rate, pins, SPI and DMA settings (numbers from RM0440 and DS12288), and prints
// HOST_ERROR when something does not fit. It was written by the author of the program, so it finds slips, not a common misunderstanding.
// Not modelled: the FIFO and the DMA inside the microcontroller (that bytes follow each other without a pause is assumed here and measured on the
// board), and the time that the serial port takes.
// usage: st_g474 fw=<hex words> "cmds=speed 72 5 1;search;pairs 300 7;record" log=<file> [mf= mr= early=] [tag=]
#define main st_main
#include "st_main.cpp"
#undef main
#include <cstdarg>
#include <csetjmp>
#include <unordered_map>
extern "C" int fw_main(void);

enum : uint32_t { RCC = 0x40021000, FLASH = 0x40022000, GPIOA = 0x48000000, GPIOB = 0x48000400, SPI1 = 0x40013000, DMA1 = 0x40020000, MUX = 0x40020800, LPU = 0x40008000,
                  DEMCR_ = 0xE000EDFC, DWT_C = 0xE0001000, DWT_N = 0xE0001004 };
static std::unordered_map<uint32_t, uint32_t> mem;
static double t_ps = 0, cyc = 0, t_switch = -1; static uint32_t last_reg = 0, odr = 0; static int errors = 0, idle_reads = 0, transfers = 0;
static std::string rxq, txline, cmds_left, current; static FILE* logf_; static jmp_buf finished; static bool pll_was_on = false, ready_seen = false; static uint32_t want_phase = 0; static uint32_t pllcfgr_on = 0;

static void err(const char* fmt, ...) { ++errors; if (errors > 20) return; va_list v; va_start(v, fmt); printf("HOST_ERROR "); vprintf(fmt, v); printf(" (command '%s')\n", current.c_str()); va_end(v); }
static double sysclk() {                                                      // MHz
  uint32_t c = mem[RCC + 8], p = mem[RCC + 0xC]; int sws = c >> 2 & 3;
  if (sws == 1) return 16; if (sws != 3) { err("system clock source %d", sws); return 16; }
  return 24.0 / ((p >> 4 & 15) + 1) * (p >> 8 & 127) / (2 * ((p >> 25 & 3) + 1));
}
static double hclk() { static const int dv[8] = {2, 4, 8, 16, 64, 128, 256, 512}; int h = mem[RCC + 8] >> 4 & 15; return h & 8 ? sysclk() / dv[h & 7] : sysclk(); }
static void check_flash() { double f = hclk(); int need = f <= 30 ? 0 : f <= 60 ? 1 : f <= 90 ? 2 : f <= 120 ? 3 : 4, have = mem[FLASH] & 15; if (f > 150) err("%.0f MHz is above range 1 normal", f); if (have < need) err("%d wait states at %.0f MHz, %d needed", have, f, need); }
static void line(int p, int v) { static int was[4] = {-1, -1, -1, -1}; if (was[p] == v) return; was[p] = v; run_to(llrint(t_ps)); drive(p, v); }
static void pins() {                                                          // lines that nobody drives are high: the FPGA has pull-ups there
  uint32_t mo = mem[GPIOA], af = mem[GPIOA + 0x20]; bool spe = mem[SPI1] >> 6 & 1; auto m = [&](int k) { return mo >> 2 * k & 3; }; auto f = [&](int k) { return af >> 4 * k & 15; };
  line(CS, m(4) == 1 ? odr >> 4 & 1 : 1); line(SCK, m(5) == 2 && f(5) == 5 && spe ? 0 : 1); line(MOSI, m(7) == 2 && f(7) == 5 && spe ? 0 : 1);
}
static void baud() { if (!(mem[LPU] & 1)) return; double b = 256e6 * hclk() / mem[LPU + 0xC]; if (std::fabs(b / 115200 - 1) > 0.002) err("baud rate %.0f", b); if ((mem[LPU] & 12) != 12) err("LPUART without TE or RE"); if (!(mem[RCC + 0x5C] & 1)) err("LPUART without its clock");
  if ((mem[GPIOA] >> 4 & 15) != 10 || (mem[GPIOA + 0x20] >> 8 & 255) != 0xCC) err("PA2, PA3 are not AF12"); }
static void transfer_() {
  uint32_t c1 = mem[DMA1 + 8], c2 = mem[DMA1 + 0x1C], n = mem[DMA1 + 0xC], s1 = mem[SPI1], s2 = mem[SPI1 + 4], mo = mem[GPIOA], af = mem[GPIOA + 0x20]; ++transfers;
  if ((c1 & 0x7FFF & ~0x3000u) != 0x81) err("DMA channel 1 set to %08x", c1); if ((c2 & 0x7FFF & ~0x3000u) != 0x91) err("DMA channel 2 set to %08x", c2);
  if (n == 0 || n > 5 || mem[DMA1 + 0x20] != n) err("DMA lengths %u %u", n, mem[DMA1 + 0x20]); if (mem[DMA1 + 0x10] != SPI1 + 0xC || mem[DMA1 + 0x24] != SPI1 + 0xC) err("DMA peripheral address");
  if (mem[MUX] != 10 || mem[MUX + 4] != 11) err("DMAMUX %u %u", mem[MUX], mem[MUX + 4]); if ((mem[RCC + 0x48] & 5) != 5 || !(mem[RCC + 0x60] >> 12 & 1)) err("clock of DMA1, DMAMUX1 or SPI1 is off");
  if ((s1 & ~0x38u) != (0x344 | want_phase)) err("SPI1_CR1 %08x, phase %u wanted", s1, want_phase); if (s2 != 0x1703) err("SPI1_CR2 %08x", s2);      // SSM SSI SPE MSTR, clock idle low, CPHA, MSB first | 8 bit, FRXTH, both DMA
  PHASE = s1 & 1;
  if ((mo >> 8 & 255) != 0xA9 || (af >> 20 & 0xFFF) != 0x555) err("pins MODER %08x AFRL %08x", mo, af);
  double f = hclk(); int bit = 2 << (s1 >> 3 & 7); Tps = bit * 1e6 / f; run_to(llrint(t_ps)); LEAD = 200000; TRAIL = 20000; i64 t0 = now_ps;     // the start takes 0.2 us (assumed)
  std::vector<int> d; const uint8_t* src = (const uint8_t*)(uintptr_t)mem[DMA1 + 0x28]; uint8_t* dst = (uint8_t*)(uintptr_t)mem[DMA1 + 0x14]; for (uint32_t i = 0; i < n; ++i) d.push_back(src[i]);
  auto r = xfer(d, false); for (uint32_t i = 0; i < n; ++i) dst[i] = r[i];
  t_ps = now_ps; cyc += (now_ps - t0) * f / 1e6; mem[DMA1] |= 0x33; mem[DMA1 + 0xC] = mem[DMA1 + 0x20] = 0;
}
static void next_command() { size_t e = cmds_left.find(';'); current = cmds_left.substr(0, e); cmds_left = e == std::string::npos ? "" : cmds_left.substr(e + 1); if (current.rfind("speed", 0) == 0) { unsigned a, b, c = 0; sscanf(current.c_str(), "speed %u %u %u", &a, &b, &c); want_phase = c; } if (!current.empty()) { fprintf(logf_, "# send %s\n", current.c_str()); rxq = current + "\n"; } }
static void tx(char c) {                                                      // the PC side, as board/tune_pc.py
  if (c == '\r') return; if (c != '\n') { txline += c; return; }
  std::string l = txline; txline.clear(); if (l.empty()) return;
  if (l.rfind("TUNE READY", 0) == 0) { ready_seen = true; uint32_t a = mem[GPIOA], b = mem[GPIOB]; bool ok = (a >> 26 & 15) == 10; for (int k : {4, 5, 6, 7, 8, 9, 10, 15}) ok &= (a >> 2 * k & 3) == 3; for (int k : {3, 5, 13}) ok &= (b >> 2 * k & 3) == 3;
    if (!ok) err("pins at the start %08x %08x", a, b); next_command(); return; }
  fprintf(logf_, "%s\n", l.c_str()); if (l.rfind("TUNE ERR", 0) == 0) { err("answer '%s'", l.c_str()); longjmp(finished, 1); }
  if (l == "TUNE OK " + current) { if (cmds_left.empty()) longjmp(finished, 1); next_command(); }
}
static void settle() {                                                        // what the last access has done
  uint32_t a = last_reg; last_reg = 0; if (!a) return; uint32_t v = mem[a];
  switch (a) {
    case RCC: { bool on = v >> 24 & 1; uint32_t p = mem[RCC + 0xC];
      if (on && !pll_was_on) { double in = 24.0 / ((p >> 4 & 15) + 1), vco = in * (p >> 8 & 127); if ((p & 3) != 3 || !(v >> 16 & 1) || !(p >> 24 & 1)) err("PLL source or output, PLLCFGR %08x", p); if (in < 2.66 || in > 16 || vco < 96 || vco > 344) err("PLL %.2f MHz in, VCO %.0f MHz", in, vco); pllcfgr_on = p; }
      if (!on && pll_was_on && (mem[RCC + 8] >> 2 & 3) == 3) err("PLL switched off while it is the system clock");
      pll_was_on = on; mem[a] = (v & ~((1u << 10) | (1u << 17) | (1u << 25))) | (v >> 8 & 1) << 10 | (v >> 16 & 1) << 17 | (uint32_t)on << 25; break; }
    case RCC + 0xC: if (pll_was_on && v != pllcfgr_on) err("PLLCFGR changed while the PLL is on"); break;
    case RCC + 8: { static double was = 16; static int hp = 0; if ((v & 3) == 3 && !pll_was_on) err("switch to a PLL that is off"); mem[a] = (v & ~12u) | (v & 3) << 2; double s = sysclk(); int h = v >> 4 & 15;
      if (s > 80 && was <= 80) { if (h != 8) err("switch to %.0f MHz without AHB / 2", s); t_switch = t_ps; }
      if (s > 80 && hp == 8 && h == 0 && t_ps - t_switch < 1e6) err("AHB / 2 for only %.2f us", (t_ps - t_switch) / 1e6);
      if (v & 0x3F00) err("APB prescaler set"); was = s; hp = h; check_flash(); break; }
    case FLASH: check_flash(); break;
    case GPIOA: case GPIOA + 0x20: case SPI1: if (!(mem[RCC + 0x4C] & 1)) err("GPIOA without its clock"); pins(); break;
    case GPIOA + 0x18: odr = (odr & ~(v >> 16)) | (v & 0xFFFF); mem[a] = 0; pins(); break;
    case DMA1 + 4: mem[DMA1] &= ~v; mem[a] = 0; break;
    case DMA1 + 0x1C: if (v & 1) { if (!(mem[DMA1 + 8] & 1)) err("channel 2 started before channel 1"); transfer_(); } break;
    case LPU: case LPU + 0xC: baud(); break;
    case LPU + 0x24: if (!rxq.empty()) rxq.erase(0, 1); break;
    case LPU + 0x28: if (v != 0xFFFFFFFFu) { baud(); tx((char)v); } break;
  }
}
extern "C" volatile uint32_t* mock_reg(uint32_t a) {
  settle(); double n = a == DWT_N ? 6 : 4; cyc += n; t_ps += n * 1e6 / hclk(); uint32_t& v = mem[a];
  static const uint32_t known[] = {RCC, RCC + 8, RCC + 0xC, RCC + 0x40, RCC + 0x48, RCC + 0x4C, RCC + 0x5C, RCC + 0x60, FLASH, DEMCR_, DWT_C, DWT_N, SPI1, SPI1 + 4, SPI1 + 8, DMA1, DMA1 + 4, DMA1 + 8, DMA1 + 0xC, DMA1 + 0x10, DMA1 + 0x14,
    DMA1 + 0x1C, DMA1 + 0x20, DMA1 + 0x24, DMA1 + 0x28, MUX, MUX + 4, LPU, LPU + 0xC, LPU + 0x1C, LPU + 0x20, LPU + 0x24, LPU + 0x28, GPIOA, GPIOA + 8, GPIOA + 0xC, GPIOA + 0x18, GPIOA + 0x20, GPIOB, GPIOB + 0xC};
  if (std::find(std::begin(known), std::end(known), a) == std::end(known)) err("address %08x is not in the model", a);
  if (a == DWT_N) v = (uint32_t)(u64)cyc;
  if (a == LPU + 0x1C) { v = 0xC0 | (rxq.empty() ? 0 : 0x20); if (rxq.empty() && ++idle_reads > 100000) { err("the program waits for a command and has not finished '%s'", current.c_str()); longjmp(finished, 1); } } else idle_reads = 0;
  if (a == LPU + 0x24) v = rxq.empty() ? 0 : (uint8_t)rxq[0];
  if (a == LPU + 0x28) v = 0xFFFFFFFFu;
  if (a == GPIOA + 0x18 || a == DMA1 + 4) v = 0;
  last_reg = a; return &v;
}

int main(int argc, char** argv) {
  std::map<std::string, std::string> a{{"fw", ""}, {"cmds", ""}, {"log", ""}, {"tag", ""}, {"mf", "32"}, {"mr", "103"}, {"early", "24"}};
  for (int i = 1; i < argc; ++i) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos || !a.count(s.substr(0, e))) { fprintf(stderr, "bad arg %s\n", argv[i]); return 2; } a[s.substr(0, e)] = s.substr(e + 1); }
  std::vector<int> words; { std::ifstream f(a["fw"]); std::string w; while (f >> w) words.push_back(strtol(w.c_str(), nullptr, 16)); }
  logf_ = fopen(a["log"].c_str(), "w"); if (words.empty() || !logf_ || a["cmds"].empty()) { fprintf(stderr, "fw=, cmds= and log= are needed\n"); return 2; }
  MF = atof(a["mf"].c_str()) * 1000; MR = atof(a["mr"].c_str()) * 1000; EARLY = atof(a["early"].c_str()) * 1000; cmds_left = a["cmds"]; Tps = 1e6;
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vst_top(ctx); for (int i = 0; i < 9; ++i) rnd();
  top->rst_n = 0; top->clk = 0; set_pins(); rises(5); top->rst_n = 1; top->eval(); rises(5);
  drive(CS, 1); drive(SCK, 1); drive(MOSI, 1); hx({1, 0}); hx({1, 0}); { std::vector<int> d{0x10, 0}; for (int w : words) { d.push_back(w >> 8); d.push_back(w & 255); } hx(d); } hx({1, 4}); hx({1, 1}); rises(400); rel_max = 0;
  t_ps = now_ps; mem[RCC] = 0x500; mem[RCC + 8] = 5; mem[FLASH] = 0x600; mem[GPIOA] = 0xABFFFFFF; mem[GPIOB] = 0xFFFFFEBF; mem[SPI1 + 4] = 0x700; mem[SPI1 + 8] = 2;      // reset values
  if (!setjmp(finished)) fw_main();
  fclose(logf_); if (!ready_seen) err("no TUNE READY line");
  printf("HOST_RUN %s errors %d transfers %d clocks %.0f release %.0f ns %s\n", errors ? "NOT OK" : "OK", errors, transfers, now_ps / 20000.0, rel_max, a["tag"].c_str());
  return errors != 0;
}
