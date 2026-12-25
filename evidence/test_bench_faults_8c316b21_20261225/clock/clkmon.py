# 클록 발생기의 중복을 재는 감시: Clock.start 와 test._hand_clock 을 감싸, 시험마다 몇 번째 발생기인지와 위상, 그 직후의 실제 주기를 기록 (COCOTB_TEST_MODULES=clkmon,<시험> 으로 먼저 읽힘). CLK_ONE=1 이면 새 발생기를 켤 때 같은 신호의 앞 발생기를 멈춰 언제나 하나만 돌게 함
import asyncio, os
import cocotb, cocotb.clock as cc, test as _t
from cocotb.triggers import RisingEdge
from cocotb.utils import get_sim_steps, get_sim_time

_start, _hand, _live = cc.Clock.start, _t._hand_clock, {}
ONE, _stop = os.environ.get("CLK_ONE") == "1", {}


def _only(sig, stopper):
    old = _stop.pop(sig._path, None)
    if old:
        try:
            old()
        except RuntimeError:      # the test had stopped it itself
            pass
    if stopper:
        _stop[sig._path] = stopper


async def _measure(sig, n, phases, period, name):
    for _ in range(3):
        await RisingEdge(sig)
    t0 = get_sim_time("step")
    for _ in range(40):
        await RisingEdge(sig)
    got = (get_sim_time("step") - t0) / 40
    cocotb.log.info(f"CLKMON {name} {sig._path} generator {n} phases {phases} of {period} measured {got:.1f} {'OK' if abs(got - period) < 0.02 * period else 'WRONG'}")


def _note(sig, period):
    name = cocotb._regression_manager._test.fullname
    ph = _live.setdefault((name, sig._path), [])
    ph.append(get_sim_time("step") % period)
    cocotb.start_soon(_measure(sig, len(ph), sorted(set(ph)), period, name))


def start(self, *a, **k):
    if ONE:
        _only(self.signal, None)
    r = _start(self, *a, **k)
    if ONE:
        _only(self.signal, self.stop)
    _note(self.signal, self._period_steps)
    return r


def hand(sig, period_ps, high_ps):
    if not ONE:
        _note(sig, get_sim_steps(period_ps, "ps"))
        return _hand(sig, period_ps, high_ps)

    async def run():
        _only(sig, None)
        t = cocotb.start_soon(_hand(sig, period_ps, high_ps))
        _only(sig, t.cancel)
        _note(sig, get_sim_steps(period_ps, "ps"))
        try:
            await t
        except asyncio.CancelledError:
            pass
        finally:
            t.cancel()
    return run()


cc.Clock.start = start
_t._hand_clock = hand
