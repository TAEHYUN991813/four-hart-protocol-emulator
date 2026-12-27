# isa_step.v 를 Icarus Verilog 에서 해석기처럼 돌려, 설명서로 손계산한 결과와 맞춰 보는 검사기
"""Runs isa_step.v as an interpreter and compares it with results worked out by hand from the manual.

    taskset -c 1 nice -n 19 python3 isa_check.py            all cases; prints ISA_CHECK PASS (<n> cases)
    taskset -c 1 nice -n 19 python3 isa_check.py --model x  another file in place of isa_step.v (for the planted faults)

The test bench is generated from the port list, so a port that is renamed or resized cannot be left unconnected.
Python holds the state between the ticks, the program, the memory and the queues; the Verilog does every step.
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.path.join(HERE, 'tmp')

BENCH = """// isa_check.py 가 포트 목록에서 만드는 시험대: 표준 입력의 한 줄(입력 벡터)마다 출력 벡터 한 줄을 낸다
module tb_isa_step;
    reg  [{ni}:0] iv;
    wire [{no}:0] ov;
    integer got;
    isa_step dut (
{conn}
    );
    initial begin
        got = $fscanf(32'h8000_0000, "%h", iv);
        while (got == 1) begin
            #1 $display("%h", ov);
            $fflush;
            got = $fscanf(32'h8000_0000, "%h", iv);
        end
        $finish;
    end
endmodule
"""


def capped(seconds, *cmd):
    """The command with at most 2 GB of memory and a time limit: a mistake ends the program and not the computer."""
    return ['/bin/bash', '-c', 'ulimit -v 2097152; exec timeout %d "$@"' % seconds, 'capped'] + list(cmd)


class Model:
    """isa_step.v running in vvp; step(inputs) gives a dict of all outputs."""

    def __init__(self, path):
        text = open(path, encoding='utf-8').read()
        ports = re.findall(r'^\s*(input|output)\s+(?:wire|reg)\s*(?:\[(\d+):(\d+)\])?\s*(\w+)', text, re.M)
        self.ins, self.outs = [], []
        for way, hi, lo, name in ports:
            width = int(hi) - int(lo) + 1 if hi else 1
            (self.ins if way == 'input' else self.outs).append((name, width))
        conn, self.pos = [], {}
        for vec, group in (('iv', self.ins), ('ov', self.outs)):
            at = 0
            for name, width in group:
                conn.append('        .%s(%s[%d +: %d])' % (name, vec, at, width))
                self.pos[name] = (at, width)
                at += width
            if vec == 'iv':
                ni = at
        os.makedirs(TMP, exist_ok=True)
        tag = os.path.splitext(os.path.basename(path))[0]
        tb, exe = os.path.join(TMP, 'tb_%s.v' % tag), os.path.join(TMP, 'tb_%s.vvp' % tag)
        with open(tb, 'w', encoding='utf-8') as f:
            f.write(BENCH.format(ni=ni - 1, no=at - 1, conn=',\n'.join(conn)))
        subprocess.run(capped(120, 'iverilog', '-g2005', '-Wall', '-o', exe, tb, path), check=True)
        self.p = subprocess.Popen(capped(600, 'vvp', '-n', exe), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.steps = 0

    def step(self, values):
        vec = 0
        for name, width in self.ins:
            v = values[name]
            assert 0 <= v < (1 << width), (name, v)
            vec |= v << self.pos[name][0]
        self.p.stdin.write('%x\n' % vec)
        self.p.stdin.flush()
        line = self.p.stdout.readline().strip()
        self.steps += 1
        if not line or re.search('[xzXZ]', line):
            raise RuntimeError('outputs are not all 0 or 1: %r' % line)
        out = int(line, 16)
        return {n: (out >> self.pos[n][0]) & ((1 << w) - 1) for n, w in self.outs}

    def close(self):
        self.p.stdin.close()
        self.p.wait()


STATE = ['z', 'c', 'pc', 'ret', 'halted', 'late', 'count', 'period', 'freeze', 'prescale', 'unit', 'crc', 'poly', 'out',
         'oe', 'ev', 'tg_n', 'tg_k', 'tg_m', 'tg_left', 'tg_acc', 'tg_pend', 'tg_late']
REGS = ['r%d' % i for i in range(8)]
# A quiet world: the hart runs, the FIFOs are empty, nothing is refused.
WORLD = dict(run=1, run_b=1, pins=0, gpi=0, in_empty=1, in_data=0, out_full=0, peer_empty=1, peer_data=0, peer_full=0,
             mem_refused=0, mem_rdata=0, fb_locked=0, pel_busy=0, per=0, dly=0, cal=0, pb_owner=0, pb_ready=1, pb_rdata=0,
             tx_busy=0, rx_busy=0, rx_good=0, rx_len=0,
             fire_a=0, fire_a_pin=0, fire_a_val=0, fire_a_oe=0, fire_b=0, fire_b_pin=0, fire_b_val=0, fire_b_oe=0)
# The q_ outputs that ask for something; the other q_ outputs are their fields.
ASKS = ['in_pop', 'out_push', 'peer_pop', 'peer_push', 'mem', 'mem_drop', 'steal', 'arm', 'pelsel', 'cap_on', 'cap_off',
        'gpo', 'dly', 'rx_arm', 'tx_frame', 'pb_rd', 'pb_wr']
# The state from which one() starts: every register different, timer and tick generator in the middle of a period.
BEFORE = dict(r0=0x10, r1=0x21, r2=0x32, r3=0x43, r4=0x54, r5=0x65, r6=0x76, r7=0x87, pc=0x0A5, ret=0x2C7, halted=0,
              late=0, count=0x0123, period=0x0456, freeze=0, prescale=0, unit=0, crc=0x1D0F, poly=0x8005, out=0x5A, oe=0x3C,
              ev=0b0101, tg_n=100, tg_k=0, tg_m=0, tg_left=50, tg_acc=0, tg_pend=0, tg_late=0)
RESET = {k: 0 for k in STATE + REGS}


def w(layout):
    """An instruction word written like the manual's layouts: '0100 001 010 00 0 001'."""
    bits = layout.replace(' ', '').replace('_', '')
    assert len(bits) == 16 and set(bits) <= {'0', '1'}, layout
    return int(bits, 2)


class Check:
    def __init__(self, model):
        self.m, self.cases, self.bad, self.forms = model, 0, [], {}

    def raw(self, word, state, world):
        vals = {'instr': word, 's_r': sum(state[r] << (8 * i) for i, r in enumerate(REGS))}
        vals.update({'s_' + k: state[k] for k in STATE})
        vals.update({'w_' + k: v for k, v in dict(WORLD, **world).items()})
        o = self.m.step(vals)
        new = {k: o['n_' + k] for k in STATE}
        new.update({r: (o['n_r'] >> (8 * i)) & 0xFF for i, r in enumerate(REGS)})
        if o['ends'] and o['form']:
            self.forms.setdefault(o['form'], word)
        return new, o

    def fail(self, name, text):
        self.bad.append('%s: %s' % (name, text))

    def one(self, name, word, before=None, world=None, after=None, ask=None, **misc):
        """One tick. Everything that is not named in after or ask must stay as it was, but for what every tick does:
        the PC goes on by one, the timer count drops by one, the tick generator counts two clocks."""
        before, world, after, ask = before or {}, world or {}, after or {}, ask or {}
        self.cases += 1
        for zc in range(4):
            st = dict(BEFORE, z=zc >> 1, c=zc & 1)
            if any(k in before and before[k] != st[k] for k in 'zc'):
                continue
            st.update(before)
            new, o = self.raw(word, st, world)
            want = dict(st, pc=(st['pc'] & 0x200) | ((st['pc'] + 1) & 0x1FF), count=max(st['count'] - 1, 0),
                        tg_left=st['tg_left'] - 2 if st['tg_n'] else 0)
            want.update({k: v for k, v in after.items() if k in want})
            for k in want:
                if new[k] != want[k]:
                    self.fail(name, 'z%d c%d: %s is %#x, by hand %#x' % (zc >> 1, zc & 1, k, new[k], want[k]))
            flat = dict(a_out=want['out'], a_oe=want['oe'], late_status=want['late'] | want['tg_late'], defined=1, exec=1,
                        ends=1)
            flat.update({k: v for k, v in after.items() if k not in want})
            flat.update(misc)
            flat.update({'q_' + a: 0 for a in ASKS})
            flat.update({'q_' + k: v for k, v in ask.items()})
            for k, v in flat.items():
                if o[k] != v:
                    self.fail(name, 'z%d c%d: %s is %#x, by hand %#x' % (zc >> 1, zc & 1, k, o[k], v))

    def run(self, name, prog, ticks, init=None, world=None, want=None, start=0, mem=None, fifo_in=(), peer_in=(), room=4):
        """A program from the reset state for a number of ticks. world(t, hart) gives what differs from the quiet world.
        Returns the trace: a list of (state after the tick, all outputs)."""
        self.cases += 1
        st = dict(RESET, pc=start)
        st.update(init or {})
        self.mem = dict(mem or {})
        self.fin, self.pin, self.fout, self.pout, self.dly = list(fifo_in), list(peer_in), [], [], [0] * 8
        trace = []
        for t in range(ticks):
            wo = dict(in_empty=int(not self.fin), in_data=self.fin[0] if self.fin else 0, out_full=int(len(self.fout) >= room),
                      peer_empty=int(not self.pin), peer_data=self.pin[0] if self.pin else 0,
                      peer_full=int(len(self.pout) >= room), dly=sum(v << (8 * i) for i, v in enumerate(self.dly)))
            wo.update(world(t, st) if world else {})
            word = prog.get(st['pc'], 0) if isinstance(prog, dict) else (prog[st['pc'] - start] if 0 <= st['pc'] - start < len(prog) else 0)
            new, o = self.raw(word, st, wo)
            if o['q_mem'] and not o['q_mem_we']:                     # the memory answers with the byte at the address
                wo['mem_rdata'] = self.mem.get(o['q_mem_addr'], 0)
                new, o = self.raw(word, st, wo)
            if o['q_mem'] and o['q_mem_we'] and not wo.get('mem_refused') and not o['q_mem_drop']:
                self.mem[o['q_mem_addr']] = o['q_mem_wdata']
            if o['q_in_pop']:
                self.fin.pop(0)
            if o['q_peer_pop']:
                self.pin.pop(0)
            if o['q_out_push']:
                self.fout.append(o['q_fifo_data'])
            if o['q_peer_push']:
                self.pout.append(o['q_fifo_data'])
            if o['q_dly']:
                self.dly[o['q_dly_sel']] = o['q_dly_data']
            st = new
            trace.append((new, o))
        for k, v in (want or {}).items():
            if st[k] != v:
                self.fail(name, 'after %d ticks %s is %#x, by hand %#x' % (ticks, k, st[k], v))
        return trace

    def same(self, name, got, want):
        """A further comparison of the case that ran last."""
        if got != want:
            self.fail(name, 'got %r, by hand %r' % (got, want))


def form_names(path):
    """The localparam list of the model: {number: name}."""
    return {int(n): f for f, n in re.findall(r"\bF_(\w+)\s*=\s*7'd(\d+)", open(path, encoding='utf-8').read())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.path.join(HERE, 'isa_step.v'))
    ap.add_argument('--only', help='comma separated case files, for work on one group')
    args = ap.parse_args()
    sys.path.insert(0, HERE)
    groups = args.only.split(',') if args.only else sorted(
        f[:-3] for f in os.listdir(HERE) if re.match(r'cases_\d+_\w+\.py$', f))
    m = Model(args.model)
    ck = Check(m)
    for g in groups:
        before = ck.cases
        __import__(g).cases(ck)
        print('%-22s %4d cases, %d faults so far' % (g, ck.cases - before, len(ck.bad)))
    names = form_names(args.model)
    missing = [names[n] for n in sorted(names) if n and n not in ck.forms]
    if not args.only:
        for f in missing:
            ck.bad.append('form %s was never run to its end' % f)
    m.close()
    for b in ck.bad[:40]:
        print('  ' + b)
    print('%d of %d forms run, %d ticks' % (len(ck.forms), len(names) - 1, m.steps))
    if ck.bad:
        print('ISA_CHECK FAIL (%d faults in %d cases)' % (len(ck.bad), ck.cases))
        return 1
    print('ISA_CHECK PASS (%d cases)' % ck.cases)
    return 0


if __name__ == '__main__':
    sys.exit(main())
