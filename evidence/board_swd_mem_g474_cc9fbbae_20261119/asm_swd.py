# SWD 실물 시험용 swd_target_gen(DPIDR 0x1BA01477 at 0x0C, AP IDR 0x04770002 at 0x3C)과 swd_host 펌웨어를 통합 tree 어셈블러로 JSON 이미지로 만드는 스크립트
import json, sys
T = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/d66ant_prep_simv"
sys.path.insert(0, T + "/tools")
from peasm import assemble
out = {}
for name in ("swd_target_gen", "swd_host", "swd_host_gen"):
    words, labels = assemble(open(T + "/firmware/%s.pe" % name, encoding="utf8").read(), {})
    out[name] = {"words": words, "hart1": labels.get("hart1", 0), "harts": 1}
    print(name, len(words), "words")
# swd_target_gen settings (docs/swd.md: written by the host before the run, no default)
out["swd_target_gen"]["data"] = {"12": [0x77, 0x14, 0xA0, 0x1B],   # 0x0C DPIDR 0x1BA01477, LSB first
                                 "60": [0x02, 0x00, 0x77, 0x04]}   # 0x3C AP IDR 0x04770002
json.dump(out, open("/tmp/claude-1000/-home-th/c85835c7-0b76-43fe-85c3-c3330bbdf064/scratchpad/demo/host/images_swd.json", "w"))
