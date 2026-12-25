#!/bin/bash
# 6.1 bring-up 동안 ZCU104(<private address>) 링크를 1 초마다 ping 해 손실·지연을 기록하고, 정지 파일이 생기면 요약을 내는 감시기
# usage: linkwatch.sh <out file> <stop file>
O=${1:?out}; S=${2:?stop}; n=0; lost=0; : > $O
while [ ! -e $S ]; do n=$((n+1)); r=$(ping -c1 -W1 <private address> | grep -oE 'time=[0-9.]+' || true); [ -z "$r" ] && lost=$((lost+1)); echo "$(date +%T) ${r:-LOST}" >> $O; sleep 1; done
echo "LINKWATCH sent $n lost $lost" | tee -a $O
