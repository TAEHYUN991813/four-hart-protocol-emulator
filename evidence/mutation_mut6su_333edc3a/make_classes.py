# MUT6-SU 생존 변이 분류(미도달/공백)와 근거를 classes.json 으로 쓰는 도구. 형식 등가는 records 의 equiv 기록으로 따로 센다
import json
o = json.load(open('open_cases.json'))
feq = set(json.load(open('equiv_formal_ids.json')))
muts = {m['id']: m for m in json.load(open('mutants_main.json'))['mutants']}
cls = {}
def put(i, c, note): cls[i] = {"class": c, "note": note}
for i, d in o.items():
    if i in feq or d['killed'] or not d['weak_seen']:
        continue
    m = muts[i]; ln = m['line']
    if not d['infected_cases']:
        if ln == 283:
            put(i, 'unreached', '825 case 모두 미감염: 비트 연속 계수(run)가 포화값 15 에 닿는 경우가 없습니다(stuffing 문턱 stn 이 그보다 작습니다).')
        elif ln == 284:
            put(i, 'unreached', '825 case 모두 미감염: S_EQ 규칙의 run != 0 비교가 run != 15 로 바뀌지만, 두 비교의 결과가 달라 run_a 가 바뀌는 순간이 없습니다. 원인 판독은 하지 않았습니다.')
        else:
            put(i, 'unreached', '825 case 모두 미감염입니다.')
        continue
    if not d['open']:
        n = len(d['infected_cases'])
        why = ''
        if ln == 623:
            why = '단위 타이머를 다시 적재할 때 분주값 비교(divi == 0)가 divi == 255 로 바뀌지만, 분주값 255 나 0 에서 단위 길이를 확인하는 case 가 없습니다.'
        put(i, 'gap', f'감염 case {n}개를 모두 변이를 넣고 실행했고 모두 통과했습니다. ' + why)
json.dump(cls, open('classes.json', 'w'), ensure_ascii=False, indent=1)
from collections import Counter
print(len(cls), Counter(v['class'] for v in cls.values()))
