// 마른 시험의 시뮬레이터: 비트에 들어 있는 최상위와 칩 회로 그대로 + 보드 스크립트의 레지스터 접근(유닉스 소켓) + 상대(가상 직렬 포트에 붙은 G474 프로그램 또는 FT4232H 모형)
/*
 * usage: um_dry <socket> <link to make for the serial port> <log> [late=<steps>] [ppm=<n>] [lose=<n>]
 * Compiled twice: with -DBENCH the top level of the bench and the microcontroller, without it the top level with the converter's pins.
 * It runs all the time, also while nobody asks. One command a line on the socket, one answer a line:
 *   W <addr> <data>    R <addr>    T <clocks>    N        AXI write, AXI read, let time pass, clocks since the start
 *   F <name>    M <addr>                                  bench: the microcontroller gets the program <name>; one of its GPIO registers
 *   Q                                                     end
 * late: a rise of the chip's line reaches the partner so many steps later than a fall. ppm: the partner's clock. lose: the partner loses one character of n.
 */
#include "Vdut.h"
#include "Vdut__Dpi.h"
#include "verilated.h"
#include <asm/termbits.h>
#include <cerrno>
#include <cmath>
#include <cstring>
#include <deque>
#include <fcntl.h>
#include <map>
#include <poll.h>
#include <string>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <vector>
#ifdef BENCH
#include "g474_model.h"
#endif
extern "C" { int posix_openpt(int); int grantpt(int); int unlockpt(int); char* ptsname(int); }
double sc_time_stamp() { return 0; }

static Vdut* d; static int64_t cyc = 0; static const int ACC = 300;
static unsigned q_op = 0, q_addr = 0, q_data = 0, q_ans = 0; static bool q_busy = false;
void host_poll(unsigned* op, unsigned* addr, unsigned* data) { *op = q_op; *addr = q_addr; *data = q_data; q_op = 0; }
void host_done(unsigned data) { q_ans = data; q_busy = false; }
static int pty = -1; static double late = 0, ppm = 0; static int lose = 0;
static std::deque<std::pair<double, int>> edges; static int line_at = 1, chip_was = 1;     // the chip's line as the partner sees it
static int level(double t) { while (!edges.empty() && edges.front().first <= t) { line_at = edges.front().second; edges.pop_front(); } return line_at; }
static void put_pty(const std::string& s) { size_t k = 0; while (k < s.size()) { ssize_t n = write(pty, s.data() + k, s.size() - k); if (n > 0) k += (size_t)n; else if (errno != EAGAIN) return; } }
static std::string get_pty() { char b[4096]; ssize_t n = read(pty, b, sizeof b); return n > 0 ? std::string(b, (size_t)n) : std::string(); }

#ifdef BENCH
static const char* TOP = "bench"; static std::string prog = "orig", fake_line; static double g_next = 0;
static void partner_io() {
  std::string s = get_pty();
  if (prog == "uart_echo") { for (char c : s) g4.lp_in.push_back((uint8_t)c); if (!g4.lp_out.empty()) { put_pty(g4.lp_out); g4.lp_out.clear(); } }
  else if (prog == "uart_scope3") for (char c : s) {       // the two questions of pc/bench.py
    if (c != '\n') { fake_line += c; continue; }
    if (fake_line == "ustat") put_pty("U_STAT dry\r\n");
    else if (fake_line == "f446 jtag 10 7") put_pty("U_F446 mode=jtag ok=0 ack_bad=10\r\n");
    fake_line.clear();
  }
}
static int partner_line() {                                // everything before this clock edge; the level on S1
  while (g_next < (double)cyc) { g4_step(level(g_next)); g_next += 1 / (2.88 * (1 + ppm * 1e-6)); }
  return g4.s1();
}
static void partner_end(FILE* f) { fprintf(f, "G474 characters in %llu, out %llu, pulses timed %llu\n", (unsigned long long)g4.n_rx, (unsigned long long)g4.n_tx, (unsigned long long)g4.n_pulse); }
#else
static const char* TOP = "conv";
static uint64_t rng = 20261227;
static double rnd() { rng += 0x9E3779B97F4A7C15ull; uint64_t z = rng; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull; z = (z ^ z >> 27) * 0x94D049BB133111EBull; return (double)((z ^ z >> 31) >> 11) / 9007199254740992.0; }
// ten looks a bit, two of the looks 5, 6, 7 decide; characters go to the PC when a millisecond is over or when 62 are there
static double T = 1e9, next_look = 0, tx_next = 0; static int was = 1, cnt = 0, low = 0, tx_i = -1, tx_v = 0, txl = 1; static unsigned ch = 0, speed = 0;
static std::string held; static std::deque<int> txq; static uint64_t n_in = 0, n_out = 0, n_lost = 0, n_bad = 0; static int64_t lump_at = 0;
static void partner_io() {
  struct termios2 t; if (ioctl(pty, TCGETS2, &t) == 0 && t.c_ospeed != speed && t.c_ospeed > 1000) {
    speed = t.c_ospeed; unsigned d3 = (8u * 120000000u + 5 * speed) / (10 * speed);       // as the Linux driver sets the divisor
    T = d3 * 50.0 / 96 * (1 + ppm * 1e-6); next_look = (double)cyc + T * rnd(); cnt = 0; }
  for (char c : get_pty()) { txq.push_back((uint8_t)c); n_out++; }
  if (held.size() >= 62 || cyc >= lump_at) { put_pty(held); held.clear(); lump_at = cyc + 50000; }
}
static void look(int v) {
  if (!cnt) { if (was && !v) { cnt = 1; ch = 0; } was = v; if (!cnt) return; } else { cnt++; was = v; }
  int b = (cnt - 1) / 10, k = (cnt - 1) % 10 + 1;
  if (k < 5 || k > 7) return;
  if (k == 5) low = 0;
  low += !v;
  if (k != 7) return;
  int bit = low < 2;
  if (b == 0) { if (bit) cnt = 0; }
  else if (b <= 8) ch |= (unsigned)bit << (b - 1);
  else { cnt = 0; n_in++; if (!bit) n_bad++; else if (lose && rnd() * lose < 1) n_lost++; else held += (char)ch; }
}
static int partner_line() {
  double now = (double)cyc;
  while (next_look < now) { look(level(next_look)); next_look += T / 10; }
  if (tx_i < 0 && !txq.empty()) { tx_v = txq.front(); txq.pop_front(); tx_i = 0; txl = 0; tx_next = now + T; }
  else if (tx_i >= 0 && now >= tx_next) { tx_i++; tx_next += T; txl = tx_i <= 8 ? tx_v >> (tx_i - 1) & 1 : 1; if (tx_i == 10) { tx_i = -1; txl = 1; } }
  return txl;
}
static void partner_end(FILE* f) { fprintf(f, "CONVERTER characters in %llu, out %llu, lost on purpose %llu, bad stop bits %llu\n", (unsigned long long)n_in, (unsigned long long)n_out, (unsigned long long)n_lost, (unsigned long long)n_bad); }
#endif

static void tick() {
  if (!(cyc & 1023)) partner_io();
  int in = partner_line();
#ifdef BENCH
  d->s1 = in;
#else
  d->rx = in;
#endif
  d->clk = 0; d->eval(); d->clk = 1; d->eval();
#ifdef BENCH
  int l = d->s0;
  if (d->s1_drive || d->other_drive) { fprintf(stderr, "UM_DRY the chip drives a wire that is not its own\n"); exit(8); }
#else
  int l = d->tx;
#endif
  if (l != chip_was) { edges.push_back({(double)cyc + (l ? late : 0), l}); chip_was = l; }
  cyc++;
}
static std::string command(const std::string& s) {
  char b[64]; unsigned a = 0, v = 0; long long n = 0;
  switch (s[0]) {
    case 'W': case 'R':
      if (sscanf(s.c_str() + 1, "%x %x", &a, &v) < 1) return "BAD";
      q_addr = a; q_data = v; q_busy = true; q_op = s[0] == 'W' ? 1 : 2;
      while (q_busy) tick();
      for (int i = 0; i < ACC; i++) tick();
      snprintf(b, sizeof b, "%x", s[0] == 'W' ? 0 : q_ans); return b;
    case 'T': n = atoll(s.c_str() + 1); while (n-- > 0) tick(); return "0";
    case 'N': snprintf(b, sizeof b, "%lld", (long long)cyc); return b;
#ifdef BENCH
    case 'F': if (s.size() < 3) return "BAD";
              if (prog == "uart_echo" || s.substr(2) == "uart_echo") g4.power_on();
              prog = s.substr(2); if (prog == "uart_echo") fw_start(); return "0";
    case 'M': sscanf(s.c_str() + 1, "%x", &a); snprintf(b, sizeof b, "%08X", g4.read(a)); return b;
#endif
  }
  return "BAD";
}
int main(int argc, char** argv) {
  if (argc < 4) return 2;
  for (int i = 4; i < argc; i++) { std::string s = argv[i]; size_t e = s.find('='); double v = atof(s.c_str() + e + 1); if (s.substr(0, e) == "late") late = v; else if (s.substr(0, e) == "ppm") ppm = v; else if (s.substr(0, e) == "lose") lose = (int)v; else return 2; }
  FILE* log = fopen(argv[3], "w"); if (!log) return 2;
  pty = posix_openpt(O_RDWR | O_NOCTTY); if (pty < 0 || grantpt(pty) || unlockpt(pty)) { perror("pty"); return 2; }
  std::string slave = ptsname(pty);
  { int s = open(slave.c_str(), O_RDWR | O_NOCTTY); struct termios2 t; if (s < 0 || ioctl(s, TCGETS2, &t)) return 2;       // no echo and no line editing from the start
    t.c_iflag = 0; t.c_oflag = 0; t.c_lflag = 0; t.c_cc[VMIN] = 1; t.c_cc[VTIME] = 0; ioctl(s, TCSETS2, &t); close(s); }
  fcntl(pty, F_SETFL, O_NONBLOCK); unlink(argv[2]); if (symlink(slave.c_str(), argv[2])) { perror("link"); return 2; }
  int srv = socket(AF_UNIX, SOCK_STREAM, 0); sockaddr_un sa; memset(&sa, 0, sizeof sa); sa.sun_family = AF_UNIX; strncpy(sa.sun_path, argv[1], sizeof sa.sun_path - 1); unlink(argv[1]);
  d = new Vdut; d->clk = 0;
#ifdef BENCH
  g4.power_on(); d->s1 = 1;
#else
  d->rx = 1;
#endif
  d->eval(); for (int i = 0; i < 2000; i++) tick();
  if (bind(srv, (sockaddr*)&sa, sizeof sa) || listen(srv, 8)) { perror("socket"); return 2; }
  fprintf(log, "UM_DRY %s late=%g ppm=%g lose=%d\n", TOP, late, ppm, lose); fflush(log);
  std::map<int, std::string> in; bool quit = false;
  while (!quit) {
    std::vector<pollfd> p{{srv, POLLIN, 0}}; for (auto& c : in) p.push_back({c.first, POLLIN, 0});
    if (poll(p.data(), p.size(), 0) > 0) {
      if (p[0].revents) { int c = accept(srv, nullptr, nullptr); if (c >= 0) in[c] = ""; }
      for (size_t i = 1; i < p.size() && !quit; i++) if (p[i].revents) {
        int c = p[i].fd; char b[4096]; ssize_t n = read(c, b, sizeof b);
        if (n <= 0) { close(c); in.erase(c); continue; }
        in[c].append(b, (size_t)n); size_t e;
        while (!quit && (e = in[c].find('\n')) != std::string::npos) {
          std::string s = in[c].substr(0, e); in[c].erase(0, e + 1);
          if (s == "Q") quit = true;
          std::string r = (quit ? "0" : command(s)) + "\n"; if (write(c, r.data(), r.size()) < 0) break;
        }
      }
    }
    for (int i = 0; i < 200; i++) tick();
  }
  fprintf(log, "END %lld clocks\n", (long long)cyc); partner_end(log); fclose(log); unlink(argv[2]); unlink(argv[1]);
  return 0;
}
