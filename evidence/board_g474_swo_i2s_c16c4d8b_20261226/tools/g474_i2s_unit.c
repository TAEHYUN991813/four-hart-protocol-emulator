// NUCLEO-G474RE 의 SAI1 두 블록을 I2S controller 송신기로 두고(블록 B = SCK 를 PB3/S3 에, 블록 A = WS 를 PA9/S0, SD 를 PA10/S1 에) 시드에서 만든 stereo frame 을 칩 target 수신기로 보내며 underrun 을 세어 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build.sh i2s (g474_flash.ld). VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 *
 * Pins (DS12288 Rev 6, Table 13 "Alternate function"): PB3 AF14 = SAI1_SCK_B (S3), PA9 AF14 = SAI1_FS_A (S0),
 * PA10 AF14 = SAI1_SD_A (S1). PA15 and PA5 (S2) have no SAI1 function; FS_B is only on PA4 (S3, the line of SCK_B), SCK_A only
 * on PA8 (S1, the line of SD_A). So the clock comes from block B and WS and SD from block A, and both blocks are asynchronous
 * masters with the same divider: a block in synchronous mode releases its FS and SCK pins (RM0440 43.4.4), so block A could not
 * drive FS_A that way. Block B sends no data (its SD_B is on no line); a master transmitter makes its bit clock as soon as it is
 * enabled, also with an empty FIFO (RM0440 43.4.3). PA8 (SCK_A) stays analog. Block A needs a pin for its own clock all the same:
 * with no pin in the function SAI1_SCK_A it does not run (seen on this board on 2026-12-26: FS_A stays high and the FIFO stays
 * full, while block B, whose clock has a pin, runs). So SCK_A goes to PB10 (AF14, Arduino D6), which has no wire on this bench.
 * Every other pin of S0..S3 stays analog.
 *
 * Both blocks (RM0440 43.6.1 to 43.6.4): master transmitter, free protocol, 16-bit data, CKSTR = 1 (signals change on the
 * falling edge of SCK, the receiver samples on the rising edge, as UM11732 3.1 wants), MSB first, NODIV = 0 with OSR and MCKDIV
 * from the format table (43.4.8: F_SCK = F_ker x (FRL + 1) / (MCKDIV x (OSR + 1) x 256)), FRL + 1 = 32 or 64 (a power of two,
 * as NODIV = 0 needs), FSDEF = 1 (start of frame and channel side), FSPOL = 0 (FS low = slot 0 = left, UM11732 3.2), FSOFF = 1
 * (FS one bit before slot 0: WS changes one clock before the MSB), FSALL = half the frame, two slots of 16 or 32 bits, both on.
 * Kernel clock: SAI1SEL = 00, the system clock of 144 MHz (RM0440 7.4.26); the PLL of common.h is not touched.
 *
 * Frame k (seed s): left word L = (s >> 16) + k (16 bits), right word R = word_r(s, L). The board checks each stored frame by
 * R = word_r(s, L) and consecutive frames by L + 1.
 *
 * Commands:
 *   wserve <fmt 0..4> <seed hex> <max_ms> <fspol 0|1>
 *        -> W_SERVE ms= fmt= sck_hz= fs_hz= fspol= frames= words= udr= wck_a= wck_b= first_l= last_l= stop_to=
 *   wstat -> W_STAT acr1=0x.. asr=0x.. bcr1=0x.. bsr=0x.. on=        woff -> SAI1 reset, pins analog, W_OFF ok
 * Every wait has a limit. No 64-bit arithmetic.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* GPIO bit set/reset (RM0440 9.4.7) */
#define G_BSRR(p)    REG((p) + 0x18)
/* SAI1 (RM0440 2.2.2 memory map: 0x4001 5400; registers 43.6.1 to 43.6.16, block B 0x20 above block A) */
#define SAI1     0x40015400u
#define SA_CR1   REG(SAI1 + 0x04)
#define SA_CR2   REG(SAI1 + 0x08)
#define SA_FRCR  REG(SAI1 + 0x0C)
#define SA_SLOTR REG(SAI1 + 0x10)
#define SA_IM    REG(SAI1 + 0x14)
#define SA_SR    REG(SAI1 + 0x18)
#define SA_CLRFR REG(SAI1 + 0x1C)
#define SA_DR    REG(SAI1 + 0x20)
#define SB_CR1   REG(SAI1 + 0x24)
#define SB_CR2   REG(SAI1 + 0x28)
#define SB_FRCR  REG(SAI1 + 0x2C)
#define SB_SLOTR REG(SAI1 + 0x30)
#define SB_IM    REG(SAI1 + 0x34)
#define SB_SR    REG(SAI1 + 0x38)
#define SB_CLRFR REG(SAI1 + 0x3C)
/* CR1 (43.6.1): MODE 1:0 = 00 master transmitter, PRTCFG 3:2 = 00 free, DS 7:5 = 100 16 bits, CKSTR 9, SYNCEN 11:10 = 00,
   SAIEN 16, NODIV 19 = 0, MCKDIV 25:20, OSR 26 */
#define CR1_DS16   (4u << 5)
#define CR1_CKSTR  (1u << 9)
#define CR1_SAIEN  (1u << 16)
/* CR2 (43.6.2): FFLUSH 3 */
#define CR2_FFLUSH (1u << 3)
/* FRCR (43.6.3): FRL 7:0, FSALL 14:8, FSDEF 16, FSPOL 17, FSOFF 18 */
#define FRCR_FSDEF (1u << 16)
#define FRCR_FSPOL (1u << 17)
#define FRCR_FSOFF (1u << 18)
/* SR (43.6.6): OVRUDR 0, WCKCFG 2, FLVL 18:16 (101 = full) */
#define SR_OVRUDR  (1u << 0)
#define SR_WCKCFG  (1u << 2)
#define SR_FLVL(s) (((s) >> 16) & 7u)

/* formats: MCKDIV, OSR, FRL, SLOTSZ (01 16-bit, 10 32-bit slots), SCK and fs in Hz (144 MHz x (FRL + 1) / (MCKDIV x (OSR + 1) x 256)) */
struct fmt { uint8_t mckdiv, osr, frl, slotsz; uint32_t sck, fs; };
static const struct fmt FMT[5] = {
    /* 0: 500 kHz, 16-bit slots, fs 15625 */
    {18, 1, 31, 1, 500000u, 15625u},
    /* 1: 1 MHz, 32-bit slots (16 data bits, then 16 zeros), fs 15625 */
    {36, 0, 63, 2, 1000000u, 15625u},
    /* 2: 1 MHz, 16-bit slots, fs 31250 */
    {18, 0, 31, 1, 1000000u, 31250u},
    /* 3: 2 MHz, 32-bit slots, fs 31250 */
    {18, 0, 63, 2, 2000000u, 31250u},
    /* 4: 4 MHz, 32-bit slots, fs 62500: faster than the chip's receiver (docs/i2s.md, Limits: SCK period 400 ns or longer) */
    {9, 0, 63, 2, 4000000u, 62500u},
};

static uint32_t ms, t_last, on;

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v, int d) { puts_(k); puthex(v, d); }

/* right word of a frame: one xorshift32 step of seed + L x 0x9E3779B1, low 16 bits (the board's word_r) */
static uint32_t word_r(uint32_t seed, uint32_t l)
{
    uint32_t x = seed + l * 0x9E3779B1u;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x & 0xFFFFu;
}

static void tick(void)
{
    if (cyc() - t_last >= US_CYC(1000)) { t_last += US_CYC(1000); ms++; }
}

static void all_off(void)
{
    if (RCC_APB2ENR & (1u << 21)) { SA_CR1 = 0; SB_CR1 = 0; }
    bus_pins_detach(); pin_mode(GPIOB, 10, 3);
    /* SAI1RST (7.4.13 bit 21) */
    RCC_APB2RSTR |= 1u << 21; RCC_APB2RSTR &= ~(1u << 21);
    on = 0;
}

static void serve(uint32_t f, uint32_t seed, uint32_t max_ms, uint32_t fspol)
{
    const struct fmt *m = &FMT[f];
    uint32_t cr1, frcr, slotr, frames = 0, words = 0, udr = 0, wck_a, wck_b, stop_to = 0, l = (seed >> 16) & 0xFFFFu, first_l = l, half = 0;
    all_off();
    /* SAI1EN (7.4.19 bit 21); SAI1SEL = 00: system clock (7.4.26 bits 21:20) */
    RCC_APB2ENR |= 1u << 21; (void)RCC_APB2ENR;
    RCC_CCIPR &= ~(3u << 20);
    cr1 = CR1_DS16 | CR1_CKSTR | ((uint32_t)m->mckdiv << 20) | ((uint32_t)m->osr << 26);
    frcr = m->frl | ((uint32_t)((m->frl + 1u) / 2u - 1u) << 8) | FRCR_FSDEF | FRCR_FSOFF | (fspol ? FRCR_FSPOL : 0);
    /* NBSLOT 11:8 = 1 (two slots), SLOTSZ 7:6, FBOFF 0, SLOTEN 31:16 = slots 0 and 1 (43.6.4) */
    slotr = (1u << 8) | ((uint32_t)m->slotsz << 6) | (3u << 16);
    /* everything written with SAIEN = 0 (43.6.1 to 43.6.4) */
    SA_CR1 = cr1; SB_CR1 = cr1;
    SA_FRCR = frcr; SB_FRCR = frcr;
    SA_SLOTR = slotr; SB_SLOTR = slotr;
    SA_IM = 0; SB_IM = 0;
    SA_CR2 = CR2_FFLUSH; SB_CR2 = CR2_FFLUSH;
    SA_CLRFR = 0x7Fu; SB_CLRFR = 0x7Fu;
    /* four frames in block A's FIFO before it starts: FS starts with the first data (43.4.3); data right-aligned (43.4.9) */
    for (int i = 0; i < 4; i++) {
        SA_DR = l; SA_DR = word_r(seed, l);
        l = (l + 1u) & 0xFFFFu; frames++; words += 2;
    }
    /* PB3 SCK_B, PA9 FS_A, PA10 SD_A: AF14 push-pull, low speed, no pull (DS12288 table 13; RM0440 9.4.1 to 9.4.4, 9.4.10) */
    pin_af(GPIOB, 3, 14); pin_af(GPIOA, 9, 14); pin_af(GPIOA, 10, 14);
    /* PB10 SCK_A: no wire there, but block A runs only when its clock has a pin */
    pin_af(GPIOB, 10, 14); pin_od(GPIOB, 10, 0); pin_pull(GPIOB, 10, 0); pin_mode(GPIOB, 10, 2);
    pin_od(GPIOB, 3, 0); pin_od(GPIOA, 9, 0); pin_od(GPIOA, 10, 0);
    G_OSPEEDR(GPIOB) &= ~(3u << 6); G_OSPEEDR(GPIOA) &= ~((3u << 18) | (3u << 20));
    pin_pull(GPIOB, 3, 0); pin_pull(GPIOA, 9, 0); pin_pull(GPIOA, 10, 0);
    pin_mode(GPIOB, 3, 2); pin_mode(GPIOA, 9, 2); pin_mode(GPIOA, 10, 2);
    /* 10 us after the switch from analog to AF before the blocks start (the outputs are driven from SAIEN, OUTDRIV = 0) */
    { uint32_t t0 = cyc(); while (cyc() - t0 < US_CYC(10)) { } }
    on = 1;
    /* block A first, then block B, in two stores in a row: their bit clocks start a few bus clocks apart */
    SA_CR1 = cr1 | CR1_SAIEN;
    SB_CR1 = cr1 | CR1_SAIEN;
    ms = 0; t_last = cyc();
    wck_a = (SA_SR & SR_WCKCFG) ? 1u : 0u;
    wck_b = (SB_SR & SR_WCKCFG) ? 1u : 0u;
    while (ms < max_ms) {
        tick();
        uint32_t s = SA_SR;
        if (s & SR_OVRUDR) { udr++; SA_CLRFR = SR_OVRUDR; }
        if (SR_FLVL(s) != 5u) {
            if (!half) { SA_DR = l; half = 1; }
            else { SA_DR = word_r(seed, l); half = 0; l = (l + 1u) & 0xFFFFu; frames++; }
            words++;
        }
    }
    if (SA_SR & SR_WCKCFG) wck_a = 1u;
    if (SB_SR & SR_WCKCFG) wck_b = 1u;
    /* stop: SCK on S3 held low first (PB3 as output 0), so the chip's receiver stops inside a word and stores nothing more;
       then both blocks off (SAIEN reads 0 at the end of their frame, 43.6.1) */
    G_BSRR(GPIOB) = 1u << (3 + 16);
    pin_mode(GPIOB, 3, 1);
    SA_CR1 = cr1; SB_CR1 = cr1;
    { uint32_t t0 = cyc(); while ((SA_CR1 | SB_CR1) & CR1_SAIEN) { if (cyc() - t0 > US_CYC(10000)) { stop_to = 1; break; } } }
    all_off();
    kv("W_SERVE ms=", ms); kv(" fmt=", f); kv(" sck_hz=", m->sck); kv(" fs_hz=", m->fs); kv(" fspol=", fspol);
    kv(" frames=", frames); kv(" words=", words); kv(" udr=", udr); kv(" wck_a=", wck_a); kv(" wck_b=", wck_b);
    kx(" first_l=0x", first_l, 4); kx(" last_l=0x", (l - 1u) & 0xFFFFu, 4); kv(" stop_to=", stop_to);
    endl();
}

int main(void)
{
    sys_init();
    all_off();
    puts_("W_INIT ok sai1 i2s controller sck_b pb3 fs_a pa9 sd_a pa10, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *ln = skip_sp(line_take()), *a = next_word(ln);
        uint32_t v[4];
        if (word_is(ln, "wserve")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) ||
                v[0] > 4u || v[2] < 1u || v[2] > 120000u || v[3] > 1u) {
                puts_("W_SERVE fail usage: wserve <fmt 0..4> <seed hex> <max_ms 1..120000> <fspol 0|1>"); endl(); continue; }
            serve(v[0], v[1], v[2], v[3]);
        } else if (word_is(ln, "wstat")) {
            uint32_t en = RCC_APB2ENR & (1u << 21);
            kx("W_STAT acr1=0x", en ? SA_CR1 : 0, 8); kx(" asr=0x", en ? SA_SR : 0, 8); kx(" bcr1=0x", en ? SB_CR1 : 0, 8);
            kx(" bsr=0x", en ? SB_SR : 0, 8); kv(" on=", on); endl();
        } else if (word_is(ln, "woff")) {
            all_off(); puts_("W_OFF ok"); endl();
        } else { puts_("W_ERR unknown command"); endl(); }
    }
}
