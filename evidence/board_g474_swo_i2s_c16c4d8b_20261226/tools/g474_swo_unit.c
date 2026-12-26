// NUCLEO-G474RE 가 디버거 없이 스스로 ITM·TPIU·DWT 를 켜 PB3(TRACESWO, S3)에 SWO(NRZ 또는 Manchester)로 ITM packet(stimulus 1·2·4 byte, sync, overflow, PC 표본, local timestamp)을 내는 플래시 실행 펌웨어
/*
 * Built by g474/build.sh swo (g474_flash.ld), written by run_units.sh. VCP (LPUART1, 115200 8N1): one command a line, one
 * answer line a command, CR LF. Answer prefix W_.
 * Pin: PB3 AF0 = JTDO-TRACESWO (DS12288 Table 13), on S3 = chip P3 (read only with PADS bit 18). PB3 is analog at the start,
 * after woff and before every wcfg; it becomes AF0 push-pull only after the TPIU is set up (wcfg).
 * Sources: RM0440 Rev 9 47.14 (ITM, Table 455), 47.16.3 (DBGMCU_CR), 47.17.2 (Table 459), 47.17.7 to 47.17.10 (TPIU, Table 460);
 * the offsets and bits that RM0440 does not list (TPIU ACPR, DWT_CTRL fields, stimulus port FIFOREADY) from CMSIS core_cm4.h
 * (TPI_Type ACPR offset 0x010, TPIU_ACPR_PRESCALER 13 bits, DWT_CTRL_* positions, ITM_SendChar), as ARMv7-M ARM C1.7, C1.8, C1.10.
 * Commands:
 *   wcfg <mode 0 NRZ | 1 Manchester> <acpr 1..8191> <ts 0|1>
 *                         TPIU: port size 1, ACPR = acpr (SWO unit = (acpr + 1) / 144 MHz: the NRZ bit, the Manchester symbol),
 *                         SPPR = 2 (NRZ) or 1 (Manchester), FFCR = 0x100 (formatter off); DBGMCU_CR TRACE_IOEN = 1, TRACE_MODE = 00;
 *                         ITM unlocked, TCR = ITMENA, ATB ID 1, TSPrescale /64, TSENA = ts; ports 0..7, 30, 31 on. Then 2 ms, then
 *                         PB3 to AF0, then 10 us. Clears the packet index k.
 *                         -> W_CFG ok mode= acpr= sppr= ffcr= tcr= dbg= ter=
 *   wsync <ms 1..5000>    DWT SYNCTAP = 01 (CYCCNT bit 24) and ITM SYNCENA for ms, then both off
 *                         -> W_SYNC ms= taps=   (taps: changes of CYCCNT bit 24 seen while on)
 *   wmark <s|e> <gap_us>  marker packets: s = port 31, 2 bytes 0x5357; e = port 30, 2 bytes k & 0xFFFF; then gap_us
 *                         -> W_MARK s|e k= to=
 *   wsend <n 1..5000> <seed hex, not 0> <gap_us 100..100000> <sizes 1..7>
 *                         n stimulus packets of the sequence of the seed, index k on from the last command, one each gap_us:
 *                         x = xorshift32(seed + k, or 1 if 0), y = xorshift32(x); port = x & 7; the size is one of those allowed
 *                         by sizes (bit 0: 1 byte, bit 1: 2, bit 2: 4), the ((x >> 8) % count)-th of them; data = y masked to it
 *                         -> W_SEND n= sent= to= k= b1= b2= b4= us=   (to: packets not written, the port's FIFO stayed full 10 ms)
 *   wovf <ms 1..5000> <postpreset 0..15>
 *                         periodic PC samples: ITM DWTENA, DWT CYCTAP 0 (CYCCNT bit 6), POSTPRESET, PCSAMPLENA for ms, then off
 *                         and 20 ms for the ITM to drain. Far more than SWO carries: the ITM drops packets and sends overflow packets
 *                         -> W_OVF ms= pp= busy=   (busy: ITM TCR BUSY was seen 1)
 *   wstat                 -> W_STAT k= tcr= dbg= sppr= acpr= ffcr= dwt= pb3=
 *   woff                  ITM, DWT trace and TRACE_IOEN off, PB3 analog                -> W_OFF ok
 * A command that fails answers "... fail <why>". Every wait has a limit.
 */
#include "common.h"

/* GPIO output speed register is in common.h; DBGMCU_CR (RM0440 47.16.3) */
#define DBGMCU_CR   REG(0xE0042004u)
/* TPIU (RM0440 47.17.9 Table 460; ACPR: CMSIS core_cm4.h TPI_Type, ARMv7-M C1.10) */
#define TPIU_CSPSR  REG(0xE0040004u)
#define TPIU_ACPR   REG(0xE0040010u)
#define TPIU_SPPR   REG(0xE00400F0u)
#define TPIU_FFCR   REG(0xE0040304u)
/* ITM (RM0440 47.14 Table 455) */
#define ITM_TER     REG(0xE0000E00u)
#define ITM_TPR     REG(0xE0000E40u)
#define ITM_TCR     REG(0xE0000E80u)
#define ITM_LAR     REG(0xE0000FB0u)
#define ITM_PORT(n) (0xE0000000u + 4u * (uint32_t)(n))
/* ITM TCR bits (Table 455) */
#define TCR_ITMENA  1u
#define TCR_TSENA   (1u << 1)
#define TCR_SYNCENA (1u << 2)
#define TCR_DWTENA  (1u << 3)
#define TCR_TSPRE64 (3u << 8)
#define TCR_ATBID1  (1u << 16)
#define TCR_BUSY    (1u << 23)
/* DWT_CTRL fields (CMSIS core_cm4.h DWT_CTRL_*_Pos) */
#define DWT_CYCCNTENA  1u
#define DWT_POSTPRESET(v) ((uint32_t)(v) << 1)
#define DWT_POSTPRE_M  (15u << 1)
#define DWT_CYCTAP     (1u << 9)
#define DWT_SYNCTAP_M  (3u << 10)
#define DWT_SYNCTAP24  (1u << 10)
#define DWT_PCSAMPLENA (1u << 12)
/* DBGMCU_CR: TRACE_IOEN bit 5, TRACE_MODE bits 7:6 */
#define DBG_TRACE_M    (7u << 5)
#define DBG_TRACE_IOEN (1u << 5)

/* the ports this program uses: 0..7 for the sequence, 30 and 31 for the markers */
#define TER_PORTS 0xC00000FFu

static uint32_t k_next;
static int swo_on;

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static void kx(const char *k, uint32_t v) { puts_(k); puthex(v, 8); }
static void wait_cyc(uint32_t n) { uint32_t t = cyc(); while (cyc() - t < n) { } }

/* waits ms milliseconds, counted in 32 bits (the cycle counter wraps after 29.8 s) */
static void wait_ms(uint32_t ms)
{
    uint32_t t = cyc();
    while (ms) { if (cyc() - t >= US_CYC(1000)) { t += US_CYC(1000); ms--; } }
}

static uint32_t next_x(uint32_t x)
{
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    return x;
}

static void all_off(void)
{
    /* PB3 first, so nothing more reaches S3 */
    pin_pull(GPIOB, 3, 0); pin_mode(GPIOB, 3, 3);
    ITM_LAR = 0xC5ACCE55u;
    ITM_TCR = 0;
    DWT_CTRL &= ~(DWT_PCSAMPLENA | DWT_SYNCTAP_M);
    DBGMCU_CR &= ~DBG_TRACE_M;
    swo_on = 0;
}

static void swo_cfg(uint32_t mode, uint32_t acpr, uint32_t ts)
{
    all_off();
    TPIU_CSPSR = 1u;
    TPIU_ACPR = acpr;
    /* SPPR: 01 Manchester, 10 NRZ (Table 460) */
    TPIU_SPPR = mode ? 1u : 2u;
    /* FFCR: TrigIn bit 8 stays 1, EnFCont bit 1 = 0: formatter bypassed in asynchronous mode (Table 460) */
    TPIU_FFCR = 0x100u;
    /* 47.17.2 note: TRACECLKIN = HCLK two clocks after TRACE_IOEN; asynchronous pin assignment = TRACE_MODE 00 */
    DBGMCU_CR = (DBGMCU_CR & ~DBG_TRACE_M) | DBG_TRACE_IOEN;
    ITM_LAR = 0xC5ACCE55u;
    ITM_TCR = TCR_ATBID1 | TCR_TSPRE64 | (ts ? TCR_TSENA : 0u) | TCR_ITMENA;
    ITM_TPR = 0;
    ITM_TER = TER_PORTS;
    /* whatever the TPIU sent at its reset release has gone out before the pin is connected */
    wait_ms(2);
    /* PB3: push-pull, medium speed, no pull, AF0, then alternate mode (RM0440 9.4.1 to 9.4.4, 9.4.9) */
    pin_od(GPIOB, 3, 0);
    G_OSPEEDR(GPIOB) = (G_OSPEEDR(GPIOB) & ~(3u << 6)) | (1u << 6);
    pin_pull(GPIOB, 3, 0);
    pin_af(GPIOB, 3, 0);
    pin_mode(GPIOB, 3, 2);
    /* analog -> AF: 10 us before anything counts */
    wait_cyc(US_CYC(10));
    k_next = 0;
    swo_on = 1;
}

/* one stimulus write of size 1, 2 or 4 bytes; 0 when the port's FIFO stayed full 10 ms */
static int stim(uint32_t port, uint32_t size, uint32_t data)
{
    uint32_t a = ITM_PORT(port), t = cyc();
    /* reading a stimulus port: bit 0 = FIFOREADY (ARMv7-M C1.7.1, CMSIS ITM_SendChar) */
    while (!(REG(a) & 1u)) if (cyc() - t > US_CYC(10000)) return 0;
    if (size == 1) *(volatile uint8_t *)a = (uint8_t)data;
    else if (size == 2) *(volatile uint16_t *)a = (uint16_t)data;
    else REG(a) = data;
    return 1;
}

static void wsync(uint32_t ms)
{
    uint32_t taps = 0, last = DWT_CYC & (1u << 24), t = cyc(), left = ms;
    DWT_CTRL = (DWT_CTRL & ~DWT_SYNCTAP_M) | DWT_SYNCTAP24;
    ITM_TCR |= TCR_SYNCENA;
    while (left) {
        uint32_t c = cyc(), b = c & (1u << 24);
        if (b != last) { taps++; last = b; }
        if (c - t >= US_CYC(1000)) { t += US_CYC(1000); left--; }
    }
    ITM_TCR &= ~TCR_SYNCENA;
    DWT_CTRL &= ~DWT_SYNCTAP_M;
    kv("W_SYNC ms=", ms); kv(" taps=", taps); endl();
}

static void wsend(uint32_t n, uint32_t seed, uint32_t gap_us, uint32_t sizes)
{
    uint32_t list[3], cnt = 0, sent = 0, to = 0, nb[3] = {0, 0, 0}, t0 = cyc();
    if (sizes & 1u) list[cnt++] = 1;
    if (sizes & 2u) list[cnt++] = 2;
    if (sizes & 4u) list[cnt++] = 4;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t x = seed + k_next, y, size, t;
        if (!x) x = 1;
        x = next_x(x); y = next_x(x);
        size = list[(x >> 8) % cnt];
        t = cyc();
        if (stim(x & 7u, size, size == 4 ? y : y & ((1u << (8 * size)) - 1u))) {
            sent++;
            nb[size == 1 ? 0 : size == 2 ? 1 : 2]++;
        } else to++;
        k_next++;
        while (cyc() - t < US_CYC(gap_us)) { }
    }
    kv("W_SEND n=", n); kv(" sent=", sent); kv(" to=", to); kv(" k=", k_next); kv(" b1=", nb[0]); kv(" b2=", nb[1]); kv(" b4=", nb[2]);
    kv(" us=", (cyc() - t0) / (SYSCLK_HZ / 1000000u)); endl();
}

static void wmark(int end, uint32_t gap_us)
{
    int ok = end ? stim(30, 2, k_next & 0xFFFFu) : stim(31, 2, 0x5357u);
    wait_cyc(US_CYC(gap_us));
    puts_(end ? "W_MARK e" : "W_MARK s"); kv(" k=", k_next); kv(" to=", (uint32_t)!ok); endl();
}

static void wovf(uint32_t ms, uint32_t pp)
{
    uint32_t busy = 0, t = cyc(), left = ms;
    ITM_TCR |= TCR_DWTENA;
    DWT_CTRL = (DWT_CTRL & ~(DWT_POSTPRE_M | DWT_CYCTAP)) | DWT_POSTPRESET(pp);
    DWT_CTRL |= DWT_PCSAMPLENA;
    while (left) {
        if (ITM_TCR & TCR_BUSY) busy = 1;
        if (cyc() - t >= US_CYC(1000)) { t += US_CYC(1000); left--; }
    }
    DWT_CTRL &= ~DWT_PCSAMPLENA;
    ITM_TCR &= ~TCR_DWTENA;
    wait_ms(20);
    kv("W_OVF ms=", ms); kv(" pp=", pp); kv(" busy=", busy); endl();
}

int main(void)
{
    sys_init();
    all_off();
    puts_("W_INIT ok swo on pb3 af0 (tpiu, itm, dwt), hclk="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[4];
        if (word_is(l, "wcfg")) {
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || !parse_u(&a, &v[2], 10) || v[0] > 1u || v[1] < 1u || v[1] > 8191u || v[2] > 1u) {
                puts_("W_CFG fail usage: wcfg <mode 0|1> <acpr 1..8191> <ts 0|1>"); endl(); continue; }
            swo_cfg(v[0], v[1], v[2]);
            kv("W_CFG ok mode=", v[0]); kv(" acpr=", TPIU_ACPR); kv(" sppr=", TPIU_SPPR); kx(" ffcr=0x", TPIU_FFCR); kx(" tcr=0x", ITM_TCR);
            kx(" dbg=0x", DBGMCU_CR); kx(" ter=0x", ITM_TER); endl();
        } else if (word_is(l, "wsync")) {
            if (!swo_on) { puts_("W_SYNC fail no wcfg before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || v[0] < 1u || v[0] > 5000u) { puts_("W_SYNC fail usage: wsync <ms 1..5000>"); endl(); continue; }
            wsync(v[0]);
        } else if (word_is(l, "wmark")) {
            int end = *a == 'e';
            const char *b = next_word(a);
            if (!swo_on) { puts_("W_MARK fail no wcfg before"); endl(); continue; }
            if ((*a != 's' && !end) || !parse_u(&b, &v[0], 10) || v[0] > 100000u) { puts_("W_MARK fail usage: wmark <s|e> <gap_us>"); endl(); continue; }
            wmark(end, v[0]);
        } else if (word_is(l, "wsend")) {
            if (!swo_on) { puts_("W_SEND fail no wcfg before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 16) || !parse_u(&a, &v[2], 10) || !parse_u(&a, &v[3], 10) ||
                v[0] < 1u || v[0] > 5000u || !v[1] || v[2] < 100u || v[2] > 100000u || v[3] < 1u || v[3] > 7u) {
                puts_("W_SEND fail usage: wsend <n 1..5000> <seed hex, not 0> <gap_us 100..100000> <sizes 1..7>"); endl(); continue; }
            wsend(v[0], v[1], v[2], v[3]);
        } else if (word_is(l, "wovf")) {
            if (!swo_on) { puts_("W_OVF fail no wcfg before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || !parse_u(&a, &v[1], 10) || v[0] < 1u || v[0] > 5000u || v[1] > 15u) {
                puts_("W_OVF fail usage: wovf <ms 1..5000> <postpreset 0..15>"); endl(); continue; }
            wovf(v[0], v[1]);
        } else if (word_is(l, "wstat")) {
            kv("W_STAT k=", k_next); kx(" tcr=0x", ITM_TCR); kx(" dbg=0x", DBGMCU_CR); kv(" sppr=", TPIU_SPPR); kv(" acpr=", TPIU_ACPR);
            kx(" ffcr=0x", TPIU_FFCR); kx(" dwt=0x", DWT_CTRL); kv(" pb3=", (G_MODER(GPIOB) >> 6) & 3u); kv(" on=", (uint32_t)swo_on); endl();
        } else if (word_is(l, "woff")) {
            all_off(); puts_("W_OFF ok"); endl();
        } else { puts_("W_ERR unknown command"); endl(); }
    }
}
