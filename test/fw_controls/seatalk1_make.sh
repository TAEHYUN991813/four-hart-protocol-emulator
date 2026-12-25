#!/bin/bash
# seatalk1 심은 버그 대조군 펌웨어를 firmware/seatalk1.pe 에서 한 곳씩 바꿔 다시 만드는 스크립트
# Run from the repository root. Each control must fail the test named after it:
#   no_readback  test_seatalk1_tx_collision   (no read-back of a sent 1: no abandon, no retry)
#   idle10       test_seatalk1_tx_wait_idle   (10 instead of 11 high bit times; caught by the round's test,
#                                             allowed by the source and passed after the post-round correction)
#   idle9        test_seatalk1_tx_wait_idle   (9 high bit times: starts inside the 9.5-bit idle; added after the round)
#   cmdbit_all   test_seatalk1_tx_datagrams   (command bit set on every character)
#   no_cancel    test_seatalk1_rx_cancel      (a command character does not cancel an open datagram)
#   msb_first    test_seatalk1_rx_datagrams   (data bits taken MSB first)
set -e
C=test/fw_controls
F=firmware/seatalk1.pe
mk() {
    out=$C/seatalk1_$1.pe
    shift
    sed "$@" $F > $out
    sed -i "1s/^.*/; 심은 버그 대조군 $(basename $out .pe): firmware\/seatalk1.pe 사본, BUG 표시 한 곳만 바꿈/" $out
    n=$(diff <(tail -n +2 $F) <(tail -n +2 $out) | grep -c '^>' || true)
    [ "$n" -ge 1 ] || { echo "no change in $out"; exit 1; }
    python3 tools/peasm.py $out -o /dev/null
}
mk no_readback -e 's/^        jz coll$/        nop                     ; BUG: no read-back/'
mk idle10 -e '/^idle:/,/^id_end/ s/ldi r3, 11$/ldi r3, 10              ; BUG: 10 high bit times/'
mk idle9 -e '/^idle:/,/^id_end/ s/ldi r3, 11$/ldi r3, 9               ; BUG: 9 high bit times/'
mk cmdbit_all -e 's/ldi r2, 2               ;.*/ldi r2, 3               ; BUG: command bit on every character/'
mk no_cancel -e 's/^        ldi r4, RBUF            ; command character.*/        cmpi r5, 0              ; BUG: an open datagram takes the command character as data\n        jnz data\n        ldi r4, RBUF/'
mk msb_first -e 's/shin.lsb r1, LINE .*/shin r1, LINE           ; BUG: MSB first/'
