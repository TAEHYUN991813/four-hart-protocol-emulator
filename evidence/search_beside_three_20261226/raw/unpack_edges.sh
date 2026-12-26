#!/bin/bash
# 판정기가 읽는 꼴(raw/edges/*.txt.gz)로 edge 기록을 푸는 스크립트
# usage: raw/unpack_edges.sh      then bench/judge.py works on this folder again
set -eu
cd "$(dirname "$0")"
tar -xJf edges.tar.xz
gzip -n edges/*.txt
ls edges | wc -l
