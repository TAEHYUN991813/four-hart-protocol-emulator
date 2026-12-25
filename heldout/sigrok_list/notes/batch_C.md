<!-- 묶음 C(am230x, sda2506, avr_pdi, swim, dcf77) 작업 중 공용 도구에서 찾은 문제와 피해 간 방법 -->
# 묶음 C: 공용 도구에서 찾은 문제

## judge_row.py 의 VCD timescale (묶음 A 가 먼저 적은 것과 같은 문제)

- 01:23 에 공용 judge_row.py 가 고쳐졌습니다(정수 timescale). 고친 판정기로 am230x, sda2506, avr_pdi, dcf77 은 래퍼 없이 AGREES 입니다. 아래는 고치기 전의 기록입니다.

- 증상: am230x 첫 판정이 `ROW_JUDGE am230x DIFFERS (decoded 0 of 22 expected)` 였습니다. 같은 VCD 를 sigrok-cli 에 직접 넣으면 `sr: input/vcd: Parsing timescale failed.` 다음에 `SamplerateError: Cannot decode without samplerate.` 로 끝납니다.
- 원인: `judge_row.py` 의 `vcd()` 가 `float(e.get("samplerate_scale", 1))` 를 곱해 `$timescale 10.0 ns $end` 를 씁니다. sigrok-cli 0.7.2 의 VCD 입력은 소수점이 있는 timescale 을 읽지 못합니다.
- 묶음 C 에 주는 영향: am230x 와 dcf77 은 표본율이 없으면 처음에 `SamplerateError` 로 아무것도 내지 않고(decoded 0), sda2506 은 데이터 모드의 `1e6 / samplerate` 에서 멈춰 읽은 바이트를 잃습니다(21 of 29). avr_pdi 는 표본율을 쓰지 않아 영향이 없습니다(공용 판정기로 AGREES). swim 은 아래 둘째 문제가 따로 있습니다. expect.json 쪽에서는 피할 수 없습니다(`samplerate_scale` 에 무엇을 넣어도 float 이 됩니다).
- 피해 간 방법: 공용 파일은 고치지 않았습니다. 확인용으로 `/dev/shm/sigrok_C/judge_fixed.py`(임시, 저장소 밖)를 만들어 `judge_row.main` 을 그대로 부르되 `write_vcd` 에 넘기는 단위만 정수이면 `int` 로 바꿔 넘겼습니다. 판정 논리, expect, flip 은 judge_row.py 그대로입니다. 각 행 노트의 "판정" 줄에 공용 판정기 결과와 고친 래퍼 결과를 둘 다 적습니다.
- 고치는 법(제안): `write_vcd` 에서 `f"{unit_ns:g}"` 로 쓰거나, `vcd()` 에서 정수이면 `int` 로 넘깁니다. dcf77 의 `samplerate_scale` 25000 은 `10 * 25000 = 250000 ns` 라 `:g` 로 쓰면 `250000` 이 되어 그대로 읽힙니다.

## swim 디코더는 VCD 입력에서 시작하지 못합니다 (sigrok-cli 0.7.2)

- 증상: `sigrok-cli -i x.vcd -I vcd -P swim:swim=p0` 가 timescale 을 정수로 고친 VCD 에서도 `AttributeError: 'Decoder' object has no attribute 'samplerate'` (pd.py 116 행, `start()`) 로 끝나고 `Failed to start decode session.` 을 냅니다.
- 원인: swim 의 `start()` 가 표본율을 읽는데, sigrok-cli 0.7.2 는 VCD 입력의 표본율을 디코더 세션이 시작된 뒤에야 metadata 로 넘깁니다. 같은 기록을 `sigrok-cli -i x.vcd -I vcd -o x.sr -O srzip` 로 세션 파일로 바꾸면 표본율이 시작 전에 알려져 디코딩됩니다(/dev/shm 에서 확인: 진입 순서 일부를 담은 기록에서 `synchronization frame` 이 나옴). VCD 입력 모듈에는 표본율 옵션이 없고(`numchannels, skip, downsample, compress`), `--config samplerate=` 도 듣지 않습니다.
- 영향: judge_row.py(VCD 만 씀)로는 swim 행이 어떤 기록이든 판정되지 않습니다(예외로 끝남). 디코더와 판정기 판 사이의 문제이지 칩 기록의 문제가 아닙니다.
- 피해 간 방법: `/dev/shm/sigrok_C/judge_fixed.py` 에 `VIA_SR=1` 이면 judge_row.py 가 만든 VCD 를 srzip 으로 바꿔 같은 `-P`, `-A` 로 디코딩하는 길을 더했습니다(expect, flip, 비교는 judge_row.py 그대로). swim 노트에는 두 결과를 다 적습니다. 판정기를 고친다면 `.sr` 로 바꾸는 단계를 넣는 것이 가장 작은 변경으로 보입니다.

## 확인용 래퍼 전문 (/dev/shm/sigrok_C/judge_fixed.py, 저장소 밖)

```python
# judge_row.py 를 그대로 부르되 VCD timescale 을 정수 꼴로 쓰게 고친 임시 판정 래퍼(묶음 C 확인용)
import sys
WT = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/sigrok_list_sub3_20261226"
sys.path.insert(0, WT + "/heldout/sigrok_list")
import judge_row as j
orig = j.sj.write_vcd
def wv(path, names, samples, unit_ns=10, t_end=0):
    u = unit_ns
    if float(u).is_integer():
        u = int(u)
    return orig(path, names, samples, unit_ns=u, t_end=t_end)
j.sj.write_vcd = wv
import os, subprocess
if os.environ.get("VIA_SR"):
    # swim: its start() needs the samplerate, which sigrok-cli 0.7.2 gives a VCD input only
    # after start; a srzip session file carries it before. Same stack, same annotations.
    odec = j.sj.decode
    def dec(vcd, pd, ann, extra_in=""):
        sr = vcd[:-4] + ".sr"
        subprocess.run([j.sj.SIGROK, "-i", vcd, "-I", "vcd", "-o", sr, "-O", "srzip"], check=True, capture_output=True)
        cmd = [j.sj.SIGROK, "-i", sr, "-P", pd, "-A", ann, "--protocol-decoder-samplenum"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(r.stderr)
        import re
        out = []
        for line in r.stdout.splitlines():
            m = re.match(r"(\d+)-(\d+) (\S+): (.*)", line)
            if m:
                out.append((int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)))
        os.remove(sr)
        return out
    j.sj.decode = dec
sys.exit(j.main(sys.argv[1:]))
```
