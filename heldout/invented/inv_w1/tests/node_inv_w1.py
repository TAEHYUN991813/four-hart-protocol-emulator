# inv_w1 버스의 노드 모형: 컴퓨터의 명령을 프레임으로 보내고, 답과 상대 프레임을 읽어 보고함 (칩 자리에 서서 시험을 먼저 검증)
"""A simple model of the node of the bus inv_w1 (spec.md) on drive, line, level and other: Node(side, pc) works from the
moment it is made. It shares no code with the partner's model.

pace   fast, middle, slow or mixed: the ends of what the text leaves to the node (start 0 to 100 after the moment of Section 8,
       looks 12 to 14 after a bit begins, time-outs up to 5 late, reports up to 500 after their cause, changes and
       characters 0.1 early or late, up to 50 to set up after power-on)
wrong  the name of one mistake that the model makes on purpose; selftalk_inv_w1.py has the list
Without the arguments both come from the environment (NODE_PACE, NODE_WRONG), so that ./run model can try them as well."""
import os

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

PACES = {       # start after max(A, B), look within a bit, lateness of a time-out, report after its cause, error of a change, of a
    #             character, time to set up
    "fast": (0.0, 12.0, 0.0, 0.0, -0.1, -0.1, 0.0),
    "middle": (15.0, 13.0, 1.0, 2.0, 0.0, 0.0, 5.0),
    "slow": (99.9, 14.0, 5.0, 499.0, 0.1, 0.1, 50.0),
    "mixed": (0.0, 14.0, 5.0, 499.0, 0.1, -0.1, 0.0),   # starts at once although its reports come late
}


def now():
    return get_sim_time("ns") / 1000.0


async def until(t):
    ns = round((t - now()) * 1000)
    if ns > 0:
        await Timer(ns, "ns")


class Reading:
    """Puts the characters of a frame together (Sections 4 and 9). take() returns None (go on), 0 (good) or a code."""

    def __init__(self, wrong, answer):
        self.wrong, self.header, self.payload, self.held, self.await_, self.count = wrong, None, [], None, "header", 0
        self.answer, self.raw = answer, []

    def take(self, k, bits):
        wrong = self.wrong
        if self.await_ == "header":
            self.header = sum(b << (7 - i) for i, b in enumerate(bits))
            self.await_ = "any"
            if k and wrong != "takes_header_k1":
                return 4
            return 4 if not self.header & 0x20 and wrong not in ("takes_header_s0", "answer_with_s0" if self.answer else None) else None
        byte = sum(b << i for i, b in enumerate(bits))
        self.raw.append(byte)
        if wrong == "receive_buffer_of_16" and len(self.raw) > 16:
            return 4
        if self.await_ == "count":
            if k and wrong != "takes_mark_as_count":
                return 4
            if (byte < 3 and wrong != ("takes_count_2" if byte == 2 else "takes_count_0_and_1")) or (byte > 64 and wrong != "takes_count_65"):
                return 4
            if len(self.payload) + byte > 64 and wrong not in ("takes_long_run", "takes_count_65"):
                return 4
            self.count, self.await_ = byte, "value"
            return None
        if self.await_ == "value":
            if k and wrong != "takes_mark_as_value":
                return 4
            self.payload += [byte] * self.count
            self.await_ = "any"
            return None
        if wrong == "f0_is_run_without_k" and byte == 0xF0:
            k = 1
        if k == 0 or byte == 0xF0:
            if self.held is not None:
                self.payload += [] if k and wrong == "held_byte_lost_at_run" else [self.held]
                self.held = None
                if len(self.payload) > 64 and wrong != ("takes_65_single" if k == 0 else "takes_65_run"):
                    return 4
            if k:
                self.await_ = "count"
            else:
                self.held = byte
            return None
        if byte != 0x0F:
            return None if wrong == "takes_unknown_mark" else 4
        if self.held is None:
            return 4 if wrong != "takes_no_check" else 1
        x = self.header
        for i, b in enumerate(self.payload):
            n = (i + 1) % 8
            x ^= ((b << n) | (b >> (8 - n))) & 0xFF
        return 0 if x == self.held or wrong == "ignores_check" else 1


class Node:
    def __init__(self, side, pc, pin=0, wrong=None, pace=None):
        self.side, self.pc, self.pin = side, pc, pin
        self.wrong = os.environ.get("NODE_WRONG", "") if wrong is None else wrong
        self.lag, self.look, self.late, self.wait, self.edge, self.drift, setup = PACES[pace or os.environ.get("NODE_PACE", "middle")]
        self.lag = {"starts_late": 130.0, "starts_in_a_break": 2.0}.get(self.wrong, self.lag)
        self.look = {"looks_at_10": 10.0, "looks_at_16": 16.0}.get(self.wrong, self.look)
        self.wait = {"reports_late": 700.0}.get(self.wrong, self.wait)
        side.drive(pin, None)
        self.rise = now() + setup               # W is high since then, or since power-on
        self.erred = self.was_high = False      # only for the mistakes times_from_error and remembers_high_wire
        self.stash = []                         # only for mistakes: bytes that were taken too early
        if self.wrong == "ignores_power_on":
            self.rise -= 1500
        self.tasks = [cocotb.start_soon(self._wire()), cocotb.start_soon(self._work())]

    def stop(self):
        self.side.drive(self.pin, None)
        for task in self.tasks:
            task.cancel()

    # ---- the wire
    def _put(self, bit):
        self.side.drive(self.pin, 0 if bit == 0 else 1 if self.wrong == "drives_high" else None)

    def _get(self):
        return self.side.level(self.pin)

    async def _wire(self):
        fell = now()
        while True:
            await self.side.line(self.pin).value_change
            if self._get() == 0:
                fell = now()
                self.was_high |= fell - self.rise >= 1500
            elif not (self.wrong == "ignores_short_break" and now() - fell < 20 or self.wrong == "times_from_error" and self.erred):
                self.rise = now()

    async def _fall(self, limit):
        """The time of the next falling edge, or None if there is none up to `limit`."""
        while now() < limit:
            await First(self.side.line(self.pin).value_change, Timer(max(1, round((limit - now()) * 1000)), "ns"))
            if self._get() == 0:
                return now()
        return None

    # ---- the computer (Section 10)
    async def _work(self):
        while True:
            header, data = await self._command()
            await self._serve(header, data)
            self.was_high = False

    async def _take(self):
        return self.stash.pop(0) if self.stash else await self.pc.take()

    async def _waiting(self):
        """Only for mistakes: the next byte of the computer if it is there already, or None."""
        task = cocotb.start_soon(self.pc.take())
        await First(task, Timer(1, "us"))
        if task.done():
            return task.result()
        task.cancel()
        return None

    async def _command(self):
        take, wrong = self._take, self.wrong
        while True:
            if await take() != 0x01:
                if wrong != "silent_on_bad_byte":
                    await self._report([0x20, 0x09], now())
                while wrong == "flushes_after_20_09" and await self._waiting() is not None:
                    pass
                continue
            header, n = await take(), await take()
            if wrong == "starts_without_data":
                return header, [0] * n
            large = n > (63 if wrong == "takes_n63" else 62) and not (wrong == "n_is_signed" and n > 127)
            bad = bool(header & 0x20 and wrong != "takes_s1") or large
            if bad and wrong == "drops_nothing":
                await self._report([0x20, 0x09], now())
                continue
            data = [await take() for _ in range(n)]
            if not bad:
                return header, data
            await self._report([0x20, 0x09], now())
            if wrong == "drops_twice" and header & 0x20 and large:
                data = [await take() for _ in range(n)]
                await self._report([0x20, 0x09], now())

    async def _report(self, data, cause):
        await until(cause + self.wait)
        if self.wrong == "does_not_wait_for_report":
            cocotb.start_soon(self.pc.give(data))
        else:
            await self.pc.give(data[:4] if self.wrong == "loses_bytes" else data)

    # ---- one command
    async def _serve(self, header, data):
        wrong, base, chars = self.wrong, now(), self._pack(header, data)
        begun = base
        if wrong == "frame_buffer_of_32":
            chars = chars[:32]
        for turn in range({"three_starts": 3, "five_starts": 5}.get(wrong, 4)):
            if not await self._may_start(begun if wrong == "stuck_from_command" else base, now()):
                await self._report([0x20, 0x07], now())
                return
            how, at, bits = await self._send(chars)
            if how == "conflict":
                await self._report([0x20, 0x08], at)
                return
            if how == "sent":
                await self._answer(at)
                return
            code, got, base = await self._read(at, bits)
            if code and wrong == "times_from_error":
                self.erred, self.rise = True, base
            if code == 0:
                heard = got.payload[::-1] if wrong == "partner_payload_backwards" else got.payload
                if wrong == "loses_order_after_8":
                    heard = heard[:8] + heard[:7:-1]
                await self._report([0x10 if wrong == "partner_frame_as_answer" else 0x11, got.header, len(heard)] + heard, base)
            elif wrong != "hides_bad_partner_frame":
                await self._report([0x21, code], base)
            if wrong == "never_repeats":
                break
            if wrong == "repeats_other":
                chars = self._pack(header ^ 1, data)
            if wrong == "shared_memory":            # 100 bytes: its own payload from the start, the received one from the end
                memory = (data + [0] * 100)[:100 - len(got.payload)] + got.payload[::-1]
                chars = self._pack(header, memory[:len(data)])
            if wrong == "next_command_spoils_a_repeat":
                byte = await self._waiting()
                if byte is not None:
                    self.stash.append(byte)
                    chars = self._pack(header, [byte] + data[1:])
        await self._report([0x20, 0x06], base)

    async def _may_start(self, base, b):
        """Section 8: waits for the moment of the start, after the moment b. False: W was not high for 1500 within 100 ms after
        base, which is b for a new command and the end of receiving for a repeat."""
        limit = base + {"stuck_after_50": 50000, "stuck_never": 1e9}.get(self.wrong, 100000)
        high = 1400 if self.wrong == "starts_after_1400" else 1500
        while True:
            free = self._get() == 1 or self.wrong == "starts_in_a_break"
            go = max(self.rise + high, b)
            if self.wrong == "remembers_high_wire" and self.was_high:
                go = b
            if self.wrong == "high_time_wraps" and b > self.rise:
                go = max(b, self.rise + (b - self.rise) // 4096 * 4096 + 1500)
            t = go + self.lag if free and go <= limit else limit
            if now() >= t:
                return free and go <= limit
            change = self.side.line(self.pin).value_change
            await First(change, Timer(max(1, round((t - now()) * 1000)), "ns"))
            if now() < t:
                await Timer(1, "ns")            # _wire() has seen the change by then

    # ---- sending
    def _pack(self, header, data):
        """[K, byte] of every character."""
        wrong = self.wrong
        x = header
        for i, b in enumerate(data):
            n = 0 if wrong == "check_not_turned" else (i + 1) % 8
            x ^= ((b << n) | (b >> (8 - n))) & 0xFF
        out, i = [[0, header]], 0
        body = data + [x] if wrong == "packs_check" else data
        least, most, run = {"runs_from_2": 2, "runs_from_4": 4}.get(wrong, 3), 15 if wrong == "short_runs" else 64, False
        while i < len(body):
            n = 1
            while i + n < len(body) and body[i + n] == body[i] and n < most:
                n += 1
            run = n >= least and not (run and wrong == "splits_a_run_after_a_run")
            out += [[1, 0xF0], [0, n], [0, body[i]]] if run else [[0, body[i]]] * n
            i += n
        out += [] if wrong == "packs_check" else [[0, x]]
        return out + ([] if wrong == "no_end" else [[1, 0x0F]])

    async def _send(self, chars):
        """Returns ("sent", E, None), ("conflict", time of the look, None) or ("lost", own start edge, bits read)."""
        wrong, t0, self.erred = self.wrong, now(), False
        period = 286.3 if wrong == "slow_characters" else 286.0 + self.drift
        for i, (k, byte) in enumerate(chars):
            s = t0 + period * i
            high_first = i == 0
            if wrong == ("header_low_first" if i == 0 else "payload_high_first"):
                high_first = not high_first
            bits = [0, k] + [byte >> n & 1 for n in (range(7, -1, -1) if high_first else range(8))] + [1]
            for n, bit in enumerate(bits):
                await until(s + 26 * n + (0.2 if wrong == "late_change" and n == 5 else self.edge if n else 0))
                self._put(bit)
                await until(s + 26 * n + self.look)
                if bit and self._get() == 0:
                    if i == 0 and n == 10 and wrong == "header_stop_is_conflict":
                        return "conflict", now(), None
                    if i == 0 and wrong not in ("drives_after_loss", "ignores_header_stop" if n == 10 else None):
                        return "lost", t0, bits[:n] + [0]
                    missed = {1: ["misses_conflict_in_k"], 10: ["misses_conflict_in_stop"]}.get(n, [])
                    if n == 10 and i == len(chars) - 1:
                        missed.append("misses_last_stop")
                    if i > 0 and wrong not in ["ignores_conflict"] + missed:
                        return "conflict", now(), None
        if wrong == "low_after_end":
            await until(s + 300)
            self._put(0)
            await until(s + 310)
            self._put(1)
        await until(s + 286)
        self._put(1)
        return "sent", s + 286, None

    # ---- reading
    async def _read(self, s, bits, answer=False):
        """Reads a frame whose first character began at s; `bits` of it are read already. Returns (code, Reading, time)."""
        wrong, got, joint = self.wrong, Reading(self.wrong, answer), not answer
        while True:
            for n in range(len(bits), 11):
                await until(s + 26 * n + self.look)
                bits.append(self._get())
                if n == 0 and bits[0] == 1 and wrong != "ignores_start_bit":
                    return 3, got, now()
            code = got.take(bits[1], bits[2:10])
            if code == 4 and wrong == "format_first":
                return 4, got, now()
            if bits[10] == 0 and wrong not in ("ignores_stop_bit", "misses_joint_stop" if joint else None):
                return 3, got, now()
            if code is not None:
                return code, got, now()
            wait = {"end_after_350": 350, "end_after_900": 900}.get(wrong, 400)
            if wrong == "no_time_out_after_joint" and joint or wrong == "no_time_out_in_a_run" and got.await_ in ("count", "value"):
                wait = 1e6
            following, joint = await self._fall(s + wait + self.late), False
            if following is None:
                return 2, got, now()
            s, bits = s + 286 if wrong == "reads_on_a_grid" else following, []

    async def _answer(self, e):
        """Section 7."""
        wrong = self.wrong
        if wrong == "deaf_for_100":
            await until(e + 100)
        if wrong == "refuses_waiting_byte_at_once":
            byte = await self._waiting()
            if byte is not None and byte != 0x01:
                await self.pc.give([0x20, 0x09])
            elif byte is not None:
                self.stash.append(byte)
        limit = e + {"answer_until_950": 950, "answer_until_1300": 1300}.get(wrong, 1100) + self.late
        s = await self._fall(limit)
        while wrong == "filters_first_start_bit" and s is not None:
            await until(s + self.look)
            if self._get() == 0:
                break
            s = await self._fall(limit)
        if s is None:
            await self._report([0x20, 0x05], now())
            if wrong == "reads_late_answer":
                s = await self._fall(e + 1400)
                if s is not None:
                    code, got, at = await self._read(s, [], True)
                    await self._report([0x10, got.header, len(got.payload)] + got.payload if code == 0 else [0x20, code], at)
            return
        code, got, at = await self._read(s, [], True)
        if code:
            await self._report([0x20, code], at)
            return
        data = got.raw[:-2] if wrong == "reports_packed" else got.payload
        await self._report([0x10, got.header, len(data)] + data, at)
