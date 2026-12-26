#!/usr/bin/perl
# F446 디버그 포트 시험의 두 번째 집계(판정기와 다른 방법): 기록의 명령을 하나씩 실행하는 작은 규칙표로 장치가 돌려줘야 할 바이트를 스스로 만들어, 줄마다 맞은 단위와 틀린 단위를 다시 셈
# usage: count2_f446dbg.pl <plan.tsv> <record file or folder with board_*.txt> [...]
# The judge computes from the seed what each line of the record must look like. This count goes the other way: it takes the commands
# of the record as given (after checking that each holds the random word of its unit), plays them against a table of rules of the
# port (which register a command writes, what a read gives back, one bit of delay per TAP in BYPASS) and compares the answers.
use strict; use warnings;
my ($plan, @in) = @ARGV;
my @files = map { -d $_ ? sort(glob("$_/board_*.txt")) : $_ } @in;
my (%rec, $id);
for my $f (@files) {
  open(my $h, '<', $f) or die "$f: $!";
  while (<$h>) {
    if (/^ROW (\S+) /) { $id = $1; $rec{$id} = {}; next }
    if (/^U (\d+)\.(\d+) (.*\S)/ && defined $id) { $rec{$id}{$1}[$2] = $3; next }
    undef $id if /^END /;
  }
}
sub bits { join '', map { scalar reverse sprintf '%08b', hex $_ } $_[0] =~ /../g }      # bytes in hex -> bit string, first bit on the wire first
sub lev  { sprintf '%02x' x 4, map { $_[0] >> $_ & 255 } 0, 8, 16, 24 }                 # word -> four bytes, low byte first
my $any = '.' x 8;
for (do { open(my $h, '<', $plan) or die; <$h> }) {
  next if /^#/ or !/\S/; chomp;
  my ($row, $kind, $prog, $half, $idle, $n, $seed, $tries, $ntrst, $role) = split /\t/;
  my ($x, $right, $wrong, $used, $units) = (hex $seed, 0, 0, 0, 0);
  my %r = (posted => $any, tar => $any, mem => $any, wderr => 0, power => 1, id => 0);   # what the registers hold; dots: not known yet
  my %h; for my $u (values %{$rec{$row}}) { $h{/^\S+ 0248\S+?:.{8}(.{8})/ ? $1 : /^\S+ 0209\S+?:(.{4})/ ? $1 : ''}++ for grep { defined } @$u }
  my ($most) = sort { $h{$b} <=> $h{$a} || $a cmp $b } keys %h;                          # no document gives these two readings: most units of the row must agree
  for my $k (0 .. $n - 1) {
    $x ^= $x << 13 & 0xffffffff; $x ^= $x >> 17; $x ^= $x << 5 & 0xffffffff;
    my $t = $rec{$row}{$k} or next;
    $units++; my $ok = 0;
    for my $line (@$t) {
      $used++; $ok = 1; my ($ir, $words) = ('id', 0); my $not = lev($x ^ 0xffffffff); my $w = lev($x);
      my $steps = 0;
      for my $tr (split ' ', $line // '!') {
        my ($c, $got) = split /:/, $tr, 2; $got //= '!'; $steps++;
        my $op = hex substr $c, 0, 2; my $arg = substr $c, 2; my $want;
        if ($prog =~ /^jtag/) {
          if ($op == 1) { $want = ''; my $m = substr bits(substr $arg, 2), 0, hex substr $arg, 0, 2; $ir = 'id' if $m =~ /1{5}/; $r{scan} = $m =~ /01100$/ ? 'ir' : 'dr' }
          elsif ($op == 2) {
            my $len = hex(substr $arg, 0, 2) + 256 * hex substr $arg, 2, 2; my $tdi = substr bits(substr $arg, 4), 0, $len;
            my $reg = $r{scan} eq 'ir' ? substr(bits($most), 0, 9) : $ir eq 'id' ? bits('7704a04b' . $most) : '00';      # contents of the chain, nearest TDO first
            $words++ if $r{scan} eq 'dr' && ($ir eq 'id' ? substr($arg, 4, 2) eq substr($w, 0, 2) : substr($arg, 4, 8) eq $w);
            $ir = 'bypass' if $r{scan} eq 'ir' && $tdi eq '1' x 9;
            my $tdo = $ntrst ? substr $reg . $tdi, 0, $len : '1' x $len;
            $ok = 0 unless $got ne '!' && length $got == 2 * int(($len + 7) / 8) && substr(bits($got), 0, $len) =~ /^$tdo$/;
            next;
          }
        } else {
          my $flags = $op & 0x60; $op &= 0x1f;
          $words += $arg eq ($flags ? $not : $w) if $op == 0x05 && $kind ne 'sdcr' && $kind ne 'smcu' or $op == 0x0d;
          if ($op == 0x10) { $r{id} = 0; $want = '00' }
          elsif ($flags & 0x20) { $want = '.7' }                                                          # request with wrong parity: silence
          elsif ($op == 0x02) { $r{id} = 1; $want = '7714a02b.1' }
          elsif (!$r{id}) { $want = '.' x 10 }                                                            # before DPIDR is read: only written down
          elsif ($op == 0x06) {
            my ($b0, $b3, $st) = $got =~ /^(..)....(..).([0-9a-f])$/ or ($ok = 0, next);
            $ok = 0 unless $st eq '1' && $b3 =~ /^f/ && (hex($b0) & 0xb2) == ($r{wderr} ? 0x80 : 0); next }
          elsif ($op == 0x00) { $want = '.1'; $r{wderr} = 0 if hex(substr $arg, 0, 2) & 8 }
          elsif ($r{wderr}) { $want = $op & 2 ? '.' x 9 . '4' : '.4' }                                    # a flag is up: FAULT
          elsif ($flags & 0x40) { $want = '.1'; $r{wderr} = 1 }                                           # data with wrong parity: not written
          elsif ($op == 0x05) { $want = '.1'; $r{tar} = $arg }
          elsif ($op == 0x0d) { $want = '.1'; $r{mem} = $arg }
          elsif ($op == 0x07) { $want = $any . '.1'; $r{posted} = $r{tar} }
          elsif ($op == 0x0f) { $want = $any . '.1'; $r{posted} = $r{tar} eq 'f8ed00e0' ? $r{mem} : '21.4....' }   # DEV_ID 0x421: low byte 21, low digit of the next 4
          elsif ($op == 0x0e) { $want = $r{posted} . '.1' }
          else { $want = '!never' }
        }
        $ok = 0 unless defined $want && $got =~ /^$want$/;
      }
      my %need = (jid => [3, 1], jraw => [3, 1], jby => [5, 1], swid => [2, 0], star => [6, 1], sdcr => [7, 1], smcu => [6, 0], creq => [9, 2], cdat => [11, 2], cnod => [4, 0]);
      $ok = 0 unless $steps == $need{$kind}[0] && $words == $need{$kind}[1];
    }
    $ok ? $right++ : $wrong++;
  }
  print "TALLY $row units=$units right=$right wrong=$wrong tries=$used\n";
}
