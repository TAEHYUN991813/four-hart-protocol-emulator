# 칩이 보드의 I2C1 버스에 낼 수 있는 전송의 허용 목록: 보드 스크립트는 FIFO 에 넣기 전에, 시뮬레이션 검사기는 선에서 모은 전송에 같은 목록을 씀
"""The chip only reads. The only bytes it writes are a register number or an EEPROM address, and the switch's
channel register. Python 3.6 (board) and later (PC)."""
ABSENT = 0x21                       # nobody is there: TCA6416A with its address pin at 1, not fitted on this board
SWITCH, TCA, INA = 0x74, 0x20, 0x40
EEPROM = (0x54, 0x55, 0x56, 0x57)
NEVER = (0x43, 0x44, 0x13, 0x14)    # the two power devices (IRPS5401) behind channel 2: no transfer of any kind
CH_EEPROM, CH_INA, CH_POWER = 0x01, 0x08, 0x04
TCA_REGS = (0, 1)                   # Input Port 0 and 1
INA_REGS = (0x02, 0xFE, 0xFF)       # bus voltage, manufacturer ID, die ID


def check(a7, wr, nrd, switch_start=None):
    """None if one transfer (address, written bytes, number of bytes read) is allowed, else the reason.
    switch_start: the switch value read at the start (the only value besides the two channels that may be written)."""
    wr = list(wr)
    if a7 in NEVER:
        return "address 0x%02x is a power device" % a7
    if a7 == SWITCH:
        if len(wr) + (1 if nrd else 0) != 1 or nrd > 1:
            return "the switch takes one written byte or one read byte"
        if wr and wr[0] & CH_POWER:
            return "switch value 0x%02x opens channel 2" % wr[0]
        if wr and wr[0] not in (CH_EEPROM, CH_INA) and wr[0] != switch_start:
            return "switch value 0x%02x is not channel 0, channel 3 or the start value" % wr[0]
        return None
    if a7 in EEPROM:
        return None if len(wr) == 1 and nrd > 0 else "an EEPROM transfer is one address byte and a read"
    if a7 == TCA:
        return None if len(wr) == 1 and wr[0] in TCA_REGS and nrd == 2 else "a TCA6416A transfer is register 0 or 1 and a read of 2"
    if a7 == INA:
        return None if len(wr) == 1 and wr[0] in INA_REGS and nrd == 2 else "an INA226 transfer is register 02, fe or ff and a read of 2"
    if a7 == ABSENT:
        return None if not wr and not nrd else "the empty address gets no data"
    return "address 0x%02x is not on the list" % a7


def command(a7, wr, nrd, switch_start=None):
    """The command bytes for i2c_master_gen.pe (0x01 A WL RL data), only for an allowed transfer."""
    why = check(a7, wr, nrd, switch_start)
    if why:
        raise ValueError("refused: " + why)
    return [0x01, a7, len(wr), nrd] + list(wr)
