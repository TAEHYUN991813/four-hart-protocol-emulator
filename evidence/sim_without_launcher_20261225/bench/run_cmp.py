# 여러 펌웨어를 같은 설정, 같은 위상 씨앗으로 차례로 돌려 KA SIM 줄에 펌웨어 이름을 붙여 저장하는 실행기 (코어 하나, 한 번에 하나)
# usage: run_cmp.py <out.txt> <firmware,firmware,...> "<T,S;T,S;...>" [key=value for nl_sim ...]
# before the first run after a restart of the PC: build_fast.sh <core>; mkdir -p /dev/shm/jane_nolauncher/final /dev/shm/jane_nolauncher/ej; cp /dev/shm/jane_nolauncher/fast/obj/nl_sim /dev/shm/jane_nolauncher/final/
import os, subprocess, sys, time
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); G = os.path.abspath(os.path.join(HERE, "..", ".."))
R = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225"
M = "/dev/shm/jane_nolauncher/final"
sys.path.insert(0, R + "/tools")
from peasm import assemble
FW = {  # name: (source, defines, harts, bit length told by the host)
    "launcher": (R + "/fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe", {}, 1, "0"),
    "launcher_opt": (G + "/fw/spi_device_pel_opt.pe", {"TOLD": 1, "OFFLATE": 127}, 1, "0"),
    "edge2_told": (G + "/fw/spi_device_edge_auto2.pe", {"TOLD": 1}, 3, "same"),
    "edge2_self": (G + "/fw/spi_device_edge_auto2.pe", {"TOLD": 0}, 3, "0"),
    "edge1_told": (G + "/fw/spi_device_edge_auto2_1h.pe", {"TOLD": 1}, 1, "same"),
    "edge1_self": (G + "/fw/spi_device_edge_auto2_1h.pe", {"TOLD": 0}, 1, "0"),
    "launcher_fast": (G + "/fw/spi_device_pel_fast.pe", {"TOLD": 1}, 1, "0"),
    "edge_fast": (G + "/fw/spi_device_edge_fast.pe", {"TOLD": 1}, 1, "same"),
}
if __name__ == "__main__":
    out, names, sets, extra = sys.argv[1], sys.argv[2].split(","), sys.argv[3], sys.argv[4:]
    with open(out, "w") as f:
        for n in names:
            src, d, h, t = FW[n]
            w, lab = assemble(open(src, encoding="utf8").read(), d)
            open(f"{M}/{n}.hex", "w").write("\n".join("%04x" % x for x in w) + "\n")
            t0 = time.time()
            p = subprocess.run(["taskset", "-c", "9", "nice", "-n", "10", M + "/nl_sim", f"fw={M}/{n}.hex", f"h1={lab.get('hart1', 0)}", f"harts={h}", f"told={t}", f"sets={sets}", *extra], capture_output=True, text=True)
            if p.returncode: sys.exit(p.stderr)
            for l in p.stdout.splitlines():
                if l.startswith("KA SIM"): f.write(f"{n} {l}\n")
            f.flush()
            print(f"{time.strftime('%T')} {os.path.basename(out)} {n}: {len(w)} words, {time.time() - t0:.1f} s", flush=True)
