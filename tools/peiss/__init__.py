# 프로토콜 에뮬레이터 명령 집합 참조 모델(ISS) 패키지 입구
"""Reference model (instruction set simulator) of the protocol emulator core.

isa      decode table and instruction semantics
machine  clock-level machine: two harts, synchronizers, FIFOs, data memory, pins
"""
from .isa import ROWS, NOT_MODELED, IllegalInstruction, NotModeled, decode, disasm  # noqa: F401
from .machine import Chip, Hart, Machine, STATE_FIELDS, SU_FIELDS, TG_FIELDS  # noqa: F401
