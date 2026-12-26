// NUCLEO-G474RE 의 USART1 LIN 모드(break 13 bit 송신, LBDF 검출, SWAP)로 칩 LIN slave 에 header 를 보내고 응답·checksum·플래그를 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build_spi.sh (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one answer line a command, CR LF.
 * Pins (DS12288 table 13, AF7 = USART1) with TX and RX swapped (CR2.SWAP): TX on PA10 (S1, push-pull), RX on PA9 (S0).
 * The chip's relay hart copies S1 to S0, so RX sees the G474's own header and the chip's response on one wired-AND line.
 * Every pin of the shared lines is analog at the start, after loff and before a new lin command.
 * Commands:
 *   lin <brr>                                 USART1 in LIN mode (LINEN, LBDL = 11 bits), bit time <brr> periods of PCLK2 = 144 MHz
 *                                             -> L_CFG ok brr=.. cr1=0x.. cr2=0x.. cr3=0x.. isr=0x..
 *   lrecv <fid hex> <n 1..8> <classic 0|1>    break (SBKRQ), 0x55, PID; then reads what the chip publishes; the checksum is checked
 *                                             as classic (1) or enhanced (0, with the PID)
 *                                             -> L_RECV fid= lbdf= fe= fe_other= ne= ore= hdr= got= cs_ok= data=<hex> cs=<hex>
 *   lsend <fid hex> <n 1..8> <classic 0|1> <seed hex>   break, 0x55, PID, n xorshift32 bytes of seed and their checksum, read back
 *                                             -> L_SEND fid= lbdf= fe= fe_other= ne= ore= hdr= echo_bad= data=<hex> cs=<hex>
 *     lbdf: LIN break detections; fe: framing errors (the break frame itself is one, RM0440 Figure 575); fe_other: framing
 *     errors after the first byte without one; hdr: 1 if 0x55 and the PID were read back; got: response bytes read.
 *   lstat                                     -> L_STAT brr=.. cr1=0x.. cr2=0x.. isr=0x..
 *   loff                                      USART1 off, pins analog                                     -> L_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* RCC registers that common.h does not have (RM0440 7.4.13, 7.4.19) */
#define RCC_APB2RSTR REG(RCC + 0x40)
#define RCC_APB2ENR  REG(RCC + 0x60)
/* USART1 (RM0440 2.2.2 memory map 0x4001 3800; registers 40.8.1 to 40.8.13) */
#define USART1 0x40013800u
#define U_CR1  REG(USART1 + 0x00)
#define U_CR2  REG(USART1 + 0x04)
#define U_CR3  REG(USART1 + 0x08)
#define U_BRR  REG(USART1 + 0x0C)
#define U_RQR  REG(USART1 + 0x18)
#define U_ISR  REG(USART1 + 0x1C)
#define U_ICR  REG(USART1 + 0x20)
#define U_RDR  REG(USART1 + 0x24)
#define U_TDR  REG(USART1 + 0x28)
#define CR1_TE     (1u << 3)                             /* 40.8.1; M = 00: 8 data bits (LIN transmission, 40.5.13) */
#define CR1_RE     (1u << 2)
#define CR1_UE     1u
#define CR2_LBDL   (1u << 5)                             /* 40.8.3: 1 = 11-bit break detection */
#define CR2_LINEN  (1u << 14)                            /* LIN mode; STOP and CLKEN stay 0 (40.5.13) */
#define CR2_SWAP   (1u << 15)
#define RQR_SBKRQ  (1u << 1)                             /* 40.8.8 */
#define RQR_RXFRQ  (1u << 3)
#define ISR_FE     (1u << 1)                             /* 40.8.10 (FIFO off); FE, NE, ORE, TC, LBDF have the same places in ICR (40.8.11) */
#define ISR_NE     (1u << 2)
#define ISR_ORE    (1u << 3)
#define ISR_RXNE   (1u << 5)
#define ISR_TC     (1u << 6)
#define ISR_TXE    (1u << 7)
#define ISR_LBDF   (1u << 8)
#define ISR_SBKF   (1u << 18)
#define ISR_TEACK  (1u << 21)
#define ISR_REACK  (1u << 22)

static int lin_on;
static uint8_t rx_v[32], rx_fe[32];

static uint32_t next_x(uint32_t x)                       /* xorshift32, as g474_uart_unit.c; the byte is the low byte of the new x */
{
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }

static void all_off(void)
{
    bus_pins_detach();
    RCC_APB2RSTR |= 1u << 14; RCC_APB2RSTR &= ~(1u << 14);   /* USART1RST (7.4.13) */
    lin_on = 0;
}

static int lin_cfg(uint32_t brr)
{
    all_off();
    RCC_CCIPR &= ~3u;                                    /* USART1SEL = 00: PCLK2 (7.4.26) */
    U_BRR = brr;                                         /* OVER8 = 0: BRR = kernel clocks a bit (40.5.7) */
    U_CR2 = CR2_SWAP | CR2_LINEN | CR2_LBDL;
    U_CR3 = 0;                                           /* SCEN, HDSEL, IREN cleared (40.5.13) */
    U_CR1 = CR1_UE;
    U_CR1 |= CR1_TE | CR1_RE;
    uint32_t t = cyc();
    while ((U_ISR & (ISR_TEACK | ISR_REACK)) != (ISR_TEACK | ISR_REACK)) if (cyc() - t > US_CYC(1000)) return 0;
    pin_od(GPIOA, 10, 0); G_OSPEEDR(GPIOA) = (G_OSPEEDR(GPIOA) & ~(3u << 20)) | (1u << 20);   /* push-pull, medium speed (9.4.2, 9.4.3) */
    pin_af(GPIOA, 10, 7); pin_mode(GPIOA, 10, 2);
    pin_af(GPIOA, 9, 7); pin_mode(GPIOA, 9, 2);
    t = cyc(); while (cyc() - t < US_CYC(2000)) { }      /* the lines settle, the chip slave sees an idle bus */
    lin_on = 1;
    return 1;
}

static uint8_t pid_of(uint32_t fid)                      /* LIN 2.2A 2.3.1.3 */
{
    uint32_t b = fid & 0x3Fu, p0 = (b ^ (b >> 1) ^ (b >> 2) ^ (b >> 4)) & 1u, p1 = ~((b >> 1) ^ (b >> 3) ^ (b >> 4) ^ (b >> 5)) & 1u;
    return (uint8_t)(b | (p0 << 6) | (p1 << 7));
}

static uint8_t checksum(const uint8_t *d, uint32_t n, int classic, uint8_t pid)   /* 2.3.1.5: inverted eight bit sum with carry */
{
    uint32_t s = classic ? 0u : pid;
    for (uint32_t i = 0; i < n; i++) { s += d[i]; if (s >= 256u) s -= 255u; }
    return (uint8_t)(~s & 0xFFu);
}

/* one frame: break, 0x55, PID, then tx[0..ntx-1] (empty when the chip publishes); every received byte is kept until
   `want` bytes after the break frame came or the line is quiet for 30 bit times. Counts in st[0..3] = lbdf, fe, ne, ore. */
static uint32_t frame(uint32_t fid, const uint8_t *tx, uint32_t ntx, uint32_t want, uint32_t *st)
{
    uint32_t got = 0, sent = 0, bit = U_BRR, t_last, t0;
    uint8_t hdr[2] = {0x55, pid_of(fid)};
    st[0] = st[1] = st[2] = st[3] = 0;
    U_RQR = RQR_RXFRQ;
    U_ICR = ISR_FE | ISR_NE | ISR_ORE | ISR_LBDF | ISR_TC;
    U_RQR = RQR_SBKRQ;                                   /* 13 '0' bits, then two '1' bits (40.5.13) */
    t0 = t_last = cyc();
    while (!(U_ISR & ISR_SBKF) && cyc() - t0 < US_CYC(10)) { }   /* SBKF is set by the request (40.8.10) */
    for (;;) {
        uint32_t s = U_ISR, now = cyc();
        if (s & ISR_LBDF) { st[0]++; U_ICR = ISR_LBDF; }
        if (s & ISR_ORE) { st[3]++; U_ICR = ISR_ORE; }
        if (s & ISR_RXNE) {
            uint32_t fe = (s >> 1) & 1u;
            st[1] += fe; st[2] += (s >> 2) & 1u;
            if (s & (ISR_FE | ISR_NE)) U_ICR = s & (ISR_FE | ISR_NE);
            uint8_t v = (uint8_t)U_RDR;
            if (got < sizeof rx_v) { rx_v[got] = v; rx_fe[got] = (uint8_t)fe; }
            got++; t_last = now;
        }
        if (!(s & ISR_SBKF) && (s & ISR_TXE) && sent < 2 + ntx) {   /* after the break: header, then the response */
            U_TDR = sent < 2 ? hdr[sent] : tx[sent - 2]; sent++; t_last = now;
        }
        uint32_t lead = 0;
        while (lead < got && lead < sizeof rx_v && rx_fe[lead]) lead++;   /* the break frame(s) */
        if (got >= lead + want && lead) break;
        if (now - t_last > 30u * bit) break;
        if (now - t0 > US_CYC(200000)) break;
    }
    return got;
}

static void report(const char *tag, uint32_t fid, uint32_t got, const uint32_t *st, uint32_t *lead_out)
{
    uint32_t lead = 0, fe_other = 0, n = got < sizeof rx_v ? got : sizeof rx_v;
    while (lead < n && rx_fe[lead]) lead++;
    for (uint32_t i = lead; i < n; i++) fe_other += rx_fe[i];
    puts_(tag); kx(" fid=0x", fid); kv(" lbdf=", st[0]); kv(" fe=", st[1]); kv(" fe_other=", fe_other); kv(" ne=", st[2]); kv(" ore=", st[3]);
    kv(" hdr=", (uint32_t)(n >= lead + 2 && rx_v[lead] == 0x55 && rx_v[lead + 1] == pid_of(fid)));
    *lead_out = lead;
}

static void lrecv(uint32_t fid, uint32_t n, int classic)
{
    uint32_t st[4], lead;
    uint32_t got = frame(fid, 0, 0, 2 + n + 1, st);
    report("L_RECV", fid, got, st, &lead);
    uint32_t m = got > lead + 2 ? got - lead - 2 : 0;    /* response bytes */
    if (m > n + 1) m = n + 1;
    const uint8_t *r = rx_v + lead + 2;
    kv(" got=", m);
    kv(" cs_ok=", (uint32_t)(m == n + 1 && r[n] == checksum(r, n, classic, pid_of(fid))));
    puts_(" data="); for (uint32_t i = 0; i < m && i < n; i++) puthex8(r[i]); if (!m) puts_("-");
    puts_(" cs="); if (m == n + 1) puthex8(r[n]); else puts_("-");
    endl();
}

static void lsend(uint32_t fid, uint32_t n, int classic, uint32_t seed)
{
    uint8_t d[9];
    uint32_t st[4], lead, x = seed, bad = 0;
    for (uint32_t i = 0; i < n; i++) { x = next_x(x); d[i] = (uint8_t)x; }
    d[n] = checksum(d, n, classic, pid_of(fid));
    uint32_t got = frame(fid, d, n + 1, 2 + n + 1, st);
    report("L_SEND", fid, got, st, &lead);
    for (uint32_t i = 0; i <= n; i++) if (lead + 2 + i >= got || rx_v[lead + 2 + i] != d[i]) bad++;
    kv(" echo_bad=", bad);
    puts_(" data="); for (uint32_t i = 0; i < n; i++) puthex8(d[i]);
    puts_(" cs="); puthex8(d[n]);
    endl();
}

int main(void)
{
    sys_init();
    RCC_APB2ENR |= 1u << 14; (void)RCC_APB2ENR;          /* USART1EN (7.4.19) */
    all_off();
    puts_("L_INIT ok usart1 lin tx pa10 rx pa9 (swap), ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4];
        if (word_is(l, "lin")) {
            if (!parse_u(&a, &v[0], 10) || v[0] < 16u || v[0] > 65535u) { puts_("L_CFG fail usage: lin <brr 16..65535>"); endl(); continue; }
            puts_(lin_cfg(v[0]) ? "L_CFG ok" : "L_CFG fail no TEACK or REACK");
            kv(" brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" cr3=0x", U_CR3); kx(" isr=0x", U_ISR); endl();
        } else if (word_is(l, "lrecv") || word_is(l, "lsend")) {
            int rd = word_is(l, "lrecv");
            if (!lin_on) { puts_(rd ? "L_RECV fail no lin command before" : "L_SEND fail no lin command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 16) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 10) || v[0] > 0x3Fu || v[1] < 1u || v[1] > 8u || v[2] > 1u ||
                (!rd && (!parse_u(&a, &v[3], 16) || !v[3]))) {
                puts_(rd ? "L_RECV fail usage: lrecv <fid hex 0..3f> <n 1..8> <classic 0|1>" : "L_SEND fail usage: lsend <fid hex 0..3f> <n 1..8> <classic 0|1> <seed hex, not 0>");
                endl(); continue; }
            if (rd) lrecv(v[0], v[1], (int)v[2]); else lsend(v[0], v[1], (int)v[2], v[3]);
        } else if (word_is(l, "lstat")) {
            kv("L_STAT brr=", U_BRR); kx(" cr1=0x", U_CR1); kx(" cr2=0x", U_CR2); kx(" isr=0x", U_ISR); kv(" on=", (uint32_t)lin_on); endl();
        } else if (word_is(l, "loff")) {
            all_off(); puts_("L_OFF ok"); endl();
        } else { puts_("L_ERR unknown command"); endl(); }
    }
}
