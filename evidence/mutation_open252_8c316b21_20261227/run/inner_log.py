# 시험이 칩 안의 이름을 쓰는지 적는 cocotb 모듈: user_project 아래의 신호를 하나라도 잡으면 그 이름을 inner.txt 에 남김
"""Loaded in front of a test (COCOTB_TEST_MODULES=inner_log,<test>). Every object that cocotb makes for a name below tb.user_project is
written to inner.txt once. A test that uses only pins leaves no such file."""
from cocotb.handle import SimHandleBase

_init, _seen = SimHandleBase.__init__, set()


def init(self, handle, path):
    _init(self, handle, path)
    if self._path.startswith("tb.user_project.") and self._path not in _seen:
        _seen.add(self._path)
        with open("inner.txt", "a") as fh:
            fh.write(self._path[len("tb.user_project."):] + "\n")


SimHandleBase.__init__ = init
