#!/usr/bin/env python3
# make_soak3.py 가 부르는 실행기 고침: 첫 실행의 run_units.sh 글에 soak3 벤치 고침(F446 을 JTAG 로 돌림, S3 잠금, 전압 줄과 uart_scope3 인사)을 넣는 함수
import os
HERE = os.path.dirname(os.path.abspath(__file__))


def patch(s):
    """s: the text of the first run's run_units.sh (after make_soak3.py's own replacements); returns the soak3 runner."""
    piece = open(os.path.join(HERE, "bench_fix.sh.in"), encoding="utf8").read().split("\n", 1)[1]
    reps = [
        ('"spic": (b"ystat\\n", "Y_"), "spicd": (b"ystat\\n", "Y_"), "uart_scope": (b"ustat\\n", "U_")',
         '"spic": (b"ystat\\n", "Y_"), "spicd": (b"ystat\\n", "Y_"), "uart_scope": (b"ustat\\n", "U_"), "uart_scope3": (b"ustat\\n", "U_")'),
        ('  [ -s $KR/g474/build/g474_${g}_unit_flash.bin ]',
         '  [ -s $KR/g474/build/g474_uart_scope3_unit_flash.bin ] || stop "no uart_scope3 image (the F446 sleep of soak3)"\n  [ -s $KR/g474/build/g474_${g}_unit_flash.bin ]'),
        ("$KR/g474/common.h ", "$KR/g474/common.h $KR/s3_lock.cfg "),
        ("BPID=\n", piece + "BPID=\n"),
        ('  flash_unit $g || stop "G474 program $g ($name)"\n',
         '  if [ -z "$PREV_G" ] || { [ "$PREV_G" = spi ] && [ "$g" != spi ]; }; then f446_sleep "before $name" || stop "F446 not put back in JTAG (before $name)"; fi\n'
         '  local was=$G474_NOW; if [ "$was" != "$g" ]; then s3_end "before $name" || stop "S3 was not low at the end of the unit (before $name)"; fi\n'
         '  flash_unit $g || stop "G474 program $g ($name)"\n'
         '  if [ "$was" != "$g" ]; then s3_low $g || stop "S3 not driven low ($name)"; fi\n'
         '  PREV_G=$g\n'),
        ('for r in "${ROWS[@]}"; do IFS=$\'\\t\' read -r p g bs js key sec ba ps pa <<< "$r"; part "$p" "$g" "$bs" "$js" "$key" "$sec" "$ba" "$ps" "$pa"; done\n',
         'for r in "${ROWS[@]}"; do IFS=$\'\\t\' read -r p g bs js key sec ba ps pa <<< "$r"; part "$p" "$g" "$bs" "$js" "$key" "$sec" "$ba" "$ps" "$pa"; done\n'
         's3_end "end of the list" || stop "S3 was not low at the end of the last unit"\n'),
    ]
    for a, b in reps:
        assert s.count(a) == 1, (a[:60], s.count(a))
        s = s.replace(a, b)
    return s
