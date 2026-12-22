# CAN fault confinement 규칙(Bosch CAN 2.0 Part A 7절 규칙 1~12)을 옮긴 오류 계수 모델, 펌웨어와 무관하게 씀
# SPDX-License-Identifier: Apache-2.0
"""Error counts and state of one CAN node, written from the rules of Bosch CAN
Specification 2.0 Part A, section 7 "Fault Confinement" (1991; the same rules are in
ISO 11898-1, which was not read). Cross-checked against Microchip MCP2515 data sheet
DS20001801J section 6 (error-passive at 128, bus-off above 255, recovery after 128
occurrences of 11 consecutive recessive bits) and the Kvaser "CAN Error Handling" page
(8 points per transmit error, 1 per receive error, error passive above 127, bus off
above 255, passive error flag of 6 recessive bits). Nothing here is taken from the
firmware. The callers decide which rule an observed bus event triggers."""

ACTIVE, PASSIVE, BUS_OFF = 0, 1, 2


class Confinement:
    def __init__(self):
        self.tec = 0
        self.rec = 0
        self.bus_off = False
        self.rec_range = None  # (lo, hi) after rule 8 with a count above 127

    @property
    def state(self):
        if self.bus_off:
            return BUS_OFF
        return PASSIVE if self.tec >= 128 or self.rec >= 128 else ACTIVE

    def flag(self):
        """Flag sent for an error found now: decided before the counts change (rule 9:
        the error that makes a node error passive is still signalled with an active flag)."""
        return "active" if self.state == ACTIVE else "passive"

    def _tec_add(self, n):
        self.tec += n
        if self.tec >= 256:  # rule 10
            self.bus_off = True

    def tx_error(self, ack_error=False, dominant_in_passive_flag=False, passive_flag=False):
        """Rule 3, with exception 1 (exception 2, a recessive stuff bit in the arbitration
        field read dominant, is not modelled)."""
        if passive_flag and ack_error and not dominant_in_passive_flag:
            return
        self._tec_add(8)

    def rx_error(self):  # rule 1
        self.rec += 1

    def after_flag(self, transmitter, dominant_bits):
        """Rules 2 and 6: dominant bits sampled one after the other right after the own
        error flag. Rule 2 (receiver, first bit dominant) + 8; rule 6: the 8th dominant bit
        after the flag (the 14th counting an active flag), and every 8 more, + 8."""
        if not transmitter and dominant_bits >= 1:
            self.rec += 8
        for _ in range(dominant_bits // 8):
            if transmitter:
                self._tec_add(8)
            else:
                self.rec += 8

    def tx_ok(self):  # rule 7
        if self.tec > 0:
            self.tec -= 1

    def rx_ok(self):
        """Rule 8. Above 127 the count may be set to any value from 119 to 127; the caller
        checks the node's value against rec_range and adopts it with adopt_rec()."""
        if 1 <= self.rec <= 127:
            self.rec -= 1
            self.rec_range = None
        elif self.rec > 127:
            self.rec_range = (119, 127)

    def adopt_rec(self, value):
        lo, hi = self.rec_range
        assert lo <= value <= hi, f"REC {value} not in {lo}..{hi} (rule 8)"
        self.rec = value
        self.rec_range = None

    def recover(self):  # rule 12
        self.tec, self.rec, self.bus_off = 0, 0, False


def recessive_sequences(levels):
    """Rule 12: occurrences of 11 consecutive recessive bits in a list of sampled bus
    levels (a sequence ends at 11 bits and the next one starts after it)."""
    n, run = 0, 0
    for v in levels:
        if v:
            run += 1
            if run == 11:
                n, run = n + 1, 0
        else:
            run = 0
    return n


def self_check():
    c = Confinement()
    for k in range(1, 17):
        assert c.flag() == "active"
        c.tx_error(ack_error=True, passive_flag=c.flag() == "passive")
        assert c.tec == 8 * k
    assert c.state == PASSIVE and c.flag() == "passive"
    c.tx_error(ack_error=True, passive_flag=True)
    assert c.tec == 128                     # exception 1
    c.tx_error(ack_error=True, passive_flag=True, dominant_in_passive_flag=True)
    assert c.tec == 136
    c = Confinement()
    for _ in range(32):
        c.tx_error()
    assert c.state == BUS_OFF
    assert recessive_sequences([1] * 22 + [0] + [1] * 10) == 2


self_check()
