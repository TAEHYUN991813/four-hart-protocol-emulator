# formal 스크립트가 시작할 때 Yosys 판이 formal/README.md 가 기록한 YoWASP Yosys 0.55 인지 확인하고, 아니면 설치 명령을 출력하고 멈추게 하는 공용 함수
# Usage (sourced): . formal/yosys_version.sh; need_yosys "$YOSYS"
# The logged runs used YoWASP Yosys 0.55 (formal/README.md, Tools); later versions change
# commands the scripts use (0.69 rejects `abc -g AND -fast`), so another version stops here.
FORMAL_YOSYS_VERSION=0.55
need_yosys() {
  local y=$1 v
  command -v "$y" > /dev/null || { echo "TOOL_MISSING $y (see formal/README.md)"; exit 2; }
  v=$("$y" -V 2>/dev/null | head -1 | sed -n 's/^Yosys \([0-9][0-9]*\.[0-9][0-9]*\).*/\1/p')
  if [ "$v" != "$FORMAL_YOSYS_VERSION" ]; then
    echo "YOSYS_VERSION $y is Yosys ${v:-unknown}, the logged runs used $FORMAL_YOSYS_VERSION (formal/README.md, Tools). Install it:"
    echo "  python3 -m venv <venv> && <venv>/bin/pip install yowasp-yosys==0.55.0.0.post944"
    echo "  export YOSYS=<venv>/bin/yowasp-yosys SMTBMC=<venv>/bin/yowasp-yosys-smtbmc"
    exit 2
  fi
}
