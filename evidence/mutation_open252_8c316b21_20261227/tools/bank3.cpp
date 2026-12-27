// 시험이 원본 칩에 주는 입력을 그림자 칩 여러 개(변이마다 하나)에 똑같이 주고, 핀이 원본과 처음 갈라지는 때를 적는 DPI 은행
// Env: SH_IDS numbers of the mutants, "1,4,7-9"; SH_OUT file for the result (appended).
// Copy 0 is the original. At every edge of clk or rst_n: the inputs as the chip's flip-flops see
// them, then the outputs (settled since the last edge) are compared, then the edge. A copy that has
// differed is not run on. Lines: "DIFF <number> <time> <pins: uo uio_out uio_oe, xor>", "REF <time>
// <xor>" when copy 0 differs from the chip of the test bench (then the case says nothing), and at
// the end "END <time> <edges> <copies still equal>".
// bank3: the comparison starts after a rising and then a falling clk edge with rst_n low, so that the
// registers of both edges may start at random values (SH_RAND); before that the pins mean nothing. (bank2 took
// any edge with rst_n low, and its copies started with rst_n low, so without a falling edge of rst_n
// their registers were reset only at the first edge of their own clock.) A copy now gets that edge first.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include "Vsh.h"
#include "verilated.h"

struct Copy { int id; VerilatedContext* c; Vsh* m; };
static std::vector<Copy> v;
static FILE* out;
static long long last_t, edges;
static uint32_t last_in;
static bool ref_bad, was_reset;
static int seen;                                 // clk edges with rst_n low: 1 a rising one, 3 then a falling one

static void add(int id) {
    auto* c = new VerilatedContext;
    const char* r = getenv("SH_RAND");          // 0 or not set: registers start at 0; else a seed
    if (r && atoi(r)) { c->randReset(2); c->randSeed(atoi(r)); }
    auto* m = new Vsh{c, "sh"};
    m->mut_sel = id; m->clk = 0; m->rst_n = 1; m->ena = 0; m->ui_in = 0; m->uio_in = 0;
    m->eval();                                   // the random start values, then the falling edge
    m->rst_n = 0; m->eval();                     // of rst_n that resets the flip-flops of both edges
    v.push_back({id, c, m});
}

static void finish() {
    if (!out) return;
    fprintf(out, "END %lld %lld %zu\n", last_t, edges, v.empty() ? 0 : v.size() - 1);
    fclose(out);
    out = nullptr;
}

static void init() {
    const char* o = getenv("SH_OUT");
    out = fopen(o ? o : "/dev/null", "a");
    if (!out) { fprintf(stderr, "bank: cannot write %s\n", o); exit(2); }
    add(0);
    const char* s = getenv("SH_IDS");
    std::string t = s ? s : "";
    for (char* p = strtok(&t[0], ","); p; p = strtok(nullptr, ",")) {
        int a, b;
        int n = sscanf(p, "%d-%d", &a, &b);
        for (int i = a; i <= (n == 2 ? b : a); i++) add(i);
    }
    atexit(finish);
}

static uint32_t pins(const Vsh* m) { return m->uo_out | m->uio_out << 8 | m->uio_oe << 16; }

extern "C" void sh_step(unsigned char clk, unsigned char rst_n, unsigned char ena, int ui, int uio,
                        int uo, int uioo, int uioe, long long t) {
    VerilatedContext* const bench = Verilated::threadContextp();   // the shadow chips have their own
    if (v.empty()) init();
    uint32_t in = (ui & 255) | (uio & 255) << 8 | (ena & 1) << 16, chip = (uo & 255) | (uioo & 255) << 8 | (uioe & 255) << 16;
    bool upd = in != last_in || edges == 0;
    last_in = in; last_t = t; edges++;
    uint32_t want = 0;
    size_t k = 0;
    for (size_t i = 0; i < v.size(); i++) {
        Vsh* m = v[i].m;
        if (upd) { m->ui_in = ui; m->uio_in = uio; m->ena = ena; m->eval(); }
        uint32_t p = pins(m);
        if (i == 0) {
            want = p;
            if (was_reset && p != chip && !ref_bad) { ref_bad = true; fprintf(out, "REF %lld %06x\n", t, p ^ chip); fflush(out); }
        } else if (was_reset && p != want) {
            fprintf(out, "DIFF %d %lld %06x\n", v[i].id, t, p ^ want); fflush(out);
            delete m; delete v[i].c;
            continue;
        }
        m->clk = clk; m->rst_n = rst_n; m->eval();
        v[k++] = v[i];
    }
    v.resize(k);
    if (!rst_n) seen |= clk ? 1 : seen << 1 & 2;                   // 3: a rising, then a falling edge in reset
    was_reset = seen == 3;
    Verilated::threadContextp(bench);                              // else cocotb looks names up in a shadow chip
}
