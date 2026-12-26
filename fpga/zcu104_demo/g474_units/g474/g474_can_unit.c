// FPGA 칩의 CAN 노드를 STM32G474 의 FDCAN3 로 판정하는 플래시 프로그램: 난수 프레임 목록을 보내면서 받은 프레임을 칩의 목록과 비교하고 오류 코드와 카운터를 답함
/* Commands on the VCP, one a line, one answer line each:
     can <125|250|500>                                              FDCAN3 on the bus: C_CFG ok ... or C_CFG fail: ...
     run <n_tx> <seed_tx> <n_rx> <seed_rx> <gap_us> <limit_ms>      tx: this side's list, rx: the chip's list: C_RUN ...
     cstat                                                          the registers now: C_STAT ...
     coff                                                           FDCAN3 off, every bus pin analog: C_OFF
   TX = PA15 on S2, RX = PA8 on S1, both AF11 (DS12288 table 13). S2 has this driver alone and no pull-up of its own, so PA15
   is push-pull; the FPGA joins S2 and its own transmit pin on S1. RM = RM0440 rev 9. */
#include <stdint.h>

/* ---- the frame lists (can_agent/FRAMES.md). can_agent/frames_on_pc.c compiles this part for the PC, to compare it with can_frames.py */
struct frame { uint32_t ext, id, dlc, d[2]; };      /* d[0]: data bytes 0 to 3, byte 0 in the low bits; d[1]: bytes 4 to 7 */
enum { FROM_CHIP, FROM_G474 };                      /* bit 0 of the identifier: who sends */

static uint32_t xorshift32(uint32_t x) { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return x; }

static void cut_data(struct frame *f)               /* the bytes past the length become 0 */
{
    if (f->dlc < 4) { f->d[0] &= (1u << (8 * f->dlc)) - 1; f->d[1] = 0; }
    else if (f->dlc < 8) f->d[1] &= (1u << (8 * (f->dlc - 4))) - 1;
}

static void next_frame(uint32_t *x, uint32_t from, struct frame *f)
{
    uint32_t a = xorshift32(*x), b = xorshift32(a);
    f->ext = a & 1;
    f->dlc = (a >> 8) % 9u;
    f->id = (b & (f->ext ? 0x1FFFFFFEu : 0x7FEu)) | from;
    f->d[0] = xorshift32(b);
    f->d[1] = *x = xorshift32(f->d[0]);
    cut_data(f);
}

#ifndef FRAMES_ON_PC
#include "common.h"

/* ---- FDCAN3 (RM 2.2 table 3; offsets and bits 44.4) */
#define FD(off) REG(0x40006C00u + (off))
#define CCCR   FD(0x18)     /* 44.4.6: INIT 0, CCE 1, DAR 6, FDOE 8 */
#define NBTP   FD(0x1C)     /* 44.4.7: NSJW 31:25, NBRP 24:16, NTSEG1 15:8, NTSEG2 6:0, each the value - 1 */
#define ECR    FD(0x40)     /* 44.4.12: TEC 7:0, REC 14:8, RP 15 (REC has reached 128) */
#define PSR    FD(0x44)     /* 44.4.13: LEC 2:0 (a read sets it to 7), ACT 4:3, BO 7 */
#define IR     FD(0x50)     /* 44.4.15: RF0L 2, a 1 written clears the flag */
#define RXGFC  FD(0x80)     /* 44.4.19 */
#define RXF0S  FD(0x90)     /* 44.4.22: F0FL 3:0, F0GI 9:8 */
#define RXF0A  FD(0x94)     /* 44.4.23 */
#define TXBC   FD(0xC0)     /* 44.4.26: TFQM 24 */
#define TXFQS  FD(0xC4)     /* 44.4.27: TFQPI 17:16 */
#define TXBRP  FD(0xC8)     /* 44.4.28 */
#define TXBAR  FD(0xCC)     /* 44.4.29 */
#define TXBCR  FD(0xD0)     /* 44.4.30 */
#define TXBTO  FD(0xD4)     /* 44.4.31 */
#define TXBCF  FD(0xD8)     /* 44.4.32 */
#define CKDIV  REG(0x40006500u)                     /* 44.4.37, one for the three FDCAN; 0 after reset: kernel clock / 1 */
#define FDCAN_BIT (1u << 25)                        /* FDCANEN and FDCANRST: 7.4.17, 7.4.11 */
/* message RAM: 212 words for each FDCAN, element k of a section at 18 words x k (2.2 table 3, 44.3.6) */
#define MSGRAM ((volatile uint32_t *)(0x4000A400u + 2u * 0x350u))
#define RX0(k) (MSGRAM + 0x0B0u / 4 + 18u * (k))
#define TXB(k) (MSGRAM + 0x278u / 4 + 18u * (k))

#define TAIL_US 20000u                              /* listened after both lists are done: a frame too many shows here */

static uint32_t kbit_now;                           /* 0: FDCAN3 is off */
static uint32_t bad_el[4];                          /* the element of the first frame that differed in the last run */

static void answer(const char *s) { puts_(s); endl(); }
static void field(const char *name, uint32_t v) { putc_(' '); puts_(name); putc_('='); putu(v); }
static void field_x(const char *name, uint32_t v) { putc_(' '); puts_(name); putc_('='); puthex(v, 8); }

static int wait_bits(volatile uint32_t *r, uint32_t mask, uint32_t want, uint32_t us)   /* 1: seen within us */
{
    uint32_t t = cyc();
    while ((*r & mask) != want) if (cyc() - t > US_CYC(us)) return 0;
    return 1;
}

static void can_stop(void)
{
    if (kbit_now) { CCCR |= 1u; (void)wait_bits(&CCCR, 1u, 1u, 1000); }     /* INIT: TX goes recessive (44.3.4) */
    kbit_now = 0;
    bus_pins_detach();
}

static void registers(void)
{
    field_x("CCCR", CCCR); field_x("NBTP", NBTP); field_x("RXGFC", RXGFC); field_x("TXBC", TXBC); field_x("CKDIV", CKDIV);
    field_x("CCIPR", RCC_CCIPR); field_x("PSR", PSR); field_x("ECR", ECR); field_x("IR", IR); field_x("RXF0S", RXF0S); field_x("TXBRP", TXBRP);
}

static void cmd_can(const char *s)
{
    uint32_t kbit, t;
    if (!parse_u(&s, &kbit, 10) || (kbit != 125 && kbit != 250 && kbit != 500)) { answer("C_CFG fail: 125, 250 or 500 kbit/s"); return; }
    can_stop();
    RCC_APB1ENR1 |= FDCAN_BIT;
    (void)RCC_APB1ENR1;
    RCC_APB1RSTR1 |= FDCAN_BIT;
    (void)RCC_APB1RSTR1;
    RCC_APB1RSTR1 &= ~FDCAN_BIT;
    RCC_CCIPR &= ~(3u << 24);                       /* FDCANSEL 00: HSE, 24 MHz (7.4.26) */
    CCCR = 1u;                                      /* INIT, already 1 after the reset */
    if (!wait_bits(&CCCR, 1u, 1u, 1000)) { answer("C_CFG fail: INIT does not set"); return; }
    CCCR = 3u;                                      /* INIT, CCE; DAR 0: automatic retransmission; FDOE 0: classic frames; MON, ASM, TEST 0 */
    NBTP = (3u << 25) | ((1500u / kbit - 1u) << 16) | (10u << 8) | 3u;     /* 1 + 11 + 4 = 16 time quanta, SJW 4: sample at 12/16 = 75 % (44.3.3) */
    RXGFC = 0;                                      /* no filter element; ANFS, ANFE 00: every frame into FIFO 0; F0OM 0: a full FIFO keeps the old ones */
    TXBC = 1u << 24;                                /* Tx queue: a pending frame may be cancelled there, not in FIFO mode (44.3.6) */
    for (int i = 0; i < 212; i++) MSGRAM[i] = 0;
    IR = 0xFFFFFFFFu;
    pin_od(GPIOA, 15, 0); pin_af(GPIOA, 15, 11); pin_mode(GPIOA, 15, 2);   /* TX is recessive (high) while INIT is set: no edge on S2 */
    pin_af(GPIOA, 8, 11); pin_mode(GPIOA, 8, 2);
    kbit_now = kbit;
    CCCR = 0;                                       /* CCE clears with INIT (44.3.4) */
    if (!wait_bits(&CCCR, 1u, 0u, 1000)) { can_stop(); answer("C_CFG fail: INIT does not clear"); return; }
    for (t = cyc(); !(PSR & (3u << 3)); )           /* ACT 00: still waiting for 11 recessive bits */
        if (cyc() - t > US_CYC(10000)) { can_stop(); answer("C_CFG fail: no 11 recessive bits on S1 in 10 ms"); return; }
    puts_("C_CFG ok"); field("kbit", kbit); registers(); endl();
}

/* time of a run in us: the cycle counter wraps every 29.8 s, but it is read in every round */
static uint32_t ck_last, ck_us;
static void clock_start(void) { ck_last = cyc(); ck_us = 0; }
static uint32_t clock_us(void)
{
    uint32_t us = (cyc() - ck_last) / US_CYC(1);
    ck_last += US_CYC(us);
    return ck_us += us;
}

/* the bits that decide an arbitration, first bit first, the smaller number wins (Bosch CAN 2.0, 3.1.1): identifier, RTR 0, IDE 0,
   or base identifier, SRR 1, IDE 1, the other 18 bits, RTR 0 */
static uint32_t order(const struct frame *f)
{
    return f->ext ? (f->id >> 18) << 21 | 3u << 19 | (f->id & 0x3FFFFu) << 1 : f->id << 21;
}

static void send(uint32_t k, const struct frame *f)
{
    volatile uint32_t *e = TXB(k);                  /* 44.3.9: XTD 30, ID 28:0 (11 bits: 28:18); DLC 19:16; the data */
    e[0] = f->ext ? (1u << 30) | f->id : f->id << 18;
    e[1] = f->dlc << 16;
    e[2] = f->d[0];
    e[3] = f->d[1];
    TXBAR = 1u << k;
    (void)wait_bits(&TXBTO, 1u << k, 0, 10);        /* 44.4.31: the request clears it, but no delay is given; an old 1 would count as sent */
}

static void received(uint32_t k, struct frame *f)
{
    const volatile uint32_t *e = RX0(k);            /* 44.3.8: XTD 30, RTR 29, ID 28:0; DLC 19:16, FDF 21; the data */
    uint32_t r0 = e[0], r1 = e[1];
    f->ext = (r0 >> 30) & 1;
    f->id = f->ext ? r0 & 0x1FFFFFFFu : (r0 >> 18) & 0x7FFu;
    f->dlc = ((r1 >> 16) & 15u) | ((r0 >> 29) & 1u) << 4 | ((r1 >> 21) & 1u) << 5;     /* a remote or an FD frame equals none of the list */
    f->d[0] = e[2];
    f->d[1] = e[3];
    cut_data(f);
}

static int same(const struct frame *a, const struct frame *b)
{
    return a->ext == b->ext && a->id == b->id && a->dlc == b->dlc && a->d[0] == b->d[0] && a->d[1] == b->d[1];
}

/* Sends this side's list, one frame at a time, at least gap_us from the end of one to the request of the next; compares what
   comes in with the chip's list, in order. Ends TAIL_US after both lists are done, at the limit, or at bus off (nothing
   moves after that: the hardware sets INIT, 44.4.13). rx: frames compared, rx_extra: frames past the end of the list;
   lost: times that RF0L was seen (FIFO 0 was full); lec: bit k for error code k, 1 stuff, 2 form, 3 ack, 4 bit1, 5 bit0,
   6 crc; us: until both lists were done, else until the end. first_low, first_high: frames of the chip that came while a frame
   of this side was waiting, so the chip's went first, by the order of the two: high would be an arbitration won by the wrong one. */
static void cmd_run(const char *s)
{
    uint32_t a[6], x_tx, x_rx, k, t, end = 0, last = 0, pend = 0;
    uint32_t tx_ok = 0, rx = 0, rx_bad = 0, first_bad = 0, rx_extra = 0, lost = 0, lec = 0, tec_max = 0, rec_max = 0, busoff = 0;
    uint32_t mine = 0, first_low = 0, first_high = 0;
    int done = 0;
    struct frame f, want;
    for (k = 0; k < 6; k++) if (!parse_u(&s, &a[k], 10)) { answer("C_RUN fail: run <n_tx> <seed_tx> <n_rx> <seed_rx> <gap_us> <limit_ms>"); return; }
    if (a[5] > 3600000u) { answer("C_RUN fail: limit_ms is at most 3600000"); return; }
    if (!kbit_now) { answer("C_RUN fail: FDCAN3 is off, first can <kbit/s>"); return; }
    x_tx = a[1] ? a[1] : 1;                         /* xorshift32 stays at 0 */
    x_rx = a[3] ? a[3] : 1;
    for (k = 0; k < 4; k++) bad_el[k] = 0;
    for (k = 0; k < 3; k++) if (RXF0S & 15u) RXF0A = (RXF0S >> 8) & 3u;     /* start with an empty FIFO 0 */
    IR = 0xFFFFFFFFu;
    (void)PSR;
    clock_start();
    for (;;) {
        uint32_t p = PSR, e = ECR, r = (e >> 15) & 1u ? 128u : (e >> 8) & 0x7Fu;
        t = clock_us();
        if ((p & 7u) != 0 && (p & 7u) != 7u) lec |= 1u << (p & 7u);
        if ((e & 0xFFu) > tec_max) tec_max = e & 0xFFu;
        if (r > rec_max) rec_max = r;
        if (IR & (1u << 2)) { IR = 1u << 2; lost++; }
        if (RXF0S & 15u) {
            k = (RXF0S >> 8) & 3u;
            received(k, &f);
            if (pend && !(TXBTO & pend)) { if (order(&f) < mine) first_low++; else first_high++; }
            if (rx < a[2]) {
                next_frame(&x_rx, FROM_CHIP, &want);
                if (!same(&f, &want)) {
                    if (!rx_bad++) { first_bad = rx; for (int i = 0; i < 4; i++) bad_el[i] = RX0(k)[i]; }
                }
                rx++;
            } else rx_extra++;
            RXF0A = k;
        }
        if (pend && (TXBTO & pend)) { tx_ok++; pend = 0; last = t; }
        if (!pend && tx_ok < a[0] && (tx_ok == 0 || t - last >= a[4])) {
            next_frame(&x_tx, FROM_G474, &f);
            k = (TXFQS >> 16) & 3u;
            pend = 1u << k;
            mine = order(&f);
            send(k, &f);
        }
        if (!done && tx_ok == a[0] && rx == a[2]) { done = 1; end = t; }
        if (done && t - end >= TAIL_US) break;
        if (p & (1u << 7)) { busoff = 1; break; }
        if (t >= a[5] * 1000u) break;
    }
    if (pend && !busoff) {                          /* a frame still on its way: take it back; one that is on the bus ends first */
        TXBCR = pend;
        (void)wait_bits(&TXBCF, pend, pend, 10000);
        if (TXBTO & pend) tx_ok++;
    }
    puts_("C_RUN"); field("tx_ok", tx_ok); field("tx_left", a[0] - tx_ok); field("rx", rx); field("rx_bad", rx_bad);
    puts_(" first_bad="); if (rx_bad) putu(first_bad); else puts_("-1");
    field("rx_extra", rx_extra); field("lost", lost); puts_(" lec=0x"); puthex(lec, 2);
    field("tec_max", tec_max); field("rec_max", rec_max); field("busoff", busoff); field("us", done ? end : t);
    field("first_low", first_low); field("first_high", first_high); endl();
}

static void cmd_stat(void)
{
    puts_("C_STAT"); field("kbit", kbit_now);
    if (kbit_now) registers();
    puts_(" first_bad_element=");
    for (int i = 0; i < 4; i++) { puthex(bad_el[i], 8); putc_(i < 3 ? ',' : ' '); }
    endl();
}

int main(void)
{
    sys_init();
    answer("C_BOOT g474_can_unit");
    for (;;) {
        line_wait();
        const char *s = skip_sp(line_take());
        if (word_is(s, "can")) cmd_can(next_word(s));
        else if (word_is(s, "run")) cmd_run(next_word(s));
        else if (word_is(s, "cstat")) cmd_stat();
        else if (word_is(s, "coff")) { can_stop(); answer("C_OFF"); }
        else answer("C_ERR unknown command");
    }
}
#endif
