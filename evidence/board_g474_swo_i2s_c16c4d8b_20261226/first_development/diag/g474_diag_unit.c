// NUCLEO-G474RE 의 SWO(PB3 AF0)와 SAI1(PB3, PA9, PA10 AF14)이 실제로 핀을 움직이는지 자기 입력 레지스터로 세는 진단 프로그램
#include "common.h"
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
#define SAI1 0x40015400u
#define A(o) REG(SAI1 + 0x04u + (o))
#define B(o) REG(SAI1 + 0x24u + (o))
enum { CR1 = 0x00, CR2 = 0x04, FRCR = 0x08, SLOTR = 0x0C, IM = 0x10, SR = 0x14, CLRFR = 0x18, DR = 0x1C };
#define DBGMCU_CR   REG(0xE0042004u)
#define TPIU_CSPSR  REG(0xE0040004u)
#define TPIU_ACPR   REG(0xE0040010u)
#define TPIU_SPPR   REG(0xE00400F0u)
#define TPIU_FFCR   REG(0xE0040304u)
#define TPIU_FFSR   REG(0xE0040300u)
#define ITM_TER     REG(0xE0000E00u)
#define ITM_TPR     REG(0xE0000E40u)
#define ITM_TCR     REG(0xE0000E80u)
#define ITM_LAR     REG(0xE0000FB0u)
#define ITM_P0      REG(0xE0000000u)
static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }
/* edges and levels of PB3, PA9 and PA10 for <us> microseconds, read from the input registers */
struct pins { uint32_t n, e3, e9, e10, h3, h9, h10; };
static void look(struct pins *p, uint32_t us, uint32_t *words, uint32_t *l)
{
    uint32_t t = cyc(), b0 = G_IDR(GPIOB), a0 = G_IDR(GPIOA);
    p->n = p->e3 = p->e9 = p->e10 = p->h3 = p->h9 = p->h10 = 0;
    while (cyc() - t < US_CYC(us)) {
        uint32_t b = G_IDR(GPIOB), a = G_IDR(GPIOA);
        p->n++;
        p->e3 += ((b ^ b0) >> 3) & 1u; p->e9 += ((a ^ a0) >> 9) & 1u; p->e10 += ((a ^ a0) >> 10) & 1u;
        p->h3 += (b >> 3) & 1u; p->h9 += (a >> 9) & 1u; p->h10 += (a >> 10) & 1u;
        b0 = b; a0 = a;
        if (words && ((A(SR) >> 16) & 7u) != 5u) { A(DR) = *l; *l = (*l * 5u + 0x1357u) & 0xFFFFu; (*words)++; }
    }
}
static void show(struct pins *p)
{
    kv(" n=", p->n); kv(" pb3_edges=", p->e3); kv(" pb3_high=", p->h3); kv(" pa9_edges=", p->e9); kv(" pa9_high=", p->h9);
    kv(" pa10_edges=", p->e10); kv(" pa10_high=", p->h10);
}
static void off(void)
{
    bus_pins_detach();
    RCC_APB2RSTR |= 1u << 21; RCC_APB2RSTR &= ~(1u << 21);
    ITM_LAR = 0xC5ACCE55u; ITM_TCR = 0; DBGMCU_CR &= ~(7u << 5);
}
/* dsai <clksel 0..3> <nodiv> <mcken> <mckdiv> <osr> <order 0: DR before SAIEN, 1: after> <gcr sync> */
static void dsai(const uint32_t *v)
{
    struct pins p; uint32_t words = 0, l = 0x5A5A, cr1, sr1, sr2;
    off();
    RCC_APB2ENR |= 1u << 21; (void)RCC_APB2ENR;
    if (v[0] == 1u) RCC_PLLCFGR |= 1u << 20;      /* PLLQEN, Q = 2: 144 MHz */
    if (v[0] == 3u) { RCC_CR |= 1u << 8; while (!(RCC_CR & (1u << 10))) { } }   /* HSI16 */
    RCC_CCIPR = (RCC_CCIPR & ~(3u << 20)) | (v[0] << 20);
    cr1 = (4u << 5) | (1u << 9) | (v[1] << 19) | (v[2] << 27) | (v[3] << 20) | (v[4] << 26);
    A(CR1) = cr1; B(CR1) = cr1;
    A(FRCR) = B(FRCR) = 31u | (15u << 8) | (1u << 16) | (1u << 18);
    A(SLOTR) = B(SLOTR) = (1u << 8) | (1u << 6) | (3u << 16);
    A(CR2) = B(CR2) = 1u << 3; A(CLRFR) = B(CLRFR) = 0x7Fu;
    if (!v[5]) for (int i = 0; i < 8; i++) { A(DR) = l; l = (l * 5u + 0x1357u) & 0xFFFFu; }
    pin_af(GPIOB, 3, 14); pin_af(GPIOA, 9, 14); pin_af(GPIOA, 10, 14);
    pin_od(GPIOB, 3, 0); pin_od(GPIOA, 9, 0); pin_od(GPIOA, 10, 0);
    pin_mode(GPIOB, 3, 2); pin_mode(GPIOA, 9, 2); pin_mode(GPIOA, 10, 2);
    A(CR1) = cr1 | (1u << 16); B(CR1) = cr1 | (1u << 16);
    sr1 = A(SR);
    look(&p, 5000, &words, &l);
    sr2 = A(SR);
    kx("DSAI cr1=0x", A(CR1)); kx(" ccipr=0x", RCC_CCIPR); kx(" pllcfgr=0x", RCC_PLLCFGR); kx(" frcr=0x", A(FRCR)); kx(" slotr=0x", A(SLOTR));
    kx(" sr1=0x", sr1); kx(" sr2=0x", sr2); kx(" bsr=0x", B(SR)); kv(" words=", words); show(&p); endl();
    A(CR1) = cr1; B(CR1) = cr1;
    off();
}
/* dswo <mode 0 NRZ 1 Manchester> <acpr> */
static void dswo(const uint32_t *v)
{
    struct pins p; uint32_t t, sent = 0;
    off();
    TPIU_CSPSR = 1u; TPIU_ACPR = v[1]; TPIU_SPPR = v[0] ? 1u : 2u; TPIU_FFCR = 0x100u;
    DBGMCU_CR = (DBGMCU_CR & ~(7u << 5)) | (1u << 5);
    ITM_LAR = 0xC5ACCE55u; ITM_TCR = (1u << 16) | 1u; ITM_TPR = 0; ITM_TER = 0xFFu;
    t = cyc(); while (cyc() - t < US_CYC(2000)) { }
    pin_od(GPIOB, 3, 0); pin_pull(GPIOB, 3, 0); pin_af(GPIOB, 3, 0); pin_mode(GPIOB, 3, 2);
    for (uint32_t k = 0; k < 8; k++) { t = cyc(); while (!(ITM_P0 & 1u) && cyc() - t < US_CYC(3000)) { } if (ITM_P0 & 1u) { ITM_P0 = 0x55AA3300u + k; sent++; } }
    look(&p, 2000, 0, 0);
    kx("DSWO dbgmcu=0x", DBGMCU_CR); kx(" tcr=0x", ITM_TCR); kx(" ffsr=0x", TPIU_FFSR); kx(" sppr=0x", TPIU_SPPR); kx(" acpr=0x", TPIU_ACPR);
    kv(" sent=", sent); kv(" dhcsr_debugen=", REG(0xE000EDF0u) & 1u); show(&p); endl();
    off();
}
int main(void)
{
    sys_init(); off();
    puts_("DIAG_INIT"); endl();
    for (;;) {
        line_wait();
        const char *ln = skip_sp(line_take()), *a = next_word(ln);
        uint32_t v[6] = {0, 0, 0, 0, 0, 0}; int n = 0;
        while (n < 6 && parse_u(&a, &v[n], 10)) n++;
        if (word_is(ln, "dsai")) dsai(v); else if (word_is(ln, "dswo")) dswo(v); else { puts_("DIAG_ERR"); endl(); }
    }
}
