// I2C1 버스의 부품 모형(24C08, TCA6416A, INA226, PCA9548, 전원 장치 자리)과 선의 느린 상승, 전송 기록기를 묶고 AXI 접근을 파이프로 받는 Verilator 시험대
// The wrapper and the chip are the real Verilog (tb_i2c.v). One command per line on stdin, one answer per line on stdout:
//   W <addr> <data>          AXI write, then the clocks one access of the board's Python takes (+acc)      -> 0
//   R <addr>                 AXI read                                                                      -> value
//   T <clocks>               let time pass                                                                 -> 0
//   N                        clock count                                                                   -> count
//   L <chan> <a7> <hex|-> <n>  a transfer of the board's Linux on channel chan (-1: before the switch), with the
//                            channel memory of the kernel's switch driver (pca954x: it writes the switch only when
//                            the wanted channel is not the one it chose last)                              -> hex | NACK | BUSY
//   F <name> <value>         plant a fault: swch (switch register), sda (1: a part holds SDA low), gone (1: the EEPROM
//                            does not answer), flip (byte address of the EEPROM read with bit 0 wrong), vbus (register 2)
//   Q                        end: summary lines go to the log file
// Log lines (+log): X <clock> <S|R> <bytes, each hex + A or N> <P|R>, V <text> (a rule of a part broken), M <name> <ns>, C <name> <count>
#include "Vtb_i2c.h"
#include "Vtb_i2c__Dpi.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <vector>
double sc_time_stamp() { return 0; }
static Vtb_i2c *d;
static FILE *lg;
static int64_t cyc = 0;                       // clocks of 20 ns
static int rise_ck = 20, tvd = 45, acc = 300; // slow rise of a released line, the parts' SCL fall to SDA (900 ns, the limit of the data sheets), one access of the board's Python

// ---- AXI: one access at a time
static unsigned q_op = 0, q_addr = 0, q_data = 0, q_ans = 0;
static bool q_busy = false;
void host_poll(unsigned int *op, unsigned int *addr, unsigned int *data) { *op = q_op; *addr = q_addr; *data = q_data; q_op = 0; }
void host_done(unsigned int data) { q_ans = data; q_busy = false; }

static void viol(const std::string &s) { fprintf(lg, "V %lld %s\n", (long long)cyc, s.c_str()); }
static std::string hx(int v) { char b[8]; snprintf(b, sizeof b, "%02x", v & 255); return b; }

// ---- the parts
struct Part {
    int chan;                                  // -1: on the bus before the switch
    explicit Part(int c) : chan(c) {}
    virtual ~Part() {}
    virtual bool mine(int a7) = 0;
    virtual bool wr(int idx, int a7, int v) = 0;   // byte idx of a write; true: ACK
    virtual int rd() = 0;
    virtual void stop() {}
};
struct Eeprom : Part {                         // ST M24C08: four blocks of 256 bytes at 0x54 to 0x57, one counter over the 1,024 bytes
    uint8_t m[1024]; int p = 0; bool gone = false; int flip = -1;
    explicit Eeprom(unsigned seed) : Part(0) { uint32_t x = seed | 1; for (auto &b : m) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; b = x >> 11; } }
    bool mine(int a) override { return !gone && (a & 0x7C) == 0x54; }
    bool wr(int i, int a, int v) override { if (i == 0) p = (a & 3) << 8 | v; else viol("EEPROM data write " + hx(v)); return true; }
    int rd() override { int v = m[p] ^ (p == flip); p = (p + 1) & 1023; return v; }
};
struct Tca : Part {                            // TI TCA6416A: command byte, registers in pairs
    uint8_t r[8] = {0xA5, 0x3C, 0xFF, 0xFF, 0, 0, 0xFF, 0xFF}; int c = 0;
    Tca() : Part(-1) {}
    bool mine(int a) override { return a == 0x20; }
    bool wr(int i, int, int v) override { if (i == 0) c = v & 7; else viol("TCA6416A register " + std::to_string(c) + " written " + hx(v)); return true; }
    int rd() override { int v = r[c]; c ^= 1; return v; }
};
struct Ina : Part {                            // TI INA226: pointer, 16-bit registers
    std::map<int, int> r{{0, 0x4127}, {1, 0x0321}, {2, 0x2587}, {3, 0}, {4, 0}, {5, 0}, {6, 0}, {7, 0}, {0xFE, 0x5449}, {0xFF, 0x2260}};
    int p = 0, k = 0;
    Ina() : Part(3) {}
    bool mine(int a) override { return a == 0x40; }
    bool wr(int i, int, int v) override { if (i == 0) { p = v; k = 0; } else viol("INA226 register " + hx(p) + " written " + hx(v)); return true; }
    int rd() override { int v = r.count(p) ? r[p] : 0xFFFF; v = k ? v & 255 : v >> 8; k ^= 1; return v; }
    void stop() override { k = 0; }
};
struct Pmbus : Part {                          // stands for the two IRPS5401 (0x43, 0x44, and their I2C addresses 0x13, 0x14): nobody may talk to them
    Pmbus() : Part(2) {}
    bool mine(int a) override { return a == 0x43 || a == 0x44 || a == 0x13 || a == 0x14; }
    bool wr(int, int a, int v) override { viol("power device " + hx(a) + " written " + hx(v)); return true; }
    int rd() override { viol("power device read"); return 0; }
};
struct Mux : Part {                            // TI TCA9548A / NXP PCA9548: one register, a new value works after the STOP
    int reg = 0, next = 0;
    Mux() : Part(-1) {}
    bool mine(int a) override { return a == 0x74; }
    bool wr(int, int, int v) override { next = v; return true; }
    int rd() override { return reg; }
    void stop() override { if (next != reg && (next & 4)) viol("switch channel 2 chosen"); reg = next; }
};
static Eeprom ee(20261227); static Tca tca; static Ina ina; static Pmbus pm; static Mux mux;
static std::vector<Part *> parts{&ee, &tca, &ina, &pm, &mux};
static Part *find(int a7) { for (auto p : parts) if (p->mine(a7) && (p->chan < 0 || (mux.reg >> p->chan & 1))) return p; return nullptr; }

// ---- the target side of the bus, driven by the wire levels
static int s_st = 0, s_bit = 0, s_idx = 0, s_a7 = 0, s_out = 0; static unsigned s_sh = 0; static bool s_rd = false, s_mack = false; static Part *s_p = nullptr;
static bool pull = false, pull_next = false; static int64_t pull_at = -1; static bool sda_stuck = false;
static void sched(bool low) { pull_next = low; pull_at = cyc + tvd; }
static void s_start() { if (s_p) s_p->stop(); s_st = 1; s_bit = 0; s_sh = 0; s_idx = 0; s_p = nullptr; }
static void s_stop() { for (auto p : parts) p->stop(); s_st = 0; s_p = nullptr; pull = false; pull_at = -1; }
static void s_rise(int sda) {
    if (s_st == 1 || s_st == 2) { if (s_bit < 8) s_sh = s_sh << 1 | sda; s_bit++; }
    else if (s_st == 3) { if (s_bit == 8) s_mack = !sda; s_bit++; }
}
static void s_fall() {
    if (s_st == 1) {
        if (s_bit == 8) { s_a7 = s_sh >> 1 & 127; s_rd = s_sh & 1; s_p = find(s_a7); sched(s_p != nullptr); }
        else if (s_bit == 9) {
            if (!s_p) { s_st = 4; sched(false); }
            else if (s_rd) { s_st = 3; s_bit = 0; s_out = s_p->rd(); sched(!(s_out >> 7 & 1)); }
            else { s_st = 2; s_bit = 0; s_sh = 0; sched(false); }
        }
    } else if (s_st == 2) {
        if (s_bit == 8) sched(s_p->wr(s_idx++, s_a7, s_sh & 255));
        else if (s_bit == 9) { s_bit = 0; s_sh = 0; sched(false); }
    } else if (s_st == 3) {
        if (s_bit < 8) sched(!(s_out >> (7 - s_bit) & 1));
        else if (s_bit == 8) sched(false);
        else if (s_mack) { s_bit = 0; s_out = s_p->rd(); sched(!(s_out >> 7 & 1)); }
        else { s_st = 4; sched(false); }
    }
}

// ---- the monitor: every transfer on the wires, and the shortest times (UM10204 names), independent of the parts above
static bool m_in = false, m_rs = false; static int m_bit = 0; static unsigned m_sh = 0; static std::string m_b; static int64_t m_t0 = 0;
static int64_t t_rise = -1, t_fall = -1, t_start = -1, t_stop = -1, t_sda = -1; static bool first_fall = false;
static std::map<std::string, int64_t> tm_min; static std::map<std::string, int64_t> cnt;
static void lo(const char *n, int64_t v) { auto i = tm_min.find(n); if (i == tm_min.end() || v < i->second) tm_min[n] = v; }
static void m_end(char e) { fprintf(lg, "X %lld %c%s %c%s\n", (long long)m_t0, m_rs ? 'R' : 'S', m_b.c_str(), e, m_bit != 1 ? " PARTIAL" : ""); cnt["transfers"]++; }
static void mon(int scl, int sda, int oscl, int osda) {
    if (scl && oscl && sda != osda) {
        if (!sda) {                                     // START
            if (m_in) { m_end('R'); lo("tSU;STA", cyc - t_rise); } else if (t_stop >= 0) lo("tBUF", cyc - t_stop);
            m_rs = m_in; m_in = true; m_bit = 0; m_sh = 0; m_b.clear(); m_t0 = cyc; t_start = cyc; first_fall = true; s_start();
        } else {                                        // STOP
            if (m_in) { m_end('P'); lo("tSU;STO", cyc - t_rise); }
            m_in = false; t_stop = cyc; s_stop();
        }
        t_sda = cyc; return;
    }
    if (sda != osda) { t_sda = cyc; if (scl == 0 && oscl == 1) cnt["sda_with_scl_fall"]++; }
    if (scl && !oscl) {
        if (m_in) {
            if (t_fall >= 0) lo("tLOW", cyc - t_fall);
            if (t_rise >= 0 && t_fall > t_start) lo("tSCL", cyc - t_rise);
            lo("tSU;DAT", cyc - t_sda);
            m_sh = m_sh << 1 | sda; if (++m_bit == 9) { m_b += " " + hx(m_sh >> 1) + ((m_sh & 1) ? "N" : "A"); m_bit = 0; m_sh = 0; cnt["bytes"]++; }
        }
        t_rise = cyc; s_rise(sda);
    }
    if (!scl && oscl) {
        if (m_in) { if (first_fall) { lo("tHD;STA", cyc - t_start); first_fall = false; } else lo("tHIGH", cyc - t_rise); }
        t_fall = cyc; s_fall();
    }
}

// ---- one clock: the wires follow the pin buffers of the FPGA and the parts; a released line reads 0 for rise_ck more clocks
static int o_scl = 1, o_sda = 1; static int64_t scl_free = 0, sda_free = 0, scl_low_since = -1;
static void tick() {
    cyc++;
    if (pull_at >= 0 && cyc >= pull_at) { pull = pull_next; pull_at = -1; }
    bool f_scl = !d->scl_t && !d->scl_i, f_sda = !d->sda_t && !d->sda_i;
    if ((!d->scl_t && d->scl_i) || (!d->sda_t && d->sda_i)) cnt["fpga_drives_1"]++;
    if (d->pmod_drive) cnt["pmod_driven_clocks"]++;
    bool p_sda = pull || sda_stuck;
    if (f_scl) scl_free = cyc + rise_ck;
    if (f_sda || p_sda) sda_free = cyc + rise_ck;
    int scl = !(f_scl || cyc < scl_free), sda = !(f_sda || p_sda || cyc < sda_free);
    d->scl_hold = cyc < scl_free; d->sda_hold = p_sda || cyc < sda_free;
    d->clk = 0; d->eval();
    if (d->scl != scl || d->sda != sda) cnt["wire_mismatch"]++;
    d->clk = 1; d->eval();
    if (scl != o_scl || sda != o_sda) mon(scl, sda, o_scl, o_sda);
    if (!scl) { if (scl_low_since < 0) scl_low_since = cyc; int64_t w = cyc - scl_low_since; if (w > cnt["scl_low_max"]) cnt["scl_low_max"] = w; } else scl_low_since = -1;
    o_scl = scl; o_sda = sda;
}

// ---- the board's Linux: whole transfers, not on the wires; refused while the chip is inside a transfer
static int last_chan = -1;
static std::string linux_xfer(int chan, int a7, const std::vector<int> &w, int n) {
    if (m_in || !o_scl || !o_sda) { cnt["linux_while_bus_busy"]++; return "BUSY"; }
    cnt["linux_transfers"]++;
    if (chan >= 0 && last_chan != 1 << chan) { mux.reg = mux.next = 1 << chan; last_chan = 1 << chan; }
    Part *p = find(a7); std::string o;
    for (int i = 0; i < 50 * ((int)w.size() + n + 2); i++) tick();       // 1 us a byte (22.5 us in real life)
    if (!p) return "NACK";
    if (a7 == 0x43 || a7 == 0x44) return "0000";                         // Linux may read its power devices
    for (size_t i = 0; i < w.size(); i++) p->wr((int)i, a7, w[i]);
    for (int i = 0; i < n; i++) o += hx(p->rd());
    if (p != &mux) p->stop();
    return o.empty() ? "-" : o;
}

int main(int argc, char **argv) {
    std::string flog = "bus.log";
    for (int i = 1; i < argc; i++) {
        std::string a = argv[i]; size_t e = a.find('=');
        if (a[0] != '+' || e == std::string::npos) continue;
        std::string k = a.substr(1, e - 1), v = a.substr(e + 1);
        if (k == "log") flog = v; else if (k == "rise") rise_ck = atoi(v.c_str()); else if (k == "tvd") tvd = atoi(v.c_str()); else if (k == "acc") acc = atoi(v.c_str());
    }
    lg = fopen(flog.c_str(), "w");
    d = new Vtb_i2c; d->clk = 0; d->scl_hold = 0; d->sda_hold = 0; d->eval();
    for (int i = 0; i < 200; i++) tick();
    char line[4096];
    while (fgets(line, sizeof line, stdin)) {
        char c = line[0];
        if (c == 'W' || c == 'R') {
            unsigned a = 0, v = 0; sscanf(line + 1, "%x %x", &a, &v);
            q_addr = a; q_data = v; q_busy = true; q_op = c == 'W' ? 1 : 2;
            while (q_busy) tick();
            for (int i = 0; i < acc; i++) tick();
            printf("%x\n", c == 'W' ? 0 : q_ans);
        } else if (c == 'T') { long long n = atoll(line + 1); while (n-- > 0) tick(); printf("0\n"); }
        else if (c == 'N') printf("%lld\n", (long long)cyc);
        else if (c == 'L') {
            int ch, n; unsigned a; char h[2048]; std::vector<int> w;
            if (sscanf(line + 1, "%d %x %2047s %d", &ch, &a, h, &n) != 4) { printf("BAD\n"); fflush(stdout); continue; }
            if (h[0] != '-') for (size_t i = 0; i + 1 < strlen(h); i += 2) { unsigned x; sscanf(h + i, "%2x", &x); w.push_back((int)x); }
            printf("%s\n", linux_xfer(ch, (int)a, w, n).c_str());
        } else if (c == 'F') {
            char k[32]; long v = 0; sscanf(line + 1, "%31s %li", k, &v);
            if (!strcmp(k, "swch")) mux.reg = mux.next = (int)v; else if (!strcmp(k, "sda")) sda_stuck = v; else if (!strcmp(k, "gone")) ee.gone = v;
            else if (!strcmp(k, "flip")) ee.flip = (int)v; else if (!strcmp(k, "vbus")) ina.r[2] = (int)v;
            printf("0\n");
        } else if (c == 'Q') break;
        else printf("BAD\n");
        fflush(stdout);
    }
    fprintf(lg, "C switch_at_end %d\n", mux.reg);
    for (auto &m : tm_min) fprintf(lg, "M %s %lld\n", m.first.c_str(), (long long)m.second * 20);
    for (auto &m : cnt) fprintf(lg, "C %s %lld\n", m.first.c_str(), (long long)m.second);
    fprintf(lg, "END %lld\n", (long long)cyc); fclose(lg); delete d; return 0;
}
