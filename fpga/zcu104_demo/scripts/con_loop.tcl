# hw 타깃을 연 동안 멈춘 A53 코어를 계속 재개(con)해 PS 가 멈추지 않게 하는 xsdb 스크립트
connect -url tcp:localhost:3121
for {set i 0} {$i < 40} {incr i} {
  foreach line [split [targets] "\n"] {
    if {[regexp {^\s*\*?\s*(\d+)\s+(Cortex-A53 #\d) \((.*)\)} $line - id name st]} {
      if {$st ne "Running" && $st ne "No Power"} { targets $id; catch {con}; puts "con $id $name was $st" }
    }
  }
  after 1500
}
