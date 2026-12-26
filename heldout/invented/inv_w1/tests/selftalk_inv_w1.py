# inv_w1 버스의 두 모형을 칩 없이 맞붙이는 시험: 규칙대로인 노드는 전부 통과하고, 일부러 틀린 노드는 상대 모형이 알아채야 함
"""The partner and the node of inv_w1 talk on tb_wires.v. W = P0.

The cases are those of test_inv_w1.py. First a node that keeps to the text goes through them at four paces: the fastest,
a middle one, the slowest that the text allows, and one that starts at once but reports late. Then the node makes one
mistake at a time, and the partner must notice it and name the statement."""
import re

import cocotb
import test_inv_w1 as T
import wires
from cocotb.triggers import Timer

from node_inv_w1 import Node
from partner_inv_w1 import Broken, Desk, Partner, now


async def talk(dut, case, wrong="", pace="middle"):
    """One case between the two models. Returns what the partner found broken, or an empty string."""
    a, b = wires.start(dut)
    await Timer(1, "us")
    pc = wires.Computer()
    node = Node(b, pc, wrong=wrong, pace=pace)
    await Timer(50, "us")                               # as long as start_node lets the program run
    p = Partner(a, T.W)
    desk = Desk(p, pc)
    try:
        await case(p, desk)
        return ""
    except Broken as e:
        return str(e)
    finally:
        for one in (node, p, desk):
            one.stop()
        if pc.lock.locked():                            # a case that failed while the computer was away
            pc.task.cancel()
        else:
            await pc.stop()
        await Timer(1, "us")


CASES = [T.example_1, T.example_2, T.starts, T.slow_computer, T.bad_commands, T.random_frames, T.longest, T.lost_starts,
         T.wrong_partner_frames, T.bad_formats, T.wrong_answers, T.late_answers, T.conflicts, T.stuck_wire]


async def all_pass(dut, pace):
    """A node that keeps to the text goes through every case: good and wrong frames, conflicts, silence, a slow computer."""
    total = 0.0
    for case in CASES:
        begin = now()
        found = await talk(dut, case, pace=pace)
        assert not found, f"{case.__name__}, {pace} node: {found}"
        total += now() - begin
        dut._log.info(f"{pace} node: {case.__name__} took {now() - begin:.0f} us, all until now {total / 1000:.1f} ms")


@cocotb.test()
async def fast_node(dut):
    await all_pass(dut, "fast")


@cocotb.test()
async def middle_node(dut):
    await all_pass(dut, "middle")


@cocotb.test()
async def slow_node(dut):
    await all_pass(dut, "slow")


@cocotb.test()
async def mixed_node(dut):
    await all_pass(dut, "mixed")


# ---------------------------------------------------------------- one mistake at a time: (name in node_inv_w1.py, case, statement)
SENDING = [("drives_high", T.example_1, "R1"), ("low_after_end", T.example_1, "R1"),
           ("late_change", T.example_1, "R2"), ("slow_characters", T.example_1, "R3"),
           ("header_low_first", T.example_1, "R4"), ("payload_high_first", T.example_1, "R4"),
           ("no_end", T.example_1, "R5"), ("runs_from_4", T.longest, "R6"), ("short_runs", T.longest, "R6"),
           ("runs_from_2", T.example_2, "R7"), ("check_not_turned", T.example_1, "R8"), ("packs_check", T.starts, "R7|R8"),
           ("splits_a_run_after_a_run", T.longest, "R6"), ("frame_buffer_of_32", T.longest, "R5|R13"),
           ("shared_memory", T.longest, "R13"), ("next_command_spoils_a_repeat", T.longest, "R13")]
STARTING = [("ignores_power_on", T.example_1, "R9"), ("starts_after_1400", T.example_1, "R9"), ("ignores_short_break", T.starts, "R9"),
            ("starts_without_data", T.slow_computer, "R9"), ("starts_late", T.starts, "R10"), ("drives_after_loss", T.example_2, "R11"),
            ("times_from_error", T.wrong_partner_frames, "R9|R10"), ("does_not_wait_for_report", T.slow_computer, "R9"),
            ("does_not_wait_for_report", T.longest, "R9"), ("starts_in_a_break", T.starts, "R9"),
            ("remembers_high_wire", T.conflicts, "R9"), ("high_time_wraps", T.bad_commands, "R10"),
            ("partner_frame_as_answer", T.example_2, "R12"), ("never_repeats", T.example_2, "R13"), ("repeats_other", T.example_2, "R13"),
            ("three_starts", T.lost_starts, "R13|R14"), ("five_starts", T.lost_starts, "R14"), ("ignores_conflict", T.conflicts, "R15"),
            ("misses_conflict_in_k", T.conflicts, "R15"), ("misses_conflict_in_stop", T.conflicts, "R15"),
            ("misses_last_stop", T.conflicts, "R15"), ("header_stop_is_conflict", T.conflicts, "R20"),
            ("ignores_header_stop", T.conflicts, "R11")]
READING = [("reports_packed", T.longest, "R16"), ("loses_bytes", T.slow_computer, "R16"), ("reads_on_a_grid", T.lost_starts, "R12"),
           ("deaf_for_100", T.random_frames, "R16"), ("answer_until_950", T.example_2, "R16"),
           ("answer_until_1300", T.late_answers, "R17"), ("reads_late_answer", T.late_answers, "R17"),
           ("ignores_check", T.wrong_answers, "R18"), ("ignores_check", T.wrong_partner_frames, "R18"),
           ("end_after_350", T.random_frames, "R16"), ("end_after_900", T.wrong_answers, "R19"),
           ("ignores_stop_bit", T.wrong_answers, "R20"), ("ignores_stop_bit", T.wrong_partner_frames, "R20"),
           ("ignores_start_bit", T.wrong_partner_frames, "R20"), ("format_first", T.wrong_partner_frames, "R20"),
           ("hides_bad_partner_frame", T.wrong_partner_frames, "R18"), ("looks_at_10", T.random_frames, "R16"),
           ("looks_at_16", T.random_frames, "R16"), ("held_byte_lost_at_run", T.random_frames, "R16"),
           ("receive_buffer_of_16", T.longest, "R12"), ("loses_order_after_8", T.longest, "R12"),
           ("partner_payload_backwards", T.longest, "R12"), ("f0_is_run_without_k", T.longest, "R12"),
           ("no_time_out_in_a_run", T.wrong_answers, "R19"), ("filters_first_start_bit", T.wrong_answers, "R20"),
           ("no_time_out_after_joint", T.wrong_partner_frames, "R19"), ("misses_joint_stop", T.wrong_partner_frames, "R20")]
FORMATS = [("takes_header_k1", T.wrong_answers), ("takes_header_s0", T.bad_formats),
           ("takes_unknown_mark", T.bad_formats), ("takes_mark_as_count", T.bad_formats), ("takes_mark_as_value", T.bad_formats),
           ("takes_count_2", T.bad_formats), ("takes_count_65", T.bad_formats), ("takes_long_run", T.bad_formats),
           ("takes_65_single", T.bad_formats), ("takes_65_run", T.bad_formats), ("takes_no_check", T.bad_formats),
           ("answer_with_s0", T.wrong_answers), ("takes_count_0_and_1", T.wrong_answers)]
COMPUTER = [("stuck_never", T.stuck_wire, "R22"), ("stuck_after_50", T.stuck_wire, "R22|R24"), ("stuck_from_command", T.stuck_wire, "R22|R24"),
            ("silent_on_bad_byte", T.bad_commands, "R23"), ("takes_s1", T.bad_commands, "R23"), ("takes_n63", T.bad_commands, "R23"),
            ("drops_nothing", T.bad_commands, "R23|R24|Section 10"), ("reports_late", T.example_1, "R24"),
            ("n_is_signed", T.bad_commands, "R23"), ("flushes_after_20_09", T.bad_commands, "R23"),
            ("drops_twice", T.bad_commands, "R23|R24"), ("refuses_waiting_byte_at_once", T.bad_commands, "R16|R24")]


async def all_noticed(dut, mistakes):
    missed = []
    for wrong, case, statement in mistakes:
        found = await talk(dut, case, wrong=wrong)
        dut._log.info(f"{wrong} in {case.__name__}: {found or 'not noticed'}")
        if not re.match(f"({statement}) broken", found):
            missed.append(f"{wrong} in {case.__name__} should break {statement}, the partner says: {found or 'nothing'}")
    assert not missed, "\n".join(missed)


@cocotb.test()
async def mistakes_in_sending(dut):
    await all_noticed(dut, SENDING)


@cocotb.test()
async def mistakes_in_starting(dut):
    await all_noticed(dut, STARTING)


@cocotb.test()
async def mistakes_in_reading(dut):
    await all_noticed(dut, READING)


@cocotb.test()
async def mistakes_in_formats(dut):
    await all_noticed(dut, [(wrong, case, "R21") for wrong, case in FORMATS])


@cocotb.test()
async def mistakes_with_the_computer(dut):
    await all_noticed(dut, COMPUTER)
