#!/usr/bin/perl
# clock phase 보드 시험의 두 번째 집계(판정기와 코드를 나누지 않음): 난수 씨에서 쓴 낱말을 다시 만들어 G474 가 찍은 짝과 비교하고, 호스트가 읽은 것만으로 범위의 두 끝을 다시 셈
# usage: perl recount_phase.pl <plan_phase.tsv> <folder with <row>.txt>
# From recount_tune.pl of the run of 2026-12-26. Differences from judge_phase.py: another language; the written words are made again from the seed and not
# believed; for the long runs the CRC-32 of all words is computed here; the two ends come from what the host read, not from the chip's record.
# New here: the clock phase that the host reports has to be the one of the command; the hidden settings are worked out again from their hash; the ranges
# of all searches are put together. Prints the same "COUNT ..." lines as the judge (the runner compares them) and "RECOUNT ..." lines for trouble.
use strict; use warnings; use integer; use Digest::SHA qw(sha256_hex);
my ($plan, $dir) = @ARGV;
my @table = map { my $c = $_; $c = ($c & 1) ? (0xEDB88320 ^ (($c >> 1) & 0x7FFFFFFF)) : (($c >> 1) & 0x7FFFFFFF) for 1 .. 8; $c } 0 .. 255;
sub words { my ($seed, $n) = @_; my $x = $seed; my @w;
  for (1 .. $n) { $x = ($x ^ ($x << 13)) & 0xFFFFFFFF; $x ^= $x >> 17; $x = ($x ^ ($x << 5)) & 0xFFFFFFFF; push @w, $x } return @w }
sub crc { my $c = 0xFFFFFFFF; for my $w (@_) { for my $k (24, 16, 8, 0) { $c = $table[($c ^ ($w >> $k)) & 255] ^ (($c >> 8) & 0xFFFFFF) } } return $c ^ 0xFFFFFFFF }
my @host = map { my $s = $_; map { "$s $_" } 0, 1 } '72 6', '72 5', '48 4', '72 4', '40 3', '44 3';              # hidden settings 0 to 11: N BR phase
my $trouble = 0; my (@begin, @stop, @hbegin, @hstop);
sub oops { print "RECOUNT @_\n"; $trouble++ }
open(my $p, '<', $plan) or die "$plan: $!";
while (my $row = <$p>) {
  next if $row =~ /^#/ or $row !~ /\S/; chomp $row; my ($name, $image, $role) = split /\t/, $row;
  my $f; if (!open($f, '<', "$dir/$name.txt")) { oops("$name: no log"); next }
  my ($bitlen, %right, @pair, $flip, $asked); my $round = -1;
  while (my $l = <$f>) {
    $l =~ s/\s+$//;
    if ($l =~ /^# .*send speed (\d+ \d+ \d)$/) { $asked = $1; $round++;
      if ($role eq 'hidden') { my $m = 0; $m = ($m * 16 + hex $_) % 12 for split //, sha256_hex("spi phase hidden $round"); oops("$name: round $round is not setting $m") if $asked ne $host[$m] } }
    if ($l =~ /^# .*send search ?(\d*)$/) { %right = (); $flip = $1 }
    if ($l =~ /^# .*send pairs \d+ (\d+)$/) { @pair = (); my $s = hex substr(sha256_hex("spi phase hidden $round"), 0, 8); oops("$name: round $round has another seed") if $role eq 'hidden' && $1 != ($s || 1) }
    if ($l =~ /^TUNE SPEED sys_mhz=(\d+) br=(\d+) .*bit=(\d+) phase=(\d) /) { $bitlen = 50 * $3 * 100 / $1; my $is = ($1 / 2) . " $2 $4";      # chip clocks per bit, times 100
      oops("$name: the host is set to $is and not to $asked") if $is ne $asked }
    if ($l =~ /^TUNE K (\d+) R \w\w (\w\w \w\w \w\w \w\w) W/) { $right{$1} = $2 eq 'a5 5a c3 3c' ? 1 : 0 }
    if ($l =~ /^TUNE SEARCH/) {
      if ($flip ne '') { print "COUNT $name search flipped $flip\n"; next }
      my $step = $bitlen < 3200 ? 2 : 4; my ($len, $start) = (0, 0);                                 # longest run on the coarse grid
      for my $a (0 .. 31) { my $b = $a; $b++ while $b < 32 && $right{$b}; if ($b - $a > $len) { ($len, $start) = ($b - $a, $a) } }
      if (!$len) { oops("$name: no right round"); next }
      my ($first, $last) = (($start - 16) * $step, ($start + $len - 17) * $step);
      my %at; $at{$first - 4 + $_} = $right{32 + $_} for 0 .. 7; my $lo = $first; $lo-- while $at{$lo - 1}; $lo++ until $at{$lo} || $lo > $first + 3;
      my %up; $up{$last - 3 + $_} = $right{40 + $_} for 0 .. 7; my $hi = $last; $hi++ while $up{$hi + 1}; $hi-- until $up{$hi} || $hi < $last - 3;
      my $sum = $lo + $hi; my $mid = ($sum - ($sum & 1)) / 2;
      print "COUNT $name search $lo $hi $mid\n";
      if ($image eq 'tuned') { if ($role eq 'hidden') { push @hbegin, $lo; push @hstop, $hi } else { push @begin, $lo; push @stop, $hi } }
    }
    if ($l =~ /^TUNE D (\d+) (\w{8}) (\w{8})$/) { push @pair, [$1, hex $2, hex $3] }
    if ($l =~ /^TUNE PAIRS n=(\d+) seed=(\d+) wrong=(\d+) bits=(\d+) .*crcw=(\w+) crcr=(\w+)/) {
      my ($n, $seed, $wrong, $bits, $cw, $cr) = ($1, $2, $3, $4, hex $5, hex $6); my @w = words($seed, $n); my $all = crc(@w);
      oops("$name: the written words are not those of seed $seed") if $all != $cw;
      if ($n <= 2000) {
        my ($bad, $bit) = (0, 0);
        oops("$name: " . scalar(@pair) . " printed pairs instead of $n") if @pair != $n;
        for my $i (0 .. $#pair) { my ($k, $a, $r) = @{$pair[$i]}; if ($k != $i || $a != $w[$i]) { oops("$name: pair $i is not that of the seed"); last }
          my $x = $w[$i] ^ $r; $bad++ if $x; while ($x) { $bit += $x & 1; $x >>= 1 } }
        print "COUNT $name pairs $n $seed $bad $bit\n";
      } else {                                                                                        # not printed: all words read right have the check sum of the seed's words
        oops("$name: check sum and count disagree") if ($cr == $all) != ($wrong == 0);
        print "COUNT $name pairs $n $seed $wrong $bits\n";
      }
    }
  }
}
sub most { my $m = shift; for (@_) { $m = $_ if $_ > $m } return $m }
sub least { my $m = shift; for (@_) { $m = $_ if $_ < $m } return $m }
print "COUNT common rows ", scalar(@begin), " ", most(@begin), " ", least(@stop), "\n" if @begin;
print "COUNT common every ", @begin + @hbegin, " ", most(@begin, @hbegin), " ", least(@stop, @hstop), "\n" if @begin + @hbegin;
print "RECOUNT_END trouble $trouble\n"; exit($trouble ? 1 : 0);
