#!/usr/bin/perl
# SD 카드 보드 시험의 두 번째 집계(판정기와 코드를 나누지 않음): 셸이 보낸 바이트 그대로(<row>.raw)와 칩 기록에서 같은 수를 다시 세고, truth 줄은 난수 씨와 호스트가 읽은 것만으로 다시 셈
# usage: perl recount_sdcard.pl <plan.tsv> <folder with <row>.raw, <row>.txt and <row>_board.txt> [<folder with the captures>]
# Differences from judge_sdcard.py: another language; the card rows are counted in the bytes as they came (.raw) and not in the lines with
# times (.txt); the contents of DATA.BIN come from another form of the rule; the second dump of the chip's memory is decoded, the judge takes the first;
# in the truth rows the written words are made again from the seed, and the two ends come from what the host read.
# Prints the same "COUNT ..." lines as the judge (the runner compares them) and "RECOUNT ..." lines with what only this script checks.
use strict; use warnings; use integer; use FindBin;
my ($plan, $dir, $shots) = @ARGV;
my $trouble = 0;
sub trouble { print "RECOUNT ", @_, "\n"; $trouble++ }
sub slurp { my ($f) = @_; open(my $h, '<:raw', $f) or return; local $/; my $t = <$h>; return $t }

# ---- the table of the card
my (@field, %state, @hello, $first, $sectors, $start, $poly, @dump);
for (split /\n/, slurp("$FindBin::Bin/card_layout.tsv")) {
  next if /^#/ or !/\S/; my @c = split /\t/;
  if ($c[0] eq 'field') { push @field, [@c[1 .. 4]] } elsif ($c[0] eq 'state') { $state{hex $c[1]} = $c[2] } elsif ($c[0] eq 'dump') { push @dump, [@c[1 .. 3]] }
  elsif ($c[0] eq 'data') { ($first, $sectors, $start, $poly) = ($c[1], $c[2], hex $c[3], hex $c[4]) }
}
my $rule = '';                                            # DATA.BIN: the register as a number of 17 bits, taken modulo x^16 + poly
for my $n ($first .. $first + $sectors - 1) { my $s = (($start ^ ($n / 256)) * 256) + $n % 256;
  for (1 .. 512) { for (1 .. 8) { $s *= 2; $s ^= 0x10000 | $poly if $s > 0xFFFF } $rule .= chr($s % 256) } }

# distances between the rises of SCK (P2, bit 7 of pad_in) while CS (P3, bit 4) is low in the capture of a row: here on a string of one letter a sample, judge_sdcard.py goes sample by sample
sub captures { my ($name) = @_; my %bit = (664 => 7529, 1328 => 3764, 2656 => 1882); my $lim = ($bit{(split /_/, $name)[1]} + 250) / 100;      # hundredths of a sample
  my ($n, $nb, $sb, $np, $sp, $min, $max, $reg) = (0, 0, 0, 0, 0, 999, 0, 0);
  my $t = slurp("$shots/$name.csv"); if (defined $t) { $n++; my @l = split /\r?\n/, $t; my ($c) = grep { (split /,/, $l[0])[$_] =~ /^pad_in/ } 0 .. 9;
    my $w = join '', map { my $v = hex((split /,/)[$c]); $v & 16 ? ($v & 128 ? 'H' : 'h') : $v & 128 ? 'L' : 'l' } @l[2 .. $#l]; my ($old, $run) = (undef, 99);
    while ($w =~ /[hl](?=L)/g) { my $e = pos $w; my $d = defined $old ? $e - $old : 9999; $old = $e; $run++;
      if ($d <= $lim) { $nb++; $sb += $d } elsif ($d <= $lim + 125) { $np++; $sp += $d; $min = $d if $d < $min; $max = $d if $d > $max; $reg++ if $run == 8; $run = 0 } else { $run = 99 } } }
  print "COUNT $name captures $n bits $nb $sb pauses $np $sp $min $max regular $reg\n" }

sub card { my ($name, $steps) = @_; my $ila = $steps =~ s/(^|;)ila:/$1/g;
  my $t = slurp("$dir/$name.raw"); if (!defined $t) { trouble("$name: no raw log"); return }
  $t =~ s/\x1b\[[0-9;]*[A-Za-z]//g; $t =~ s/\r//g;
  my @cmd; my ($boots, $late, $err) = (0, 0, 0);
  for my $l (split /\n/, $t) { my $p = 0; $p++ while $l =~ s/^uart:~\$ //;
    if ($l =~ /\*\*\* Booting Zephyr OS build/) { @cmd ? $late++ : $boots++ }
    $err++ if $l =~ /<err> (.*)/ && $1 ne 'sdhc_spi: Bad data CRC';
    if ($p && $l =~ /^(?:fs|devmem) /) { push @cmd, { c => $l, crc => 0, b => '' }; next }
    next if !@cmd; my $c = $cmd[-1];
    if ($l =~ /Bad data CRC/) { $c->{crc}++ } elsif ($l =~ /messages dropped/) { trouble("$name: lost log messages") }
    elsif ($c->{c} =~ /^fs read / && $l =~ /^([0-9A-F]{8})  ((?:[0-9A-F][0-9A-F] )+)/) { if (hex($1) != length $c->{b}) { trouble("$name: gap in the dump at $1") } $c->{b} .= pack 'H*', $2 =~ s/ //gr } }
  if (!$boots || $late) { trouble("$name: $boots boot banners before the first command, $late after it") }
  my ($sum, $seen, $diff, $asked, $sect) = (0, 0, 0, 0, 0); $sum += $_->{crc} for @cmd;
  for my $c (@cmd) { if ($c->{c} =~ m{^fs read_test \S+ (\d+)}) { $asked += $1 * $sectors }
    next if $c->{c} !~ m{^fs read \S+ ?(\d*)$}; my $want = $1 eq '' ? length $rule : $1; $want = length $rule if $want > length $rule;
    $asked += ($want + 511) / 512; my $got = $c->{b}; $seen += length $got; my $n = length $got < $want ? length $got : $want;
    my $x = substr($got, 0, $n) ^ substr($rule, 0, $n); $diff += $x =~ tr/\0//c; for (my $i = 0; $i < $n; $i += 512) { $sect++ if substr($x, $i, 512) =~ /[^\0]/ } $diff += abs(length($got) - $want) }
  print "COUNT $name crc $sum by ", join(' ', map { $_->{crc} } @cmd), "\n", "COUNT $name other_errors $err\n", "COUNT $name bytes $seen differ $diff sectors $sect\n";
  my @want = grep { $_ ne 'reset' } split /;/, $steps; my $k = 0;                                       # the commands that were sent, in the order of the plan
  for my $w (@want) { if ($w =~ /^until:(\d+):(.*)$/) { my ($m, $c, $n) = ($1, $2, 0); while ($k < @cmd && $cmd[$k]{c} eq $c && $n < $m) { $k++; $n++ } if ($n < 2) { trouble("$name: \"$c\" $n times") } }
    elsif ($k < @cmd && $cmd[$k]{c} eq $w) { $k++ } else { trouble("$name: \"$w\" is not where it should be"); last } }
  trouble("$name: ", @cmd - $k, " more commands than in the plan") if $k < @cmd;
  my $b = slurp("$dir/${name}_board.txt"); if (!defined $b) { trouble("$name: no board log"); return }
  my %m; while ($b =~ /DUMP 2 core (\d) addr 0x(\w\w) ([0-9a-f ]+)/g) { my ($c, $a, @v) = ($1, hex $2, map { hex } split ' ', $3); $m{"$c $a"} = $_, $a++ for @v }
  my $need = 0; $need += $_->[2] for @dump; if (keys %m != $need) { trouble("$name: ", scalar(keys %m), " bytes of the record instead of $need"); return }
  my (@o, %v); for my $f (@field) { my ($n, $c, $a, $kind) = @$f; $a = hex $a; my $x = $m{"$c $a"};
    if ($kind eq 's8') { $x -= 256 if $x > 127 } elsif ($kind eq 'u16') { $x = $x * 256 + $m{"$c " . ($a + 1)} }
    elsif ($kind eq 'q8') { no integer; $x = sprintf '%.2f', $x + $m{"$c " . ($a + 1)} / 256 }
    $v{$n} = $x; push @o, "$n " . ($n eq 'state' ? $state{$x} // sprintf('0x%02x', $x) : $x) }
  print "COUNT $name card @o\n"; captures($name) if $ila && $shots; print "RECOUNT $name: the host asked for $asked sectors of DATA.BIN, the card launched $v{tried}\n";
  trouble("$name: more blocks launched than asked for") if $v{tried} > $asked }

# ---- truth rows (after recount_tune.pl of the template)
my @table = map { my $c = $_; $c = ($c & 1) ? (0xEDB88320 ^ (($c >> 1) & 0x7FFFFFFF)) : (($c >> 1) & 0x7FFFFFFF) for 1 .. 8; $c } 0 .. 255;
sub words { my ($seed, $n) = @_; my $x = $seed; my @w;
  for (1 .. $n) { $x = ($x ^ ($x << 13)) & 0xFFFFFFFF; $x ^= $x >> 17; $x = ($x ^ ($x << 5)) & 0xFFFFFFFF; push @w, $x } return @w }
sub crc { my $c = 0xFFFFFFFF; for my $w (@_) { for my $k (24, 16, 8, 0) { $c = $table[($c ^ ($w >> $k)) & 255] ^ (($c >> 8) & 0xFFFFFF) } } return $c ^ 0xFFFFFFFF }
sub truth { my ($name) = @_; my $t = slurp("$dir/$name.txt"); if (!defined $t) { trouble("$name: no log"); return }
  my ($bitlen, %right, @pair);
  for my $l (split /\n/, $t) { $l =~ s/\s+$//;
    if ($l =~ /^# .*send search/) { %right = () } if ($l =~ /^# .*send pairs/) { @pair = () }
    if ($l =~ /^TUNE SPEED sys_mhz=(\d+) .*bit=(\d+)/) { $bitlen = 50 * $2 * 100 / $1 }                # chip clocks per bit, times 100
    if ($l =~ /^TUNE K (\d+) R \w\w (\w\w \w\w \w\w \w\w) W/) { $right{$1} = $2 eq 'a5 5a c3 3c' ? 1 : 0 }
    if ($l =~ /^TUNE SEARCH/) { my $step = $bitlen < 3200 ? 2 : 4; my ($len, $begin) = (0, 0);          # longest run on the coarse grid
      for my $a (0 .. 31) { my $e = $a; $e++ while $e < 32 && $right{$e}; if ($e - $a > $len) { ($len, $begin) = ($e - $a, $a) } }
      if (!$len) { trouble("$name: no right round"); next }
      my ($p, $q) = (($begin - 16) * $step, ($begin + $len - 17) * $step);
      my %at; $at{$p - 4 + $_} = $right{32 + $_} for 0 .. 7; my $lo = $p; $lo-- while $at{$lo - 1}; $lo++ until $at{$lo} || $lo > $p + 3;
      my %up; $up{$q - 3 + $_} = $right{40 + $_} for 0 .. 7; my $hi = $q; $hi++ while $up{$hi + 1}; $hi-- until $up{$hi} || $hi < $q - 3;
      my $sum = $lo + $hi; print "COUNT $name search $lo $hi ", ($sum - ($sum & 1)) / 2, "\n" }
    if ($l =~ /^TUNE D (\d+) (\w{8}) (\w{8})$/) { push @pair, [$1, hex $2, hex $3] }
    if ($l =~ /^TUNE PAIRS n=(\d+) seed=(\d+) .*crcw=(\w+) crcr=(\w+)/) { my ($n, $seed, $cw) = ($1, $2, hex $3); my @w = words($seed, $n);
      trouble("$name: the written words are not those of seed $seed") if crc(@w) != $cw; trouble("$name: ", scalar(@pair), " printed pairs instead of $n") if @pair != $n;
      my ($bad, $bit) = (0, 0); for my $i (0 .. $#pair) { my ($k, $a, $r) = @{$pair[$i]}; if ($k != $i || $i > $#w || $a != $w[$i]) { trouble("$name: pair $i is not that of the seed"); last }
        my $x = $w[$i] ^ $r; $bad++ if $x; while ($x) { $bit += $x & 1; $x >>= 1 } }
      print "COUNT $name pairs $n $seed $bad $bit\n" } } }

for my $row (split /\n/, slurp($plan)) { next if $row =~ /^#/ or $row !~ /\S/; my ($name, undef, undef, $role, undef, $steps) = split /\t/, $row; if ($role eq 'truth') { truth($name) } else { card($name, $steps) } }
print "RECOUNT_END trouble $trouble\n"; exit($trouble ? 1 : 0);
