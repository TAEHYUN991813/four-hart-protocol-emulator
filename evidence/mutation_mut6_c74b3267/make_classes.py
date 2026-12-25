# 생존 변이 분류(등가/미도달/공백)와 근거를 classes.json 으로 쓰는 도구. open_cases.json 과 소스 판독 결과를 묶는다
import json
o = json.load(open('open_cases.json'))
muts = {m['id']: m for m in json.load(open('mutants.json'))['mutants']}
cls = {}
def put(i, c, note): cls[i] = {"class": c, "note": note}
for i, d in o.items():
    m = muts[i]; f, ln = m['file'], m['line']
    if d['open'] or not d['weak_seen']:
        continue
    if not d['infected_cases']:
        if m['module'] == 'pe_ffmem':
            put(i, 'equivalent', 'pe_ffmem 은 칩 어디에서도 인스턴스되지 않습니다(src 에 인스턴스 없음, 파일 목록에만 있음). 변이가 칩 동작을 바꿀 수 없습니다.')
        elif m['module'] == 'pe_shm' and ln == 299:
            put(i, 'unreached', '748 case 모두 미감염: 하트 적재가 쓰기 대기열에서 전달(x_fwd)되는 경우가 없습니다.')
        elif m['module'] == 'pe_shm':
            put(i, 'unreached', '748 case 모두 미감염: 쓰기 대기열에 두 단어 이상이 쌓이거나 대기열 단어에 쓰기가 합쳐지는 경우가 없습니다.')
        elif m['module'] == 'project':
            put(i, 'unreached', '748 case 모두 미감염: core1 run 벡터에서 go[3:2] 와 go[2:1] 이 다른 순간이 없습니다.')
        else:
            put(i, 'unreached', '748 case 모두 미감염입니다.')
        continue
    n = len(d['infected_cases'])
    base = f'감염 case {n}개를 모두 변이를 넣고 실행했고 모두 통과했습니다. '
    mod = m['module']
    if mod == 'pe_eth_rx' and ln == 161:
        why = '주소 필터가 7번째 바이트까지 보게 되지만, 그 바이트로 판정이 바뀌는 프레임이 없습니다.'
    elif mod == 'pe_eth_rx':
        why = '프리앰블 교번 계수(alt)의 시작값이나 포화값이 바뀌지만, 시험 프리앰블은 SFD 문턱(ALT_MIN 16)보다 충분히 길어 판정이 같습니다. 문턱 근처 길이의 프리앰블을 보내는 case 가 없습니다.'
    elif mod == 'pe_rmii':
        why = '프리앰블 계수(lq/pre)의 시작값, 포화값이나 dibit 계수 시작값이 바뀌지만, 시험 프리앰블이 문턱보다 충분히 길어 판정이 같습니다.'
    elif mod == 'pe_spw':
        why = 'Null 송신 시작 때 tcnt 시작값이 바뀌지만 첫 Null 뒤 비교되는 출력이 같습니다.'
    elif mod == 'pe_usb_fs' and ln == 332:
        why = '홀수 길이 패킷의 마지막 단어 아래 바이트(채움 바이트)가 바뀌지만, 이 바이트를 확인하는 case 가 없습니다.'
    elif mod == 'pe_usb_fs' and ln in (266, 281, 291):
        why = 'SE0 계수(sr)나 tf[4] 의 시작값이 바뀌지만, 시험 SYNC/버스 리셋 길이에서는 판정이 같습니다.'
    elif mod == 'pe_shm' and ln in (151, 255, 323, 324, 327, 329, 330):
        why = '바뀌는 값은 쓰기 대기열의 칸 이동, 칸 선택, 대기열 단어 전달과 합치기입니다. 미감염 분석에서 본 대로 대기열에 두 단어 이상 쌓이거나 대기열 단어를 다시 읽는 경우가 없어, 바뀐 값이 출력에 닿지 않는 것으로 봅니다.'
    elif mod in ('pe_mbist', 'pe_mbist_col'):
        why = 'MBIST 의 원소, 연산 순서나 배경 패턴이 바뀌지만, 결함이 없는 SRAM 모델에서는 쓰고 읽는 값이 같아 통과합니다. 이 변화만 드러내는 결함을 넣는 case 가 없습니다.'
    else:
        why = ''
    put(i, 'gap', base + why)
json.dump(cls, open('classes.json', 'w'), ensure_ascii=False, indent=1)
from collections import Counter
print(len(cls), Counter(v['class'] for v in cls.values()))
