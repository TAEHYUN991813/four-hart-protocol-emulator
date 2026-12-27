// 칩 회로(Verilator)와 그 뒤의 컴퓨터(pump_core.h), 그리고 상대 장치 이미지의 실제 기계어(arm2cpp.py)를 네 선으로 이어 한 시간 위에서 돌리는 함께 시뮬레이션
/*
 * usage: iwsim image=<images json> key=<key | none> partner=<partner.txt> computer=<computer.txt> out=<folder> id=<id> seed=<hex>
 *              first=node|partner go=<seconds> [ppm=<n>] [rise=<ns> | rise=<ns of W0>,<ns of W1>] [seen=<the same, for the FPGA>] [waves=1]
 * Writes <out>/partner.log, <out>/computer.log, <out>/sim.log and, with waves=1, <out>/wires.txt.
 *
 * The partner's program is the machine code of its image for the board, translated instruction by instruction by arm2cpp.py, with the
 * clocks that each one takes. It runs on the main stack. When it reads or writes a register of its port, the rest of the world (chip,
 * wires, computer) is run up to that time first. The computer runs on a second stack (ucontext) and gets the word when a transaction or
 * a pause has ended.
 *
 * Time is counted in femtoseconds. The partner's clock is the reference; the chip's clock differs by ppm, and both have a phase from
 * the seed.
 */
#include "Vchip.h"
#include "verilated.h"
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <ucontext.h>
#include <vector>
#include "arm.h"
extern "C" void partner_main(void);
#define LINE_SIZE 1024                               // console.h
typedef uint32_t tick;

typedef uint64_t fs_t;
static const fs_t NEVER = ~0ull, NS_FS = 1000000ull, US_FS = 1000000000ull;
static const fs_t TICK_FS = 6944444ull;              // 1/144 us

// ---- options
static std::map<std::string, std::string> opt;
static double num(const char* k, double d) { return opt.count(k) ? atof(opt[k].c_str()) : d; }
static FILE *log_partner, *log_computer, *log_sim, *log_wires;
static void say(const char* f, ...) {
  va_list a; va_start(a, f); vfprintf(log_sim, f, a); va_end(a); fputc('\n', log_sim); fflush(log_sim);
  va_start(a, f); vprintf(f, a); va_end(a); putchar('\n'); fflush(stdout);
}
static uint64_t rng = 1;
static uint32_t rnd() { rng += 0x9E3779B97F4A7C15ull; uint64_t z = rng; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull; z = (z ^ z >> 27) * 0x94D049BB133111EBull; return (uint32_t)((z ^ z >> 31) >> 16); }
static uint32_t rnd(uint32_t lo, uint32_t hi) { return lo + rnd() % (hi - lo + 1); }
[[noreturn]] static void finish(int why);
[[noreturn]] static void broken(const char* f, ...) {
  char b[400]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a);
  say("SIM_ERROR %s", b); finish(3);
}

// ---- the wires. -1 = nobody, 0, 1
struct Wire { int partner = -1, chip = -1, level = 1; bool pull = true; fs_t rise_at = NEVER, seen_at = NEVER, clash = NEVER; };      // rise_at: for the partner, seen_at: for the FPGA
static Wire W[4];
static fs_t RISE[2], SEEN[2], t_zero = 0; // SEEN: the same rise as the input of the FPGA sees it (lower threshold); t_zero: the moment of "go"
static uint32_t clashes = 0, floats = 0; static double clash_ns = 0;
uint64_t pt = 0; static uint32_t tick0 = 0; static fs_t partner_phase = 0;
static fs_t partner_fs(int later = 0) { return (pt + (uint64_t)(int64_t)later) * TICK_FS + partner_phase; }

static void note_wires(fs_t t) {
  if (!log_wires) return;
  char l[5] = "", p[5] = "", c[5] = ""; const char* s = "-01";
  for (int k = 0; k < 4; k++) { l[k] = (char)('0' + W[k].level); p[k] = s[W[k].partner + 1]; c[k] = s[W[k].chip + 1]; }
  fprintf(log_wires, "%12.3f %10u %s %s %s\n", ((double)t - (double)t_zero) / 1e9, (uint32_t)((t - partner_phase) / TICK_FS) + tick0, l, p, c);
}
static void settle(int k, fs_t t) {                  // a released wire has had its time to rise
  if (W[k].rise_at <= t) { fs_t at = W[k].rise_at; W[k].rise_at = NEVER; W[k].level = 1; note_wires(at); }
}
static void drive(int k, int side, int v, fs_t t) {  // side 0 = partner, 1 = chip
  Wire& w = W[k]; settle(k, t);
  int& me = side ? w.chip : w.partner;
  if (me == v) return;
  me = v;
  bool low = w.partner == 0 || w.chip == 0, high = w.partner == 1 || w.chip == 1;
  if (w.clash != NEVER && !(low && high)) {
    double d = (double)(t - w.clash) / 1e6; clashes++; clash_ns += d;
    if (clashes <= 20) say("CLASH %.0f W%d both sides drove different levels for %.0f ns", ((double)w.clash - (double)t_zero) / 1e6, k, d);
    w.clash = NEVER;
  }
  if (low && high && w.clash == NEVER) w.clash = t;
  if (low) { w.level = 0; w.rise_at = w.seen_at = NEVER; }
  else if (high) { w.level = 1; w.rise_at = w.seen_at = NEVER; }
  else if (!w.level && w.pull) { w.rise_at = t + RISE[k]; w.seen_at = t + SEEN[k]; }        // only W0 and W1 have a resistor
  note_wires(t);
}
static int level_at(int k, fs_t t) { settle(k, t); return W[k].level; }
static int fpga_sees(int k, fs_t t) { return level_at(k, t) || W[k].seen_at <= t; }

// ---- the chip and the clock of the FPGA: 50 MHz, one flip-flop in the pad of W1, the four free pins pulled up
static VerilatedContext* ctx; static Vchip* top;
static fs_t half = 10000000ull, next_edge = 0; static uint64_t clocks = 0;
static uint8_t ui = 2; static int w1_iff = 1;        // ui: bit 0 SCK, bit 1 CS_N, bit 2 MOSI

struct Spi {                                         // the engine of the FPGA's register block: half a period of 4 clocks (clk/8), gaps between the bytes as from C
  const uint8_t* tx = nullptr; uint8_t* rx = nullptr; int n = 0, k = 0, bit = 0, div = 0, wait = 0; bool busy = false, high = false; uint8_t sh = 0; int gap = 30;
  void start(const uint8_t* t, uint8_t* r, int count) { tx = t; rx = r; n = count; k = 0; busy = true; ui &= (uint8_t)~2; wait = 20; bit = 7; high = false; div = 0; sh = 0; mosi(); }
  void mosi() { ui = (uint8_t)((ui & ~4) | ((tx[k] >> bit & 1) << 2)); }
  void clock(int miso) {
    if (!busy) return;
    if (wait) { if (--wait == 0 && k == n) busy = false; return; }
    if (++div < 4) return;
    div = 0;
    if (!high) { ui |= 1; sh = (uint8_t)(sh << 1 | miso); high = true; return; }
    ui &= (uint8_t)~1; high = false;
    if (bit) { bit--; mosi(); return; }
    rx[k++] = sh; bit = 7; sh = 0;
    if (k == n) { ui |= 2; ui &= (uint8_t)~4; wait = 20; } else { mosi(); wait = gap ? (int)rnd(gap, 2 * gap) : 1; }
  }
};
static Spi spi;

static void pins(fs_t t) {
  uint8_t oe = top->uio_oe, o = top->uio_out;
  int l0 = fpga_sees(0, t);
  top->uio_in = (uint8_t)(((~oe | o) & 0xF0) | level_at(3, t) << 3 | level_at(2, t) << 2 | w1_iff << 1 | l0);
  top->ui_in = (uint8_t)(l0 << 7 | ui);
}
static void outputs(fs_t t) {
  uint8_t oe = top->uio_oe, o = top->uio_out;
  for (int k = 0; k < 2; k++) drive(k, 1, oe >> k & 1 ? o >> k & 1 : -1, t);     // on the board only P0 and P1 can leave the FPGA
}
static void computer_clock();
static void clock_edge() {
  fs_t t = next_edge; next_edge += half;
  if (!top->clk) {                                   // rising
    int miso = top->uo_out & 1, iff = fpga_sees(1, t);
    pins(t); top->clk = 1; top->eval(); outputs(t);
    w1_iff = iff; clocks++;
    spi.clock(miso); computer_clock();
  } else { pins(t); top->clk = 0; top->eval(); outputs(t); }
}
static void world_to(fs_t t) { while (next_edge <= t) clock_edge(); }

// ---- the computer: pump_core.h on its own stack
static fs_t computer_start = NEVER, partner_end = NEVER; static uint64_t wake_clock = 0; static bool computer_done = false, computer_on = false; static int pump_errors = 0;
static ucontext_t ctx_world, ctx_computer; static std::string computer_text;
static fs_t script_end = NEVER;                       // when the computer's script was over: pump_run asks for its tail only then
#define PUMP_TAIL_US (script_end = script_end == NEVER ? next_edge : script_end, 5000u)     // on the board 200 ms and 1 s
#define PUMP_HARD_US 300000u
static void computer_wait() { swapcontext(&ctx_computer, &ctx_world); }
static void link_xfer(const uint8_t* tx, uint8_t* rx, int n) { spi.start(tx, rx, n); while (spi.busy) computer_wait(); }
static uint32_t link_us(void) { return (uint32_t)((next_edge - computer_start) / US_FS); }
static uint64_t look_due = 0;
static void link_pace(void) {                        // a look every 17 to 25 us, sometimes a pause of 1 to 5 ms
  while (clocks < look_due) { wake_clock = look_due; computer_wait(); }
  look_due = clocks + (rnd(0, 999) ? rnd(850, 1250) : rnd(50000, 250000));
}
static uint32_t link_after_end(void) { return partner_end == NEVER || next_edge <= partner_end ? 0 : (uint32_t)((next_edge - partner_end) / US_FS); }
#include "../board/pump_core.h"
static void computer_main() { pump_errors = pump_run(computer_text.c_str(), log_computer); computer_done = true; for (;;) computer_wait(); }
static void computer_clock() {
  if (computer_done || !computer_on) return;
  if (spi.busy || clocks < wake_clock || next_edge < computer_start) return;
  swapcontext(&ctx_world, &ctx_computer);
}
static void computer_go(fs_t t) {
  computer_start = t; computer_on = true;
  static std::vector<char> stack(1 << 20);
  getcontext(&ctx_computer); ctx_computer.uc_stack.ss_sp = stack.data(); ctx_computer.uc_stack.ss_size = stack.size(); ctx_computer.uc_link = nullptr;
  makecontext(&ctx_computer, computer_main, 0);
}

// ---- before the start: the image goes into the chip as heldout/invented/kit/node.py does it
struct Json {                                        // just enough for images_inv.json
  std::map<std::string, Json> o; std::vector<Json> a; double v = 0;
  static void ws(const char*& p) { while (*p && strchr(" \t\r\n,:", *p)) p++; }
  static std::string str(const char*& p) { std::string s; p++; while (*p && *p != '"') s += *p++; p++; return s; }
  static Json parse(const char*& p) {
    Json j; ws(p);
    if (*p == '{') { p++; for (ws(p); *p && *p != '}'; ws(p)) { std::string k = str(p); j.o[k] = parse(p); } p++; }
    else if (*p == '[') { p++; for (ws(p); *p && *p != ']'; ws(p)) j.a.push_back(parse(p)); p++; }
    else if (*p == '"') str(p);
    else j.v = strtod(p, (char**)&p);
    return j;
  }
};
static std::string slurp(const std::string& f) { std::ifstream i(f); if (!i) { fprintf(stderr, "cannot read %s\n", f.c_str()); exit(2); } std::stringstream s; s << i.rdbuf(); return s.str(); }
static std::vector<uint8_t> host(std::vector<uint8_t> tx) { std::vector<uint8_t> rx(tx.size()); spi.start(tx.data(), rx.data(), (int)tx.size()); while (spi.busy) clock_edge(); return rx; }
static void run_clocks(uint64_t n) { for (uint64_t e = clocks + n; clocks < e;) clock_edge(); }
static void load_core(const Json& c, uint8_t prog, uint8_t start) {
  std::vector<uint8_t> d{prog, 0};
  for (const Json& w : c.o.at("words").a) { int v = (int)w.v; d.push_back((uint8_t)(v >> 8)); d.push_back((uint8_t)v); }
  host(d);
  int h = (int)c.o.at("hart1").v; host({start, (uint8_t)(h >> 8), (uint8_t)h});
}
static void load_chip() {
  if (opt["key"] == "none") { top->rst_n = 0; run_clocks(50); top->rst_n = 1; run_clocks(5000); return; }      // no program: the chip drives nothing
  std::string text = slurp(opt["image"]); const char* p = text.c_str(); Json all = Json::parse(p);
  if (!all.o.count(opt["key"])) { fprintf(stderr, "no image for this name\n"); exit(2); }
  const Json& img = all.o[opt["key"]];
  spi.gap = 0;
  top->rst_n = 0; run_clocks(50); top->rst_n = 1; run_clocks(50);
  host({0x01, 0}); load_core(img.o.at("core0"), 0x10, 0x02);
  if (img.o.count("core1")) load_core(img.o.at("core1"), 0x14, 0x04);
  host({0x01, 4}); host({0x01, (uint8_t)img.o.at("ctrl").v});
  spi.gap = 30;
  run_clocks(5000);                                  // 100 us for the program to set up
}

// ---- the partner's side: PA7 to PA4 are W0 to W3, PA9 is W0 and PA8 and PA10 are W1 too (inputs)
uint8_t arm_ccm[32768], arm_ram[98304]; uint64_t arm_busy = 0; uint32_t arm_last = 0;
static const int WRITE = 2, READ = -1;               // ticks from the start of a store to the change on the wire, of a load to the moment whose level it gets
static bool is_setup = false, going = false, chip_on = false; static uint32_t used = 0, moder = ~0u, otyper = 0, odr = 0, speed = 0, pulls = 0; static fs_t deadline = NEVER;
static void late_check() { if (partner_fs() > deadline) { say("SIM_TIMEOUT the partner's program did not end within its time"); finish(4); } }
static void world(int later = 0) { late_check(); if (chip_on) world_to(partner_fs(later)); }
static void pins_set() {                             // what the registers of the port say for each wire: low, high, or let go
  world(WRITE);
  for (int k = 0; k < 4; k++) {
    int p = 7 - k; bool out = (moder >> 2 * p & 3) == 1, one = odr >> p & 1;
    if (out) { is_setup = true; used |= 1u << k; }
    drive(k, 0, !out || (one && otyper >> p & 1) ? -1 : one, partner_fs(WRITE));
  }
}
static uint32_t pins_get() {
  world(READ);
  uint32_t v = 0xF80Fu; int l[4];
  for (int k = 0; k < 4; k++) { l[k] = level_at(k, partner_fs(READ)); v |= (uint32_t)l[k] << (7 - k); }
  return v | (uint32_t)l[0] << 9 | (uint32_t)l[1] << 8 | (uint32_t)l[1] << 10;
}
[[noreturn]] void arm_lost(uint32_t pc) { broken(pc == ~0u ? "main() of the partner's program has returned" : "the partner's program jumped to %08x", pc); }

// ---- the partner's side: console.h. The lines are what pc/inv_pc.py sends on the board
static std::vector<std::string> lines; static size_t line_k = 0; static std::string answer, asked; static int answers = 0; static long results = 0; static bool ended = false;
static double wall0 = 0; static double wall() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec + (double)t.tv_nsec * 1e-9; }
static void take_answer() {
  if (answer.empty()) return;
  fprintf(log_partner, "%s\n", answer.c_str()); fflush(log_partner);
  if (asked.compare(0, 2, "go") == 0) {
    if (answer.compare(0, 2, "r ") == 0) results++;
    else if (opt["id"] == "rise" && (answer.compare(0, 5, "RISE ") == 0 || answer.compare(0, 6, "SPEED ") == 0)) { }
    else if (answer.compare(0, 4, "end ") == 0) { ended = true; partner_end = partner_fs(); }
    else broken("after \"%s\" the program wrote \"%s\"; only lines \"r <k> ...\" and \"end <n>\" are allowed", asked.c_str(), answer.c_str());
  } else {
    answers++;
    std::string want = asked == "hello" ? "P " + opt["id"] + " ready" : asked == "new" ? "ok" : "ok <k>";
    bool good = asked == "hello" || asked == "new" ? answer == want : answer.compare(0, 3, "ok ") == 0 && answer.find_first_not_of("0123456789", 3) == std::string::npos && answer.size() > 3;
    if (!good) broken("the answer to \"%.60s\" was \"%.80s\", not \"%s\"", asked.c_str(), answer.c_str(), want.c_str());
  }
  answer.clear();
}
static void char_out(char c) {
  if (c == '\n' || c == '\r') { take_answer(); return; }
  if (asked.empty()) return;                         // a greeting before the first command is not looked at on the board either
  answer += c;
  if (answer.size() > 100000) broken("a line of more than 100000 characters");
}
static const char* next_line(void) {
  static char buf[LINE_SIZE];
  take_answer();
  if (going) { if (!ended) broken("the program wants the next command before it has written \"end <n>\""); finish(0); }
  if (!asked.empty() && !answers) broken("no answer to \"%.60s\"", asked.c_str());
  answers = 0;
  if (!is_setup) broken("line_get before wires_setup: the wires must have their rest levels before the first command comes");
  if (!chip_on) {                                    // the program stands at its first command: now the chip gets its program, as on the board
    for (int k = 0; k < 4; k++) if ((used >> k & 1) && !W[k].pull && W[k].partner < 0) { say("FLOAT W%d is let go and has no resistor: drive it from the start", k); floats++; }
    next_edge = partner_fs() + rnd(1, 20000) * 1000ull; load_chip(); chip_on = true;
    while (partner_fs() < next_edge) pt += 1000;
  }
  asked = lines[line_k++]; pt += 144;
  if (asked.size() >= LINE_SIZE) broken("a line of partner.txt has more than %d characters", LINE_SIZE - 1);
  if (asked.compare(0, 2, "go") == 0) {
    bool node_first = opt["first"] == "node"; double s = atof(asked.c_str() + 2);
    if (node_first) { computer_go(partner_fs() + rnd(1000, 3000) * US_FS); }
    else { computer_go(partner_fs() + US_FS); pt += 144ull * 20000; }
    going = true; t_zero = partner_fs(); wall0 = wall(); deadline = t_zero + (fs_t)((s + 1.0) * 1e15);
  }
  strcpy(buf, asked.c_str());
  return buf;
}

// LPUART1: 8 characters fit into the FIFO behind the one that is on the line, 87 us each. From 200 ms after the end of the computer's
// script on, printing takes no time: the chip only waits then. The computer sends its next line when the program has answered the one before
// and looks for characters (more than two looks at the status without a character of its own); during the run it sends none.
static std::string rx; static size_t rx_at = 0; static uint64_t tx_free = 0; static int looks = 0;
uint32_t arm_read(uint32_t a) {
  switch (a) {
    case 0xE0001004u: return (tick)(pt + 1) + tick0;
    case 0x48000010u: return pins_get();
    case 0x48000000u: return moder;
    case 0x48000004u: return otyper;
    case 0x48000008u: return speed;
    case 0x4800000Cu: return pulls;
    case 0x40008024u: looks = 0; return rx_at < rx.size() ? (uint8_t)rx[rx_at++] : 0;
    case 0x4000801Cu: {
      if (++looks > 2 && rx_at == rx.size()) {
        if (!going || ended) { rx = std::string(next_line()) + "\n"; rx_at = 0; } else world();
      }
      if (looks == 1 && tx_free > pt + 8 * 12500) { pt = tx_free - 8 * 12500; world(); }
      return (tx_free <= pt + 8 * 12500 ? 1u << 7 : 0) | (rx_at < rx.size() ? 1u << 5 : 0);
    }
  }
  broken("the partner's program reads register %08x", a);
}
void arm_write(uint32_t a, uint32_t v) {
  switch (a) {
    case 0x48000018u: odr = (odr & ~(v >> 16)) | (v & 0xFFFFu); pins_set(); return;
    case 0x48000004u: otyper = v; pins_set(); return;
    case 0x48000000u: moder = v; pins_set(); return;
    case 0x48000008u: speed = v; return;
    case 0x4800000Cu: pulls = v; return;
    case 0x40008020u: return;
    case 0x40008028u:
      looks = 0; if (tx_free < pt) tx_free = pt;
      if (going && (script_end == NEVER || partner_fs() < script_end + 200000ull * US_FS)) tx_free += 12500;
      char_out((char)v); return;
  }
  broken("the partner's program writes register %08x", a);
}

static void finish(int why) {
  if (chip_on && going) {
    if (partner_end == NEVER) partner_end = partner_fs();
    world_to(partner_end);
    while (!computer_done && next_edge < partner_end + 400000ull * US_FS) clock_edge();
    if (!computer_done) say("SIM_ERROR the computer did not end");
    while (spi.busy) clock_edge();
    computer_on = false;
    std::vector<uint8_t> a = host({0x03, 0, 0, 0, 0, 0}), b = host({0x05, 0, 0, 0, 0, 0});
    double sim = (double)(next_edge - t_zero) / 1e15, w = wall() - wall0;
    say("LATE %d", ((a[4] | b[4]) & 0x88) ? 1 : 0);
    say("COMPUTER looks=%u longest_pause_us=%u bytes_from_chip=%u script_errors=%d bad_status=%u", pump_looks, pump_longest, pump_n, pump_errors, pump_bad);
    say("TIME simulated %.3f s from \"go\" on, wall %.1f s: %.0f s of wall time for one simulated second", sim, w, sim > 0 ? w / sim : 0);
  }
  for (int k = 0; k < 4; k++) if (W[k].clash != NEVER) { clashes++; say("CLASH %.0f W%d both sides drive different levels until the end", ((double)W[k].clash - (double)t_zero) / 1e6, k); }
  say("SIM_END rc=%d results=%ld clashes=%u floats=%u", why, results, clashes, floats);
  fclose(log_partner); fclose(log_computer); fclose(log_sim); if (log_wires) fclose(log_wires);
  fflush(stdout);
  _Exit(why);
}

int main(int argc, char** argv) {
  for (int i = 1; i < argc; i++) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos) return 2; opt[s.substr(0, e)] = s.substr(e + 1); }
  for (const char* k : {"image", "key", "partner", "computer", "out", "id", "seed", "first", "go"}) if (!opt.count(k)) { fprintf(stderr, "missing %s=\n", k); return 2; }
  auto file = [&](const char* n) { FILE* f = fopen((opt["out"] + "/" + n).c_str(), "w"); if (!f) { fprintf(stderr, "cannot write %s\n", n); exit(2); } return f; };
  log_partner = file("partner.log"); log_computer = file("computer.log"); log_sim = file("sim.log");
  if (num("waves", 0) != 0) { log_wires = file("wires.txt"); fprintf(log_wires, "# us since go, tick of now(), then for W0 W1 W2 W3: the level, what the partner drives, what the node drives (- = let go)\n"); }
  for (char c : opt["seed"]) rng = rng * 1099511628211ull + (uint8_t)c;
  for (int i = 0; i < 8; i++) rnd();
  double ppm = opt.count("ppm") ? num("ppm", 0) : (rnd() & 1 ? 40 : -40);
  half = (fs_t)(1e7 * (1 - ppm * 1e-6) + 0.5);
  std::string rise = opt.count("rise") ? opt["rise"] : "100"; size_t comma = rise.find(',');
  RISE[0] = (fs_t)(atof(rise.c_str()) * 1e6); RISE[1] = comma == std::string::npos ? RISE[0] : (fs_t)(atof(rise.c_str() + comma + 1) * 1e6);
  partner_phase = rnd(0, 6944443); tick0 = rnd() % 3 ? rnd() : 0u - 144u * rnd(1000, 300000);       // sometimes now() wraps during the run
  W[2].pull = W[3].pull = false;
  std::string seen = opt.count("seen") && opt["seen"] != "" ? opt["seen"] : rise; comma = seen.find(',');
  SEEN[0] = (fs_t)(atof(seen.c_str()) * 1e6); SEEN[1] = comma == std::string::npos ? SEEN[0] : (fs_t)(atof(seen.c_str() + comma + 1) * 1e6);
  say("SIM id=%s seed=%s node clock %+.0f ppm, rise %s ns, for the FPGA %s ns", opt["id"].c_str(), opt["seed"].c_str(), ppm, rise.c_str(), seen.c_str());
  lines = {"hello", "new"};
  { std::istringstream s(slurp(opt["partner"])); std::string l; while (std::getline(s, l)) { while (!l.empty() && (l.back() == '\r' || l.back() == ' ')) l.pop_back(); if (!l.empty() && l[0] != '#') lines.push_back(l); } }
  for (size_t i = 2; i < lines.size(); i++) if (lines[i] != "x" && lines[i].compare(0, 2, "x ") != 0) { fprintf(stderr, "partner.txt: a line does not start with \"x \": %.60s\n", lines[i].c_str()); return 2; }
  lines.push_back("go " + opt["go"]);
  computer_text = slurp(opt["computer"]);
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vchip(ctx); top->ena = 1; top->clk = 0; top->rst_n = 0; top->ui_in = 2; top->uio_in = 0xFF; top->eval();
  partner_main();
}
