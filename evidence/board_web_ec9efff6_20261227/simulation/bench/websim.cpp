// 실제 래퍼와 칩(Verilator)의 직렬 선을 FT4232H 모형을 거쳐 가상 터미널로, FPGA 의 레지스터 블록을 유닉스 소켓으로 내놓는 함께 시뮬레이션
/*
 * usage: websim out=<folder> [seed=<n>] [ppm=<n>] [skew=<ppm>] [idle=<clocks>] [acc=<clocks>] [trace=1]
 *   <out>/tty   a link to a virtual terminal: the serial port. pc/slip_tun.py opens it as it opens the real one, and the bit rate that it
 *               sets is the rate of the line (the real rate that the FT4232H makes of it).
 *   <out>/host  a UNIX socket: the register block of the FPGA, one command a line, one answer a line. sim/pe_demo.py speaks to it, so
 *               board/web_board.py runs unchanged.   W <addr> <data>, R <addr>, T <clocks>, N (clock count), S (the counters below), Q (end)
 *   <out>/sim.log   counters at the end; with trace=1 also <out>/pc.txt (clock, program counters of the harts 0 and 1)
 * ppm: clock of the FPGA against the clock of the FT4232H. skew: makes the FT4232H's bit time wrong on purpose, to find the margins.
 * Nothing in the chip's program counts time while the line is silent. So after `idle` clocks without a change on the line, and without
 * an access of the host, time stands still until something comes.
 */
#include "Vtb_web.h"
#include "Vtb_web__Dpi.h"
#include "verilated.h"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <fcntl.h>
#include <map>
#include <poll.h>
#include <string>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <termios.h>
#include <unistd.h>
double sc_time_stamp() { return 0; }
static std::map<std::string, std::string> opt;
static double num(const char* k, double d) { return opt.count(k) ? atof(opt[k].c_str()) : d; }
static uint64_t rng = 1;
static double rnd() { rng += 0x9E3779B97F4A7C15ull; uint64_t z = rng; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull; z = (z ^ z >> 27) * 0x94D049BB133111EBull; return (double)((z ^ z >> 31) >> 11) / 9007199254740992.0; }

static Vtb_web* d;
static int64_t cyc = 0, last_change = 0;
static double CLK = 20000.0;                       // ps
static unsigned q_op = 0, q_addr = 0, q_data = 0, q_ans = 0; static bool q_busy = false;
void host_poll(unsigned int* op, unsigned int* addr, unsigned int* data) { *op = q_op; *addr = q_addr; *data = q_data; q_op = 0; }
void host_done(unsigned int data) { q_ans = data; q_busy = false; }

// ---- the FT4232H: 8N1. T is the bit time in ps
static double T = 1e6, skew = 0; static unsigned baud = 0;
static double ftdi_rate(unsigned b) { unsigned d3 = (8u * 120000000u + 10u * b / 2) / (10u * b); return d3 ? 96e6 / d3 : 12e6; }     // as the Linux driver chooses the divider
static void set_baud(unsigned b) { if (b == baud || !b) return; baud = b; T = 1e12 / ftdi_rate(b) * (1 + skew * 1e-6); }
// its transmitter: frames one after the other
static std::deque<uint8_t> txq; static int txl = 1, tx_i = -1, tx_v = 0; static double tx_next = 0; static int64_t nsent = 0;
static void tx_step(double now) {
  for (;;) {
    if (tx_i < 0) {
      if (txq.empty()) return;
      if (tx_next < now) tx_next = now + rnd() * T;                       // after a pause: any phase
      tx_v = txq.front(); txq.pop_front(); nsent++; tx_i = 100;            // 100: waits for its start edge
    }
    if (now < tx_next) return;
    if (tx_i == 100) { tx_i = 0; txl = 0; tx_next += T; continue; }
    if (++tx_i >= 10) { tx_i = -1; txl = 1; continue; }
    txl = tx_i == 9 ? 1 : tx_v >> (tx_i - 1) & 1; tx_next += T;
  }
}
// its receiver: ten looks a bit, the start seen at the first look at 0, each bit taken at its middle look
static std::string rxs; static int r_st = 0, r_k = 0, r_v = 0, r_bit = 0; static double r_next = 0; static int64_t nrx = 0, nfe = 0;
static void rx_look(int l) {
  if (r_st == 0) { if (!l) { r_st = 1; r_k = 0; r_v = 0; r_bit = 0; } return; }
  if (r_st == 2) { if (l) r_st = 0; return; }
  r_k++;
  if (r_k == 5) { if (l) r_st = 0; return; }
  if (r_k < 15 || (r_k - 5) % 10) return;
  if (r_bit < 8) { r_v |= l << r_bit++; return; }
  if (!l) { nfe++; r_st = 2; } else r_st = 0;
  rxs += (char)r_v; nrx++;
}
// how far the edges that the chip makes are from the grid of its own start edge, in ps
static double e_start = -1e18, e_early = 0, e_late = 0, gap_min = 1e18;
static void edge(double now, int level) {
  double k = (now - e_start) / T;
  if (k > 9.5) { if (!level) { if (e_start > 0 && k * T < gap_min) gap_min = k * T; e_start = now; } return; }       // the start edge of a frame; gap_min: shortest frame
  double dev = now - e_start - std::floor(k + 0.5) * T;
  if (dev < e_early) e_early = dev;
  if (dev > e_late) e_late = dev;
}
static FILE* f_pc = nullptr;
static void tick() {
  cyc++; double now = (double)cyc * CLK;
  int was = txl; tx_step(now); if (txl != was) last_change = cyc;
  d->rx = (uint8_t)txl;
  int before = d->tx;
  d->clk = 0; d->eval();
  while (r_next < now) { rx_look(before); r_next += T / 10; }
  d->clk = 1; d->eval();
  if (d->tx != before) { last_change = cyc; edge(now, d->tx); }
  if (f_pc && !(cyc & 1)) { static int a = -1, b = -1; if (d->pc0 != a || d->pc1 != b) { a = d->pc0; b = d->pc1; fprintf(f_pc, "%lld %d %d %d%d\n", (long long)cyc, a, b, txl, d->tx); } }
}

static int tty = -1, ctl_listen = -1, ctl = -1; static std::string ctl_in; static int acc = 300;
struct ktermios2 { unsigned c_iflag, c_oflag, c_cflag, c_lflag; unsigned char c_line, c_cc[19]; unsigned c_ispeed, c_ospeed; };
static void tty_in() {
  char b[4096]; ssize_t n = read(tty, b, sizeof b);
  if (n <= 0) return;
  ktermios2 t; if (ioctl(tty, _IOR('T', 0x2A, ktermios2), &t) == 0) set_baud(t.c_ospeed);
  for (ssize_t i = 0; i < n; i++) txq.push_back((uint8_t)b[i]);
}
static void tty_out() {
  while (!rxs.empty()) { ssize_t n = write(tty, rxs.data(), rxs.size()); if (n > 0) rxs.erase(0, (size_t)n); else break; }
}
static std::string summary() {
  char b[400];
  snprintf(b, sizeof b, "clocks %lld to_chip %lld from_chip %lld framing_errors %lld edge_early_ns %.1f edge_late_ns %.1f shortest_frame_bits %.3f bit_ns %.2f", (long long)cyc, (long long)nsent, (long long)nrx,
           (long long)nfe, e_early / 1e3, e_late / 1e3, gap_min > 1e17 ? 0.0 : gap_min / T, T / 1e3);
  return b;
}
static void finish() { FILE* f = fopen((opt["out"] + "/sim.log").c_str(), "a"); if (f) { fprintf(f, "END %s\n", summary().c_str()); fclose(f); } if (f_pc) fclose(f_pc); exit(0); }
static void ctl_line(const std::string& l) {
  char a[500] = "?", c = l.empty() ? '?' : l[0]; const char* p = l.c_str() + 1;
  if (c == 'W' || c == 'R') {
    unsigned x = 0, v = 0; sscanf(p, "%x %x", &x, &v); q_addr = x; q_data = v; q_busy = true; q_op = c == 'W' ? 1 : 2;
    while (q_busy) tick();
    for (int i = 0; i < acc; i++) tick();
    snprintf(a, sizeof a, "%x", c == 'W' ? 0 : q_ans); last_change = cyc;
  } else if (c == 'T') { long long n = atoll(p); while (n-- > 0) tick(); snprintf(a, sizeof a, "0"); }
  else if (c == 'N') snprintf(a, sizeof a, "%lld", (long long)cyc);
  else if (c == 'S') snprintf(a, sizeof a, "%s", summary().c_str());
  else if (c == 'Q') { if (write(ctl, "0\n", 2) < 0) {} finish(); }
  std::string s = std::string(a) + "\n"; if (write(ctl, s.data(), s.size()) < 0) { close(ctl); ctl = -1; }
}
static void ctl_serve() {
  if (ctl < 0) { ctl = accept(ctl_listen, nullptr, nullptr); if (ctl < 0) return; ctl_in.clear(); }
  char b[65536]; ssize_t n = recv(ctl, b, sizeof b, MSG_DONTWAIT);
  if (n == 0) { close(ctl); ctl = -1; return; }
  if (n > 0) ctl_in.append(b, (size_t)n);
  for (size_t e; ctl >= 0 && (e = ctl_in.find('\n')) != std::string::npos;) { std::string l = ctl_in.substr(0, e); ctl_in.erase(0, e + 1); ctl_line(l); }
}
int main(int argc, char** argv) {
  for (int i = 1; i < argc; i++) { std::string s = argv[i]; size_t e = s.find('='); if (e != std::string::npos) opt[s.substr(0, e)] = s.substr(e + 1); }
  if (!opt.count("out")) { fprintf(stderr, "missing out=\n"); return 2; }
  std::string o = opt["out"] + "/"; rng = (uint64_t)num("seed", 1) * 1000003u; CLK = 20000.0 * (1 - num("ppm", 37) * 1e-6); skew = num("skew", 0); acc = (int)num("acc", 300);
  int64_t idle = (int64_t)num("idle", 12000);
  if (num("trace", 0) != 0) f_pc = fopen((o + "pc.txt").c_str(), "w");
  set_baud(921600);
  tty = posix_openpt(O_RDWR | O_NOCTTY); if (tty < 0 || grantpt(tty) || unlockpt(tty)) return 2;
  int keep = open(ptsname(tty), O_RDWR | O_NOCTTY); termios t; tcgetattr(keep, &t); cfmakeraw(&t); tcsetattr(keep, TCSANOW, &t);     // stays open, so the line never hangs up
  fcntl(tty, F_SETFL, O_NONBLOCK);
  unlink((o + "tty").c_str()); if (symlink(ptsname(tty), (o + "tty").c_str())) return 2;
  sockaddr_un u{}; u.sun_family = AF_UNIX; snprintf(u.sun_path, sizeof u.sun_path, "%shost", o.c_str()); unlink(u.sun_path);
  ctl_listen = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK, 0); if (bind(ctl_listen, (sockaddr*)&u, sizeof u) || listen(ctl_listen, 2)) { fprintf(stderr, "no socket %s\n", u.sun_path); return 2; }
  d = new Vtb_web; d->clk = 0; d->rx = 1; d->eval(); for (int i = 0; i < 200; i++) tick();
  printf("SIM_READY\n"); fflush(stdout);
  for (;;) {
    bool busy = cyc - last_change < idle || !txq.empty() || tx_i >= 0;
    if (busy) for (int i = 0; i < 256; i++) tick();
    tty_out();
    pollfd p[2] = {{tty, POLLIN, 0}, {ctl < 0 ? ctl_listen : ctl, POLLIN, 0}};
    if (poll(p, 2, busy ? 0 : 1000) <= 0) continue;
    if (p[0].revents & POLLIN) tty_in();
    if (p[1].revents) ctl_serve();
  }
}
