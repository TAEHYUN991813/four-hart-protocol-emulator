// libmbus(공개, 고치지 않음)의 mbus_frame_pack 으로 M-Bus 요청 telegram 을 만들고 mbus_parse·mbus_frame_data_parse 로 칩의 답을 풀어 한 줄로 적는 PC 연결 프로그램
/*
 * usage: mbus_tool nke <addr>                 SND_NKE short frame, hex on one line
 *        mbus_tool ud2 <addr> <fcb 0|1>       REQ_UD2 short frame (C = 5B or 7B)
 *        mbus_tool sndud <addr> <data hex>    SND_UD long frame, CI 51
 *        mbus_tool parse <hex>|-              parses an answer: LIBMBUS parse=<mbus_parse result> type= c= a= ci= [header and
 *                                             records of the variable data structure, record values as libmbus decodes them]
 * Every frame is built and every answer is parsed by libmbus (third_party/libmbus, mbus/mbus-protocol.c of the commit in
 * SOURCES.md); this file only passes arguments and prints.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mbus-protocol.h"

static int hex2bin(const char *s, unsigned char *out, int max)
{
    int n = 0;
    if (strcmp(s, "-") == 0) return 0;
    while (s[0] && s[1] && n < max) {
        unsigned v;
        if (sscanf(s, "%2x", &v) != 1) return -1;
        out[n++] = (unsigned char)v;
        s += 2;
    }
    return n;
}

/* a word without blanks, so that the line splits into fields */
static void put_word(const char *s)
{
    for (; *s; s++) putchar(*s == ' ' ? '_' : *s);
}

static void put_frame(mbus_frame *f)
{
    unsigned char buf[300];
    int n = mbus_frame_pack(f, buf, sizeof buf);
    if (n < 0) { printf("PACK_FAIL %d\n", n); exit(1); }
    for (int i = 0; i < n; i++) printf("%02x", buf[i]);
    printf("\n");
}

int main(int argc, char **argv)
{
    if (argc >= 3 && strcmp(argv[1], "nke") == 0) {
        mbus_frame *f = mbus_frame_new(MBUS_FRAME_TYPE_SHORT);
        f->control = MBUS_CONTROL_MASK_SND_NKE | MBUS_CONTROL_MASK_DIR_M2S;
        f->address = (unsigned char)strtoul(argv[2], NULL, 0);
        put_frame(f);
        return 0;
    }
    if (argc >= 4 && strcmp(argv[1], "ud2") == 0) {
        mbus_frame *f = mbus_frame_new(MBUS_FRAME_TYPE_SHORT);
        f->control = MBUS_CONTROL_MASK_REQ_UD2 | MBUS_CONTROL_MASK_DIR_M2S;
        if (atoi(argv[3])) f->control |= MBUS_CONTROL_MASK_FCB;
        f->address = (unsigned char)strtoul(argv[2], NULL, 0);
        put_frame(f);
        return 0;
    }
    if (argc >= 4 && strcmp(argv[1], "sndud") == 0) {
        mbus_frame *f = mbus_frame_new(MBUS_FRAME_TYPE_LONG);
        f->control = MBUS_CONTROL_MASK_SND_UD | MBUS_CONTROL_MASK_DIR_M2S;
        f->address = (unsigned char)strtoul(argv[2], NULL, 0);
        f->control_information = MBUS_CONTROL_INFO_DATA_SEND;
        int n = hex2bin(argv[3], f->data, MBUS_FRAME_DATA_LENGTH);
        if (n < 0) { printf("PACK_FAIL hex\n"); return 1; }
        f->data_size = (size_t)n;
        put_frame(f);
        return 0;
    }
    if (argc >= 3 && strcmp(argv[1], "parse") == 0) {
        unsigned char buf[400];
        int n = hex2bin(argv[2], buf, sizeof buf);
        mbus_frame f;
        memset(&f, 0, sizeof f);
        if (n <= 0) { printf("LIBMBUS parse=none\n"); return 0; }
        int rc = mbus_parse(&f, buf, (size_t)n);
        printf("LIBMBUS parse=%d len=%d", rc, n);
        if (rc != 0) { printf(" error=\"%s\"\n", mbus_error_str()); return 0; }
        printf(" type=%d c=%02x a=%02x ci=%02x", f.type, f.control, f.address, f.control_information);
        if (f.type == MBUS_FRAME_TYPE_LONG) {
            mbus_frame_data d;
            memset(&d, 0, sizeof d);
            int r2 = mbus_frame_data_parse(&f, &d);
            printf(" data_parse=%d", r2);
            if (r2 == 0 && d.type == MBUS_DATA_TYPE_VARIABLE) {
                mbus_data_variable_header *h = &d.data_var.header;
                printf(" id=%08llX man=%s version=%d medium=%02x access=%d status=%02x", mbus_data_bcd_decode_hex(h->id_bcd, 4),
                       mbus_decode_manufacturer(h->manufacturer[0], h->manufacturer[1]), h->version, h->medium, h->access_no, h->status);
                int k = 0;
                printf(" values=");
                for (mbus_data_record *r = d.data_var.record; r; r = r->next, k++)
                    { printf("%s", k ? "," : ""); put_word(mbus_data_record_value(r)); }
                printf(" units=");
                k = 0;
                for (mbus_data_record *r = d.data_var.record; r; r = r->next, k++)
                    { printf("%s", k ? "|" : ""); put_word(mbus_data_record_unit(r)); }
                printf(" records=%d", k);
            }
        }
        printf("\n");
        return 0;
    }
    printf("usage: mbus_tool nke <addr> | ud2 <addr> <fcb> | sndud <addr> <hex> | parse <hex>|-\n");
    return 2;
}
