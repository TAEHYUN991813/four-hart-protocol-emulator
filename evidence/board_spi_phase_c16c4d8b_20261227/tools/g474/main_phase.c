// G474 의 SPI1(clock phase 0 또는 1, DMA)을 호스트로 써서 칩의 자기 조정 탐색을 시키고, 무작위 쓰기와 읽기 짝을 비교해 세고, 탐색 기록을 찍는 펌웨어
//
// Copy of g474/main_tune.c of the run of 2026-12-26 (selftune). One thing is new: "speed" takes a third number, the clock phase of the SPI unit
// (bit CPHA of SPI1_CR1; RM0440 Rev 9, 42.5.6). 0: a bit is read at the rising clock edge, as before. 1: at the falling edge, half a bit later, and
// MOSI changes at the rising edge. The line "TUNE SPEED" gives the phase as it stands in the register. Nothing else was changed.
//
// From main_autooff2.c (K3b): the same unit, pins and mode (SPI1, mode 0, PA4 = CS as GPIO, PA5 SCK, PA6 MISO, PA7 MOSI),
// the same 48 rounds of a read and a write of what was read. New:
// - fw/spi_device_selftune.pe needs no pause limits; its search starts with the command 0x40 and its record is read in three
//   parts (0x20 p, then a read).
// - Pairs of a write of four random bytes and a read, counted here and printed one by one for a second count.
// - The bytes of a transfer come from DMA1 (channel 1 receives, channel 2 sends), so the 4-byte transmit FIFO never runs dry
//   and SCK does not pause. This is measured: with DWT->CYCCNT every five-byte transfer is timed, and 200 transfers of one byte
//   with CS high for comparison. The shortest and the longest of each kind are printed, because the start and the polling at the
//   end are not the same to the clock every time. Without a pause both differences are 32 bits.
// - The system clock can be changed: 2 N MHz from the 24 MHz crystal (HSE / 6 * N / 2). SCK = 2 N MHz / 2^(BR+1):
//     N 72 = 144 MHz: BR 7 0.5625 MHz, BR 6 1.125, BR 5 2.25, BR 4 4.5      N 48 = 96 MHz: BR 4 3.0 MHz
//   RM0440 Rev 9 and DS12288 Rev 6: VCO = 4 MHz * N, allowed 96 to 344 MHz, so 160 to 300 MHz for N 40 to 75. Up to 150 MHz the
//   regulator stays in range 1 normal mode (reset value). Flash wait states there (RM0440 Table 9): 3 up to 120 MHz, 4 up to 150 MHz.
//   4 are set once and kept, which is more than needed at 96 MHz. A switch to or from more than 80 MHz goes through AHB / 2 for
//   1 us (7.2.7). LPUART1 runs from PCLK1 = the system clock, so its BRR = 256 * f / 115200 is set again (320000 at 144 MHz,
//   213333 at 96 MHz).
// - All pins that share the four lines stay analog until the first "speed".
//
// Commands on the VCP (115200 8N1), one per line; every answer line starts with "TUNE", the last one is "TUNE OK <command>":
//   speed <N> <BR> [phase]    clock and SPI unit on; phase 0 (also if it is left out) or 1
//   search [k]           the search; with k, bit 0 of the first byte written back in round k is wrong on purpose
//   record               the three parts of the record again
//   pairs <n> <seed>     n pairs; up to 2000 of them are printed as "TUNE D <i> <written> <read>"
#include <stdint.h>

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC          0x40021000u
#define RCC_CR       REG(RCC + 0x00)
#define RCC_CFGR     REG(RCC + 0x08)
#define RCC_PLLCFGR  REG(RCC + 0x0C)
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_AHB1ENR  REG(RCC + 0x48)
#define RCC_AHB2ENR  REG(RCC + 0x4C)
#define RCC_APB1ENR2 REG(RCC + 0x5C)
#define RCC_APB2ENR  REG(RCC + 0x60)
#define FLASH_ACR    REG(0x40022000u)
#define GPIOA        0x48000000u
#define GPIOB        0x48000400u
#define G_MODER(p)   REG((p) + 0x00)
#define G_OSPEEDR(p) REG((p) + 0x08)
#define G_PUPDR(p)   REG((p) + 0x0C)
#define G_BSRR(p)    REG((p) + 0x18)
#define G_AFRL(p)    REG((p) + 0x20)
#define SPI1         0x40013000u
#define SPI1_CR1     REG(SPI1 + 0x00)
#define SPI1_CR2     REG(SPI1 + 0x04)
#define SPI1_SR      REG(SPI1 + 0x08)
#define SPI1_DR      (SPI1 + 0x0C)
#define DMA1         0x40020000u
#define DMA1_ISR     REG(DMA1 + 0x00)
#define DMA1_IFCR    REG(DMA1 + 0x04)
#define DMA_CCR(x)   REG(DMA1 + 0x08 + 0x14 * ((x) - 1))
#define DMA_CNDTR(x) REG(DMA1 + 0x0C + 0x14 * ((x) - 1))
#define DMA_CPAR(x)  REG(DMA1 + 0x10 + 0x14 * ((x) - 1))
#define DMA_CMAR(x)  REG(DMA1 + 0x14 + 0x14 * ((x) - 1))
#define DMAMUX_CCR(x) REG(0x40020800u + 4 * ((x) - 1))     // DMAMUX channel x - 1 belongs to DMA1 channel x
#define LPUART1      0x40008000u
#define LPU_CR1      REG(LPUART1 + 0x00)
#define LPU_BRR      REG(LPUART1 + 0x0C)
#define LPU_ISR      REG(LPUART1 + 0x1C)
#define LPU_ICR      REG(LPUART1 + 0x20)
#define LPU_RDR      REG(LPUART1 + 0x24)
#define LPU_TDR      REG(LPUART1 + 0x28)
#define DEMCR        REG(0xE000EDFCu)
#define DWT_CTRL     REG(0xE0001000u)
#define DWT_CYC      REG(0xE0001004u)

#define ROUNDS 48
#define RAW_N  2000                                        // pairs that are kept and printed

static uint32_t mhz = 16;                                  // system clock
static uint32_t bit_cyc;                                   // system clocks per bit of SCK
static uint8_t tx[5], rx[5];
static uint8_t rd[ROUNDS][5], wr[ROUNDS][5];
static uint32_t raw_w[RAW_N], raw_r[RAW_N];
static uint32_t len_min, len_max;                          // shortest and longest transfer, system clocks

// ------------------------------------------------------------------ time, clock, serial port
static void wait_cyc(uint32_t n) { uint32_t t = DWT_CYC; while (DWT_CYC - t < n) { } }
static void wait_us(uint32_t us) { wait_cyc(us * mhz); }

static void clock_set(uint32_t n)                          // 2 n MHz
{
    while ((LPU_CR1 & 1u) && !(LPU_ISR & (1u << 6))) { }   // TC: the last character has left
    LPU_CR1 = 0;
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 1u;       // AHB / 2, HSI16
    while (((RCC_CFGR >> 2) & 3u) != 1u) { }
    RCC_CR &= ~(1u << 24);                                 // PLL off before it is changed
    while (RCC_CR & (1u << 25)) { }
    RCC_PLLCFGR = 3u | (5u << 4) | (n << 8) | (1u << 24);  // HSE 24 MHz, M = 6, N = n, R = 2, PLLREN
    RCC_CR |= 1u << 24;
    while (!(RCC_CR & (1u << 25))) { }
    RCC_CFGR = (RCC_CFGR & ~0xF3u) | (8u << 4) | 3u;       // AHB / 2 for the switch above 80 MHz, SW = PLL
    while (((RCC_CFGR >> 2) & 3u) != 3u) { }
    mhz = 2 * n;
    wait_cyc(2 * mhz);                                     // more than 1 us at AHB / 2
    RCC_CFGR &= ~0xF0u;                                    // AHB / 1
    LPU_BRR = (n * 40000u + 4u) / 9u;                      // 256 * 2 n MHz / 115200, rounded
    LPU_CR1 = (1u << 3) | (1u << 2) | 1u;                  // TE, RE, UE
}

static void putc_(char c) { while (!(LPU_ISR & (1u << 7))) { } LPU_TDR = (uint8_t)c; }
static void puts_(const char *s) { while (*s) putc_(*s++); }
static void putu(uint32_t v) { char b[11]; int n = 0; do { b[n++] = (char)('0' + v % 10); v /= 10; } while (v); while (n) putc_(b[--n]); }
static void puthex(uint32_t v, int digits) { while (digits--) putc_("0123456789abcdef"[(v >> (4 * digits)) & 15]); }
static void bytes(const uint8_t *p, int n) { while (n--) { putc_(' '); puthex(*p++, 2); } }
static void field(const char *name, uint32_t v) { puts_(name); putu(v); }
static void endl(void) { puts_("\r\n"); }

static char line[64];
static void get_line(void)
{
    unsigned n = 0;
    for (;;) {
        if (LPU_ISR & (1u << 3)) LPU_ICR = 1u << 3;        // overrun: a character is lost, the program goes on
        if (!(LPU_ISR & (1u << 5))) continue;
        char c = (char)LPU_RDR;
        if (c == '\r' || c == '\n') { if (n) { line[n] = 0; return; } }
        else if (n < sizeof line - 1) line[n++] = c;
    }
}
static const char *cur;                                    // reading position in the line
static int word(const char *w) { const char *s = line; while (*w) if (*s++ != *w++) return 0; if (*s && *s != ' ') return 0; cur = s; return 1; }
static int number(uint32_t *v)
{
    while (*cur == ' ') cur++;
    if (*cur < '0' || *cur > '9') return 0;
    for (*v = 0; *cur >= '0' && *cur <= '9'; cur++) *v = *v * 10u + (uint32_t)(*cur - '0');
    return 1;
}

// ------------------------------------------------------------------ pins and the SPI unit
static void pin_analog(uint32_t p, int n) { G_PUPDR(p) &= ~(3u << (2 * n)); G_MODER(p) |= 3u << (2 * n); }
static void pins_detach(void)                              // every pin of this board that is wired to one of the four lines
{
    static const uint8_t pa[] = {4, 5, 6, 7, 8, 9, 10, 15}, pb[] = {3, 5, 13};
    for (unsigned i = 0; i < sizeof pa; i++) pin_analog(GPIOA, pa[i]);
    for (unsigned i = 0; i < sizeof pb; i++) pin_analog(GPIOB, pb[i]);
}

static uint32_t transfer(unsigned n, int select)           // n bytes of tx to the chip, the answer in rx; returns the duration in system clocks
{
    if (select) G_BSRR(GPIOA) = 1u << 20;                  // CS low
    wait_us(1);
    DMA_CCR(1) = 0; DMA_CCR(2) = 0;
    DMA1_IFCR = 0xFFu;
    DMA_CPAR(1) = SPI1_DR; DMA_CMAR(1) = (uint32_t)rx; DMA_CNDTR(1) = n;
    DMA_CPAR(2) = SPI1_DR; DMA_CMAR(2) = (uint32_t)tx; DMA_CNDTR(2) = n;
    __asm volatile("dsb" ::: "memory");
    DMA_CCR(1) = (3u << 12) | (1u << 7) | 1u;              // highest priority, MINC, 8 bit, peripheral to memory, EN
    uint32_t t = DWT_CYC;
    DMA_CCR(2) = (2u << 12) | (1u << 7) | (1u << 4) | 1u;  // MINC, 8 bit, memory to peripheral, EN: SCK starts
    while (!(DMA1_ISR & (1u << 1))) { }                    // TCIF1: the last byte has arrived
    while (SPI1_SR & (1u << 7)) { }                        // BSY
    t = DWT_CYC - t;
    __asm volatile("dsb" ::: "memory");
    if (select) { wait_cyc(mhz / 2); G_BSRR(GPIOA) = 1u << 4; }     // CS high 0.5 us after the last fall
    return t;
}

static void timed(unsigned n, int select)                  // a transfer, its duration kept
{
    uint32_t t = transfer(n, select);
    if (t < len_min) len_min = t;
    if (t > len_max) len_max = t;
}
static void len_reset(void) { len_min = 0xFFFFFFFFu; len_max = 0; }
static void len_print(const char *name) { field(name, len_min); field("..", len_max); }

static void cmd5(uint8_t c, uint8_t p) { tx[0] = c; tx[1] = p; tx[2] = tx[3] = tx[4] = 0; timed(5, 1); }

static void speed(uint32_t n, uint32_t br, uint32_t phase)
{
    SPI1_CR1 &= ~(1u << 6);
    clock_set(n);
    bit_cyc = 2u << br;
    RCC_APB2ENR |= 1u << 12;                               // SPI1
    RCC_AHB1ENR |= 1u | (1u << 2);                         // DMA1, DMAMUX1
    (void)RCC_AHB1ENR;
    // Written until it reads back: on the board the first write after the clock of the DMAMUX was switched on was lost, although the
    // enable register had been read in between, and the receiving channel then waited for ever (2026-12-26, DMAMUX_C0CR read 0).
    do { DMAMUX_CCR(1) = 10u; } while (DMAMUX_CCR(1) != 10u);               // SPI1_RX (RM0440 Table 93)
    do { DMAMUX_CCR(2) = 11u; } while (DMAMUX_CCR(2) != 11u);               // SPI1_TX
    G_BSRR(GPIOA) = 1u << 4;                               // CS high before it is an output
    G_AFRL(GPIOA) = (G_AFRL(GPIOA) & ~(0xFFFu << 20)) | (0x555u << 20);     // AF5 on PA5 to PA7
    G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(0x3Fu << 10)) | (0x15u << 10); // PA5 to PA7 medium speed, as in the run of 2026-12-26 over these wires (K3b: very high)
    G_MODER(GPIOA) = (G_MODER(GPIOA) & ~(0xFFu << 8)) | (0xA9u << 8);       // PA4 output, PA5 to PA7 alternate
    RCC_APB2RSTR |= 1u << 12; RCC_APB2RSTR &= ~(1u << 12); // empty FIFOs
    SPI1_CR2 = (7u << 8) | (1u << 12) | 3u;                // 8 bit, RXNE at 8 bits, DMA both ways
    SPI1_CR1 = (1u << 9) | (1u << 8) | (br << 3) | (1u << 2) | phase;       // SSM, SSI, BR, master, clock idle low, CPHA = phase
    SPI1_CR1 |= 1u << 6;                                   // SPE while CS is high: SCK goes to its idle low
    wait_us(100);
}

// ------------------------------------------------------------------ what is done with the chip
static void record(void)
{
    static uint8_t part[3][4];
    for (unsigned p = 0; p < 3; p++) {
        cmd5(0x20, (uint8_t)(p + 1)); wait_us(100);
        cmd5(0x80, 0); wait_us(100);
        for (unsigned i = 0; i < 4; i++) part[p][i] = rx[i + 1];
    }
    for (unsigned p = 0; p < 3; p++) { field("TUNE RECORD ", p + 1); bytes(part[p], 4); endl(); }
}

static void search(int flip)
{
    len_reset();
    cmd5(0x40, 0); wait_us(100);
    for (int k = 0; k < ROUNDS; k++) {                     // nothing is printed inside
        cmd5(0x80, 0);
        for (int i = 0; i < 5; i++) rd[k][i] = rx[i];
        wait_us(100);
        tx[0] = 0x00;
        for (int i = 1; i < 5; i++) tx[i] = rd[k][i];
        if (k == flip) tx[1] ^= 1u;                        // control: one bit goes back wrong
        for (int i = 0; i < 5; i++) wr[k][i] = tx[i];
        timed(5, 1);
        wait_us(100);
    }
    for (int k = 0; k < ROUNDS; k++) { field("TUNE K ", (uint32_t)k); puts_(" R"); bytes(rd[k], 5); puts_(" W"); bytes(wr[k], 5); endl(); }
    record();
}

static uint32_t xorshift(uint32_t *s) { uint32_t x = *s; x ^= x << 13; x ^= x >> 17; x ^= x << 5; return *s = x; }
static uint32_t crc32(uint32_t c, uint32_t v)              // the CRC-32 of zlib, four bytes, most significant first
{
    for (int k = 24; k >= 0; k -= 8) { c ^= (v >> k) & 255u; for (int i = 0; i < 8; i++) c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u))); }
    return c;
}

static void pairs(uint32_t n, uint32_t seed)
{
    uint32_t data = seed, gap = seed ^ 0x9E3779B9u, wrong = 0, bits = 0, late = 0, cmd = 0, cw = 0xFFFFFFFFu, cr = 0xFFFFFFFFu;
    len_reset();
    for (uint32_t i = 0; i < n; i++) {
        uint32_t w = xorshift(&data), r, d;
        tx[0] = 0x00; tx[1] = (uint8_t)(w >> 24); tx[2] = (uint8_t)(w >> 16); tx[3] = (uint8_t)(w >> 8); tx[4] = (uint8_t)w;
        timed(5, 1); wait_us(20); wait_cyc(xorshift(&gap) & 63u);       // at random, so that every phase between the two clocks occurs
        cmd5(0x80, 0);
        r = (uint32_t)rx[1] << 24 | (uint32_t)rx[2] << 16 | (uint32_t)rx[3] << 8 | rx[4];
        cmd += rx[0] != 0;
        d = r ^ w;
        wrong += d != 0;
        late += d != 0 && r == w >> 1;                     // everything one bit late: the first bit read is the last one of the command byte, 0
        for (; d; d &= d - 1u) bits++;
        cw = crc32(cw, w); cr = crc32(cr, r);
        if (i < RAW_N) { raw_w[i] = w; raw_r[i] = r; }
        wait_us(20); wait_cyc(xorshift(&gap) & 63u);
    }
    if (n <= RAW_N) for (uint32_t i = 0; i < n; i++) { field("TUNE D ", i); putc_(' '); puthex(raw_w[i], 8); putc_(' '); puthex(raw_r[i], 8); endl(); }
    field("TUNE PAIRS n=", n); field(" seed=", seed); field(" wrong=", wrong); field(" bits=", bits); field(" late1=", late); field(" cmd=", cmd);
    puts_(" crcw="); puthex(~cw, 8); puts_(" crcr="); puthex(~cr, 8); len_print(" len5="); endl();
}

int main(void)
{
    uint32_t a = 0, b = 0, phase = 0;
    FLASH_ACR = (FLASH_ACR & ~0xFu) | 4u | (1u << 8) | (1u << 9) | (1u << 10);      // 4 wait states, prefetch, caches
    while ((FLASH_ACR & 0xFu) != 4u) { }
    DEMCR |= 1u << 24; DWT_CYC = 0; DWT_CTRL |= 1u;
    RCC_AHB2ENR |= 3u;                                     // GPIOA, GPIOB
    (void)RCC_AHB2ENR;
    pins_detach();
    RCC_CR |= (1u << 8) | (1u << 16);                      // HSI16 for the switch, HSE: 24 MHz crystal X3
    while (!(RCC_CR & (1u << 10)) || !(RCC_CR & (1u << 17))) { }
    RCC_APB1ENR2 |= 1u;                                    // LPUART1, kernel clock PCLK1 (reset value)
    (void)RCC_APB1ENR2;
    G_AFRL(GPIOA) = (G_AFRL(GPIOA) & ~(0xFFu << 8)) | (0xCCu << 8);         // PA2, PA3: AF12
    G_MODER(GPIOA) = (G_MODER(GPIOA) & ~(0xFu << 4)) | (0xAu << 4);
    clock_set(72);
    puts_("\r\nTUNE READY host of spi_device_selftune: speed <N> <BR> [phase], search [k], record, pairs <n> <seed>\r\n");
    for (;;) {
        get_line();
        if (word("speed") && number(&a) && number(&b) && a >= 40 && a <= 75 && b <= 7 && (number(&phase) || (phase = 0, 1)) && phase <= 1) {
            speed(a, b, phase);
            transfer(1, 0);                                // the first one after switching on, not used
            uint32_t r = 1;
            len_reset();
            for (unsigned i = 0; i < 200; i++) { timed(1, 0); wait_us(1); wait_cyc(xorshift(&r) & 255u); }    // CS stays high: the chip does not listen
            field("TUNE SPEED sys_mhz=", mhz); field(" br=", b); field(" khz=", mhz * 1000u / bit_cyc); field(" bit=", bit_cyc); field(" phase=", SPI1_CR1 & 1u); len_print(" len1="); endl();
        } else if (word("search") && bit_cyc) {
            int k = number(&a) ? (int)a : -1;
            search(k);
            puts_("TUNE SEARCH flip="); if (k < 0) puts_("none"); else putu((uint32_t)k);
            len_print(" len5="); endl();
        } else if (word("record") && bit_cyc) {
            record();
        } else if (word("pairs") && bit_cyc && number(&a) && number(&b) && a && b) {
            pairs(a, b);
        } else { puts_("TUNE ERR "); puts_(line); endl(); continue; }
        puts_("TUNE OK "); puts_(line); endl();
    }
}
