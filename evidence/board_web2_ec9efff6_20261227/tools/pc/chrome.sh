#!/bin/bash
# 가상 화면에 진짜 크롬 창을 띄워 칩의 페이지를 열고, 창을 찍고, 마우스로 "1" 을 눌러 다시 찍은 뒤, 머리 없는 크롬으로 페이지의 글을 적는 스크립트(이름 공간 안에서 돌림)
# usage: chrome.sh <folder of the results>        WAIT=<seconds to wait after a click>
# The place of the click is taken from the picture: the left end of what has the color of a link (0000EE) is the link "1".
set -u; O=$1; WAIT=${WAIT:-2}; U=$(mktemp -d /dev/shm/web_chrome.XXXXXX); export HOME=$U XDG_RUNTIME_DIR=$U; unset DBUS_SESSION_BUS_ADDRESS
export LANGUAGE=en LC_ALL=C.UTF-8
F="--no-sandbox --test-type --disable-gpu --no-first-run --no-default-browser-check --disable-background-networking --disable-component-update --disable-sync --password-store=basic --disable-features=Translate"
Xvfb -displayfd 3 -screen 0 900x420x24 -nolisten tcp 3> $U/display > $U/xvfb.txt 2>&1 & XP=$!
for i in $(seq 100); do [ -s $U/display ] && break; sleep 0.1; done
export DISPLAY=:$(cat $U/display)
google-chrome $F --user-data-dir=$U/a --window-position=0,0 --window-size=900,420 http://<private address>/ > $U/chrome.txt 2>&1 & CP=$!
W=; for i in $(seq 600); do W=$(xdotool search --onlyvisible --name "From the chip" 2>/dev/null | head -1); [ -n "$W" ] && break; sleep 0.1; done
[ -n "$W" ] || { echo "CHROME_FAIL no window with the page"; tail -3 $U/chrome.txt; import -window root "$O/chrome_fail.png"; kill $CP $XP; wait; rm -rf $U; exit 1; }
sleep "$WAIT"; import -window root "$O/chrome_1.png"
read -r X Y WD HT < <(convert "$O/chrome_1.png" -fill black +opaque '#0000EE' -trim -format '%X %Y %w %h\n' info:); X=$((X + 5)); Y=$((Y + HT / 2)); echo "CHROME_CLICK $X $Y"
xdotool mousemove $X $Y click 1; sleep "$WAIT"; xdotool mousemove 800 390; sleep 0.3; import -window root "$O/chrome_2.png"
kill $CP; wait $CP 2>/dev/null; kill $XP; wait $XP 2>/dev/null
timeout 60 google-chrome --headless=new $F --user-data-dir=$U/b --timeout=50000 --dump-dom http://<private address>/ > "$O/chrome_dom.txt" 2> $U/dom_err.txt; RC=$?
google-chrome --version > "$O/chrome_version.txt" 2>/dev/null
rm -rf $U; echo "CHROME_END rc $RC"; exit $RC
