# 칩 없이 inv_cd 의 두 모형을 맞붙이는 시험: 본문의 예, 범위의 양 끝, 잘못된 프레임, 일부러 틀리게 만든 노드
"""The two models of inv_cd on tb_wires.v. The right nodes have to pass with every pace that the text allows; each of the
nodes in WRONG breaks one thing, and the partner has to notice it and to name the statement."""
import re

import cocotb
from cocotb.triggers import Timer

import wires
from node_inv_cd import CLK, DATA, EARLY, LATE, Node
from partner_inv_cd import LINK, US, Partner, Talk, bits, frame, now


async def meet(dut, make=Node, poll=500, **times):
    """A node made by make(side, pc) and a partner at the two ends of the wires. The partner sees what the node drives by looking
    often (poll=20), or else by the changes of the node's outputs."""
    partner_side, node_side = wires.start(dut)
    await Timer(1, "us")                                    # the wires of the test before are released
    pc = wires.Computer()
    make(node_side, pc, **times)
    p = Partner(partner_side, poll=poll, outputs=() if poll == 20 else (dut.b_oe, dut.b_out))
    return pc, p, Talk(p, pc)


async def tour(pc, p, talk):
    """A bit of everything that the text describes, with wrong frames from both sides."""
    # exchanges: both ends of ready and of the time at which the partner sets DATA
    talk.send([1, 0x5A, 2, 0x48, 0x69])
    await talk.good(0x13, [0xA5])
    talk.send([1, 0x00, 0])
    await talk.good(0x7F, [], ready=100, delay=300)
    talk.send([1, 0x7F, 3, 0xFF, 0x00, 0x81])
    await talk.good(0x00, [0xFF, 0x00, 0x7E, 0x01], delay=700)
    # no ready, a late one, faulty requests with and without ready
    talk.send([1, 0x21, 1, 0x10])
    await talk.unanswered()
    talk.send([1, 0x22, 0])
    await talk.unanswered(late=121)
    for fault, seed in (1, 0x31), (2, 0x32), (2, 0x31), (3, 0x33), (3, 0x34):
        talk.send([2, fault, seed, 0], [2, fault, seed + 8, 1, 0x3C])
        await talk.unanswered(late=121 if seed == 0x34 else None)
        await talk.refused(ready=100 if seed == 0x32 else 15, hold=60)
    # wrong answers: LEN, each parity bit, a data bit, CHK, HDR bit 7, the end; and an end that is right again in time
    right = frame(0x93, [0x5C, 0xE1])
    for length in 65, 255:
        talk.send([1, 0x41, 0])
        await talk.wrong(2, "R13", bits(frame(0x93, [], length=length)))
    for n in range(len(right)):
        talk.send([1, 0x42 + n, 0])
        await talk.wrong(3, "R14", bits(right, flip={n}))
    bent = bits(right)
    bent[20] ^= 1
    for status, rule, sent, end in (
            (3, "R14", bent, None), (4, "R15", bits(frame(0x93, [0x5C], check=0x80)), None),
            (4, "R15", bits(frame(0x13, [0x5C], check=0x01)), None), (5, "R16", bits(frame(0x13, [0x5C])), None),
            (6, "R17", bits(frame(0x93, [0x5C])), [(0.5, 0), (30, None)]), (6, "R17", bits(right), [(0.5, None), (4.9, 0), (9.6, None)])):
        talk.send([1, 0x51, 0])
        await talk.wrong(status, rule, sent, end)
    talk.send([1, 0x52, 0])
    await talk.good(0x2A, [0x99], end=[(0.4, 0), (4.9, None)], rule="R17")
    # bad commands
    for command in [0], [3], [0xFF], [1, 0x80, 1, 3], [1, 0x05, 65] + [3] * 65, [2, 4, 0x05, 2, 3, 3], [2, 0, 0x05, 0], [2, 1, 0xFF, 1, 3]:
        talk.send(command)
        await talk.bad()
    # DATA stays low, which only a bad command does not mind; then it is never high for 50 us without a break
    talk.send([1, 0x61, 1, 0x77])
    await talk.good(0x45, [1, 2, 3], end=[(0.5, None), (10, 0)])
    talk.send([8], [1, 0x62, 0], [1, 0x63, 5, 9, 8, 7, 6, 5], [7], [2, 1, 0x64, 0], [1, 0x65, 0])     # early ones, in order
    await talk.bad()
    await talk.nothing(700, "R23", "DATA is low")
    p.drive(None)
    talk.early = "R24 or "
    for _ in range(6):
        await talk.nothing(45, "R23", "DATA was not high for 50 us without a break")
        p.drive(0)
        await talk.nothing(5, "R23", "DATA is low")
        p.drive(None)
    await talk.good(0x46, [])
    await talk.good(0x47, list(range(20)))
    await talk.bad()
    await talk.unanswered()
    await talk.good(0x48, [0x10])
    talk.early = ""
    # a computer that is slow
    talk.expect(command := [1, 0x66, 2, 0xAA, 0x55])
    for byte in command[:-1]:
        pc.out.append(byte)
        await talk.nothing(300, "R24", "the last byte of the command is missing")
    pc.out.append(command[-1])
    await talk.request()
    async with pc.lock:
        S = await p.answer(bits(frame(0xC9, list(range(9)))), ready=80)     # it can take 40 us to get the lock
        await p.quiet(S + 1000 * US)
        fetched = now()
    await talk.report([0, 9, *range(9)], S + 10 * US, fetched + LINK, "R12")
    await talk.finish(400)


@cocotb.test()
async def examples(dut):
    """Section 12, with the bits as they stand there."""
    pc, p, talk = await meet(dut, poll=20)
    talk.send([0x01, 0x5A, 0x02, 0x48, 0x69])
    await talk.request([int(b) for b in "010110100" "010000001" "101001100" "101111001" "000000000"])
    S = await p.answer([int(b) for b in "110010010" "100000001" "100000111" "110010100"])
    await talk.report([0x00, 0x01, 0xA5], S + 10 * US, S + 300 * US, "R12")
    talk.send([0x02, 0x01, 0x7F, 0x01, 0x00])
    await talk.request([int(b) for b in "111111101" "100000001" "111111101" "000000000"])
    R = p.last
    await talk.report([0x07], R + 100 * US, R + 400 * US, "R21")
    await talk.finish()


def right(name, **times):
    async def test(dut):
        await tour(*await meet(dut, **times))
    globals()[name] = cocotb.test(name=name)(test)


right("middle_of_the_ranges")
right("early_ends", **EARLY)
right("late_ends", **LATE)
right("long_low_short_period", **{**EARLY, "low": 1350, "setup": 525, "start": 500_000})
right("short_low_long_period", **{**LATE, "low": 1150, "setup": 725, "start": 0, "look": -290})


# ---- nodes that break one thing: name -> (the statement in the message, how the node is made)
class Wires:
    """The wires of a node; the wrong ones below drive them in another way."""
    def __init__(self, side):
        self.side, self.line, self.level = side, side.line, side.level


class LetsGoOfClock(Wires):
    def drive(self, pin, level):
        self.side.drive(pin, None if pin == CLK and level else level)


class DrivesHigh(Wires):
    def drive(self, pin, level):
        self.side.drive(pin, 1 if level is None else level)


class DrivesHighFor40ns(Wires):
    """Pushes DATA up for two clocks before it releases it."""
    def drive(self, pin, level):
        self.side.drive(pin, 1 if level is None else level)
        if level is None:
            async def later():
                await Timer(40, "ns")
                self.side.drive(pin, None)
            cocotb.start_soon(later())


class LetsGoOfClockFor40ns(Wires):
    """Lets go of CLK for two clocks, 300 ns after each rise. The wire does not show it."""
    def drive(self, pin, level):
        self.side.drive(pin, level)
        if pin == CLK and level:
            async def later():
                await Timer(300, "ns")
                self.side.drive(CLK, None)
                await Timer(40, "ns")
                self.side.drive(CLK, 1)
            cocotb.start_soon(later())


class LetsGoAtTheRise(Wires):
    def drive(self, pin, level):
        self.side.drive(pin, level)
        if pin == CLK and level:
            self.side.drive(DATA, None)


def on(side_class):
    return lambda side, pc: Node(side_class(side), pc)


def times(**changed):
    return lambda side, pc: Node(side, pc, **changed)


def but(**methods):
    """A node with other methods; each of them gets the node and the right method first."""
    def make(side, pc):
        node = Node.__new__(Node)
        for name, method in methods.items():
            def bound(*args, method=method, right=getattr(node, name)):
                return method(node, right, *args)
            setattr(node, name, bound)
        node.__init__(side, pc)
        return node
    return make


def gap_between_bytes(side, pc):
    class Times(dict):
        asked = 0

        def __getitem__(self, name):
            self.asked += name == "period"
            return super().__getitem__(name) + (500_000 if name == "period" and self.asked % 9 == 0 else 0)
    node = Node(side, pc)
    node.t = Times(node.t)
    return node


def with_times(**changed):
    """The method runs with other times than the rest of the node."""
    async def method(node, right, *args):
        before = dict(node.t)
        node.t.update({name: ns * 1000 for name, ns in changed.items()})
        try:
            return await right(*args)
        finally:
            node.t.update(before)
    return method


async def pulls_data(node, right, ready):
    """Drives DATA low as well while the partner holds it low."""
    node.side.drive(DATA, 0)
    await Timer(1, "us")
    node.side.drive(DATA, None)
    return await right(ready)


async def remembers_fault(node, right, bits, fault):
    node.fault = fault
    return await right(bits, fault)


async def clocks_after_fault(node, right, R):
    ready = await right(R)
    if ready and node.fault:
        await node.receive(ready)
    return ready


async def clocks_without_ready(node, right, R):
    return await right(R) or now()


async def clocks_in_a_bad_command(node, right):
    """Begins to clock when it sees a LEN that is too large, and neither stops nor takes the rest of the command."""
    take, seen = node.pc.take, []

    async def note():
        seen.append(await take())
        while len(seen) == 3 and seen[0] == 1 and seen[2] > 64:
            node.side.drive(CLK, 0)
            await Timer(1250, "ns")
            node.side.drive(CLK, 1)
            await Timer(1250, "ns")
        return seen[-1]
    node.pc.take = note
    report = await right()
    node.pc.take = take
    return report


async def reports_after_the_next_start(node, right):
    """Hands over a report 07 only when the next request has been running for 60 us."""
    report = await right()
    if report != [7]:
        return report

    async def later(start):
        await Timer(start - now() + 60 * US, "ps")
        await node.pc.give(report)
    cocotb.start_soon(later(node.clk_rise + node.t["since_rise"] + node.t["start"]))
    return await right()


def slow_after_a_long_length(node, right, seen):
    if node.values(seen)[1] > 64:
        node.t["low"] = 1_400_000
    return right(seen)


def bad_command(change):
    """Does something else with the commands that get report 09."""
    async def command(node, right):
        report = await right()
        if report == [9]:
            await change(node)
        return report
    return command


async def touches_data(node):
    node.side.drive(DATA, 0)
    await Timer(1, "us")
    node.side.drive(DATA, None)


async def takes_one_more(node):
    await node.pc.take()


async def waits_for_the_line(node):
    await node.line_free(now())


async def repeats(node, right):
    """Sends the request again when the answer had an error."""
    take, taken = node.pc.take, []

    async def note():
        taken.append(await take())
        return taken[-1]
    node.pc.take = note
    report = await right()
    if 2 <= report[0] <= 6:
        await node.pc.give(report)
        old = list(taken)

        async def again():
            return old.pop(0)
        node.pc.take = again
        report = await right()
    node.pc.take = take
    return report


async def loses_a_byte(node, right):
    report = await right()
    if len(report) > 10:
        await node.pc.give(report)
        await node.pc.take()                                # the first byte of a command that came early
        report = await right()
    return report


async def reports_later(node, right):
    """Hands over a long report while it already takes the next command."""
    report = await right()
    if len(report) > 10:
        cocotb.start_soon(node.pc.give(report))
        report = await right()
    return report


def register_runs_on():
    """The mixing of a request goes on where the one of the request before has stopped."""
    kept = []

    def request(node, right, seed, data, fault):
        body = [seed, len(data)] + node.mix(kept[-1] if kept else seed, data)
        start = kept[-1] if kept else seed
        for _ in range(8 * len(data)):
            start = (start << 1 | (start >> 6 ^ start >> 3) & 1) & 0x7F
        kept.append(start)
        check = fault == 1
        for byte in body:
            check ^= byte
        return [b for byte in body + [check] for b in node.bits(byte)]
    return request


def request_with(change):
    """The request, with its bytes changed before the parity bits are made."""
    def request(node, right, seed, data, fault):
        body = node.values(right(seed, data, fault))
        change(body, data, fault)
        return [b for byte in body for b in node.bits(byte)]
    return request


def set_bit_7(body, data, fault):
    body[0] |= 0x80
    body[-1] ^= 0x80


def check_of_plain_data(body, data, fault):
    body[-1] = body[0] ^ body[1] ^ (fault == 1)
    for byte in data:
        body[-1] ^= byte


def other_check_bit(body, data, fault):
    body[-1] ^= 3 if fault == 1 else 0


def fault_leaves_parity(node, right, seed, data, fault):
    sent = right(seed, data, fault)
    return sent[:-1] + [sent[-1] ^ (fault == 1)]


def judges(status, instead):
    """Reports something else in the place of one status."""
    def judge(node, right, seen, end):
        report = right(seen, end)
        return instead(node, seen, end) if report[0] == status else report
    return judge


def no_parity_at(n):
    """Does not look at the parity bit of one byte."""
    def judge(node, right, seen, end):
        seen = list(seen)
        seen[9 * n + 8] = sum(seen[9 * n:9 * n + 8]) % 2
        return right(seen, end)
    return judge


def zero_if_parity_is_wrong(node, right, seen):
    return 0 if sum(seen[9:18]) % 2 else right(seen)


WRONG = dict(
    quiet_too_short=("R1", times(quiet=150_000)),
    clock_released=("R1", on(LetsGoOfClock)),
    clock_released_for_40_ns=("R1", on(LetsGoOfClockFor40ns)),
    data_driven_high=("R2", on(DrivesHigh)),
    data_high_for_40_ns=("R2", on(DrivesHighFor40ns)),
    low_too_long=("R3", times(low=1400)),
    low_too_short=("R3", times(low=1100)),
    period_too_long=("R3", times(period=2700)),
    period_too_short=("R3", times(period=2300)),
    gap_between_bytes=("R3", gap_between_bytes),
    data_late=("R4", times(setup=480)),
    data_early=("R4", times(setup=800)),
    data_released_at_the_rise=("R4", on(LetsGoAtTheRise)),
    most_significant_bit_first=("R5", but(bits=lambda node, right, byte: right(byte)[7::-1] + right(byte)[8:])),
    odd_parity=("R5", but(bits=lambda node, right, byte: right(byte)[:8] + [1 - right(byte)[8]])),
    header_bit_7=("R6", but(request=request_with(set_bit_7))),
    check_of_plain=("R6", but(request=request_with(check_of_plain_data))),
    not_mixed=("R7", but(mix=lambda node, right, start, data: list(data))),
    register_runs_on=("R7", lambda side, pc: but(request=register_runs_on())(side, pc)),
    released_late=("R8", times(release=900)),
    released_early=("R8", times(release=300)),
    turn_too_early=("R9", times(turn=4_000)),
    turn_too_late=("R9", times(turn=25_000)),
    ready_missed=("R9", times(give_up=90_000)),
    late_ready_taken=("R10", times(give_up=300_000, none=300_000)),
    late_ready_taken_until_122=("R10", times(give_up=122_000, none=122_000)),
    clocks_anyway=("R10", but(ready=clocks_without_ready)),
    no_answer_too_late=("R10", times(none=600_000)),
    one_byte_more=("R11", but(payload=lambda node, right, seen: right(seen) + 1)),
    one_byte_less=("R11", but(payload=lambda node, right, seen: max(right(seen) - 1, 0))),
    answer_clock_too_slow=("R11", but(receive=with_times(period=2700))),
    answer_low_too_long=("R11", but(receive=with_times(low=1400))),
    data_driven_in_the_answer=("R11", but(receive=pulls_data)),
    slow_after_a_long_length=("R11", but(payload=slow_after_a_long_length)),
    stops_at_wrong_length_parity=("R11", but(payload=zero_if_parity_is_wrong)),
    reports_mixed=("R12", but(judge=judges(0, lambda node, seen, end: [0] + node.values(seen)[1:-1]))),
    looks_too_early_at_bits=("R11", times(look=-900)),      # it misreads LEN
    looks_too_late_at_bits=("R12", times(look=1250 + 400)),
    good_too_late=("R12", times(good=500_000)),
    good_handed_over_too_late=("R12", times(good=295_000)),     # in time, but it reaches the computer after 300 us
    long_answer_read=("R13", but(payload=lambda node, right, seen: node.values(seen)[1])),
    header_parity_ignored=("R14", but(judge=no_parity_at(0))),
    length_parity_ignored=("R14", but(judge=no_parity_at(1))),
    payload_parity_ignored=("R14", but(judge=no_parity_at(2))),
    check_before_parity=("R14", but(judge=judges(3, lambda node, seen, end: [4]))),
    check_ignored=("R15", but(judge=judges(4, lambda node, seen, end: [0, 1, 0x5C]))),
    header_before_check=("R15", but(judge=judges(4, lambda node, seen, end: [4 if node.values(seen)[0] & 0x80 else 5]))),
    bit_7_ignored=("R16", but(judge=judges(5, lambda node, seen, end: [0, 1, 0]))),
    end_ignored=("R17", but(judge=lambda node, right, seen, end: right(seen, 1))),
    end_looked_at_early=("R17", times(look_end=2_000)),
    end_looked_at_300_ns_early=("R17", times(look_end=4_700)),
    end_looked_at_300_ns_late=("R17", times(look_end=9_800)),
    other_check_bit=("R18", but(request=request_with(other_check_bit))),
    fault_leaves_parity=("R18", but(request=fault_leaves_parity)),
    hold_too_short=("R19", times(hold=38_000)),
    hold_too_long=("R19", times(hold=42_000)),
    no_hold=("R19", times(hold=1250)),
    first_pulse_normal=("R20", times(first_low=1250, first_period=2500)),
    first_period_normal=("R20", times(first_period=3200)),
    faulty_request_answered=("R21", but(send=remembers_fault, ready=clocks_after_fault)),
    late_ready_to_faulty=("R21", but(send=remembers_fault, ready=lambda node, right, R: (with_times(give_up=300_000) if node.fault else right)(*(
        (node, right, R) if node.fault else (R,))))),
    bad_command_touches_data=("R22", but(command=bad_command(touches_data))),
    bad_command_takes_one_more=("R22", but(command=bad_command(takes_one_more))),
    bad_command_starts_the_clock=("R22", but(command=clocks_in_a_bad_command)),
    bad_command_waits_for_the_line=("R22", but(command=bad_command(waits_for_the_line))),
    next_too_soon=("R23", times(since_rise=150_000)),
    data_low_ignored=("R23", times(since_low=0)),
    early_byte_lost=("R24", but(command=loses_a_byte)),
    next_before_the_report=("R24", but(command=reports_later)),
    next_60_us_before_the_report=("R24", but(command=reports_after_the_next_start)),
    request_repeated=("R6", but(command=repeats)),
    starts_too_late=("R24", times(start=600_000)),
)


def noticed(name, rule, make):
    async def test(dut):
        try:
            await tour(*await meet(dut, make, poll=20 if rule == "R2" else 500))
        except AssertionError as broken:
            dut._log.info("noticed: %s", broken)
            assert re.match(rule + r"\b", str(broken)), f"{rule} is broken, but the partner says: {broken}"
        else:
            raise AssertionError(f"nobody has noticed the wrong node, {rule}")
    globals()["notices_" + name] = cocotb.test(name="notices_" + name)(test)


for _name, (_rule, _make) in WRONG.items():
    noticed(_name, _rule, _make)
