#!/bin/bash
# window-mini wm3 결과(요약, 변이별 로그)를 Windows 쪽 파일 하나로 묶고 실행기 생존을 알리는 도구 (sub2)
cd ~/jane_formal_sub2 && tar czf /mnt/c/Users/Admin/wm3_pull_sub2.tgz mut_wm_summary.txt mlog5 $(ls mutants_wm5/summary.txt mutants_wm5/*/run.log mutants_wm5/*/mutation.txt 2>/dev/null) 2>/dev/null
echo ALIVE $(ps -eo args= | grep -c "^bash run_mut_wm5_sub2\.sh")
